import asyncio
import logging
from datetime import datetime, timezone
from typing import List
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.supabase import SupabaseConfig
from app.models import (
    AnswerRegion,
    Exam,
    ExamStatus,
    Grade,
    PipelineJob,
    PipelineJobStatus,
    Rubric,
    Submission,
    SubmissionStatus,
    TAStatus,
)
from app.pipeline.graph import build_graph
from app.pipeline.rubric import criteria_for_region, max_marks
from app.schemas import GradeCreate
from app.services import pdf_service
from app.services.grade_service import GradeChangedError, GradeService
from app.services.ocr_service import ocr_service
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = (PipelineJobStatus.QUEUED.value, PipelineJobStatus.RUNNING.value)
# Older versions graded made-up answers and marked them with this image.
PLACEHOLDER_IMAGE = "https://via.placeholder.com/"


class PipelineService:
    @staticmethod
    def enqueue_job(db: Session, submission_id: UUID) -> PipelineJob:
        """Queue a submission for grading. Returns the current job if it is already waiting or running."""
        active = (
            db.query(PipelineJob)
            .filter(PipelineJob.submission_id == submission_id, PipelineJob.status.in_(ACTIVE_STATUSES))
            .first()
        )
        if active:
            return active

        job = PipelineJob(submission_id=submission_id, status=PipelineJobStatus.QUEUED.value)
        db.add(job)
        submission = db.query(Submission).filter(Submission.id == submission_id).first()
        exam = db.query(Exam).filter(Exam.id == submission.exam_id).first() if submission else None
        if exam:
            exam.status = ExamStatus.PROCESSING.value
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def get_job(db: Session, job_id: UUID) -> PipelineJob | None:
        return db.query(PipelineJob).filter(PipelineJob.id == job_id).first()

    @staticmethod
    def get_jobs_for_exam(db: Session, exam_id: UUID, limit: int, offset: int) -> list[PipelineJob]:
        return (
            db.query(PipelineJob)
            .join(Submission, Submission.id == PipelineJob.submission_id)
            .filter(Submission.exam_id == exam_id)
            .order_by(PipelineJob.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    @staticmethod
    def recover_interrupted_jobs(db: Session) -> None:
        """Called at startup: jobs still marked running were cut off by a restart."""
        jobs = db.query(PipelineJob).filter(PipelineJob.status == PipelineJobStatus.RUNNING.value).all()
        for job in jobs:
            submission = db.query(Submission).filter(Submission.id == job.submission_id).first()
            if submission:
                submission.status = SubmissionStatus.UPLOADED.value
            if job.attempts <= settings.PIPELINE_RETRY_COUNT:
                job.status = PipelineJobStatus.QUEUED.value
                job.progress = 0
            else:
                job.status = PipelineJobStatus.FAILED.value
                job.error = "The server stopped while grading this submission. Please start it again."
                job.completed_at = datetime.now(timezone.utc)
            db.flush()
            if submission and job.status == PipelineJobStatus.FAILED.value:
                PipelineService._update_exam_status(db, submission.exam_id)
        db.commit()

    @staticmethod
    async def process_next_job(db: Session) -> bool:
        job = (
            db.query(PipelineJob)
            .filter(PipelineJob.status == PipelineJobStatus.QUEUED.value)
            .order_by(PipelineJob.created_at.asc())
            .with_for_update(skip_locked=True)
            .first()
        )
        if not job:
            db.rollback()
            return False

        job.status = PipelineJobStatus.RUNNING.value
        job.started_at = datetime.now(timezone.utc)
        job.attempts += 1
        job.progress = 5
        db.commit()
        job_id, submission_id = job.id, job.submission_id

        error = None
        try:
            submission = db.query(Submission).filter(Submission.id == submission_id).first()
            if not submission:
                raise RuntimeError("Submission not found")
            submission.status = SubmissionStatus.PROCESSING.value
            db.commit()
            await PipelineService._process_submission(db, submission, job)
        except Exception as exc:
            logger.exception("pipeline.failed submission_id=%s", submission_id)
            error = str(exc) or type(exc).__name__

        # Start clean: after a database error the session cannot be used as it is.
        db.rollback()
        db.expire_all()
        job = db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
        submission = db.query(Submission).filter(Submission.id == submission_id).first()
        if job:
            job.status = PipelineJobStatus.FAILED.value if error else PipelineJobStatus.COMPLETED.value
            job.error = error
            job.completed_at = datetime.now(timezone.utc)
            if not error:
                job.progress = 100
        if submission:
            # A failed submission goes back to "uploaded" so it can be started again.
            submission.status = SubmissionStatus.UPLOADED.value if error else SubmissionStatus.GRADED.value
            db.flush()
            PipelineService._update_exam_status(db, submission.exam_id)
        db.commit()
        return True

    @staticmethod
    def _update_exam_status(db: Session, exam_id: UUID) -> None:
        """Once no job is left for the exam: ready if anything is graded, otherwise draft."""
        still_active = (
            db.query(PipelineJob.id)
            .join(Submission, Submission.id == PipelineJob.submission_id)
            .filter(Submission.exam_id == exam_id, PipelineJob.status.in_(ACTIVE_STATUSES))
            .first()
        )
        if still_active:
            return
        graded = (
            db.query(func.count(Submission.id))
            .filter(Submission.exam_id == exam_id, Submission.status == SubmissionStatus.GRADED.value)
            .scalar()
        )
        exam = db.query(Exam).filter(Exam.id == exam_id).first()
        if exam:
            exam.status = ExamStatus.READY.value if graded else ExamStatus.DRAFT.value

    @staticmethod
    async def _process_submission(db: Session, submission: Submission, job: PipelineJob) -> None:
        rubric = db.query(Rubric).filter(Rubric.exam_id == submission.exam_id).first()
        if not rubric or not rubric.get_criteria():
            raise RuntimeError("This exam has no rubric yet. Add one before grading.")

        regions = PipelineService._get_regions(db, submission.id)
        if any(region.image_url.startswith(PLACEHOLDER_IMAGE) for region in regions):
            PipelineService._remove_placeholder_regions(db, regions)
            regions = []
        if not regions:
            regions = await PipelineService._create_regions_from_pdf(db, submission, rubric, job)

        job.progress = 50
        db.commit()

        graph = build_graph()
        for number, region in enumerate(regions, start=1):
            if not GradeService.get_grade_by_answer_region(db, region.id):
                await PipelineService._grade_region(db, graph, submission, rubric, region)
            job.progress = 50 + round(45 * number / len(regions))
            db.commit()

    @staticmethod
    def _get_regions(db: Session, submission_id: UUID) -> List[AnswerRegion]:
        return (
            db.query(AnswerRegion)
            .filter(AnswerRegion.submission_id == submission_id)
            .order_by(AnswerRegion.question_id.asc())
            .all()
        )

    @staticmethod
    def _remove_placeholder_regions(db: Session, regions: List[AnswerRegion]) -> None:
        """Delete the made-up answers of older versions, unless a TA already worked on them."""
        region_ids = [region.id for region in regions]
        reviewed = (
            db.query(Grade.id)
            .filter(Grade.answer_region_id.in_(region_ids), Grade.ta_status != TAStatus.PENDING.value)
            .first()
        )
        if reviewed:
            raise RuntimeError(
                "This submission was graded by an older version on placeholder answers and then reviewed by a TA. "
                "Delete it and upload the PDF again to grade the real answers."
            )
        db.query(Grade).filter(Grade.answer_region_id.in_(region_ids)).delete(synchronize_session=False)
        db.query(AnswerRegion).filter(AnswerRegion.id.in_(region_ids)).delete(synchronize_session=False)
        db.commit()

    @staticmethod
    async def _create_regions_from_pdf(
        db: Session, submission: Submission, rubric: Rubric, job: PipelineJob
    ) -> List[AnswerRegion]:
        """Read the uploaded PDF and store one answer per question, or one for the whole document."""
        try:
            pdf = await asyncio.to_thread(StorageService.download, submission.pdf_url)
        except Exception as exc:
            raise RuntimeError(f"The uploaded PDF could not be read from storage: {exc}") from exc
        images = await asyncio.to_thread(pdf_service.render_pages, pdf, settings.MAX_PDF_PAGES)

        pages = []
        for number, image in enumerate(images, start=1):
            result = await ocr_service.extract_text(
                await asyncio.to_thread(pdf_service.to_jpeg, image), f"page {number}"
            )
            if result.get("rotation"):
                image = image.rotate(result["rotation"], expand=True)
            pages.append(pdf_service.Page(image=image, lines=result.get("lines", [])))
            job.progress = 5 + round(40 * number / len(images))
            db.commit()

        groups = pdf_service.group_by_question(rubric.get_criteria())
        answers = pdf_service.split_by_question(pages, list(groups)) if groups else None
        if answers:
            named = [
                (groups[key][0]["id"] if len(groups[key]) == 1 else f"Q{key}", answer)
                for key, answer in answers.items()
            ]
        else:
            named = [("All answers", pdf_service.whole_document(pages))]

        regions = []
        for name, answer in named:
            picture = await asyncio.to_thread(lambda a=answer: pdf_service.to_jpeg(pdf_service.stitch(a.crops)))
            image_url = await asyncio.to_thread(
                StorageService.upload,
                SupabaseConfig.ANSWER_IMAGES_BUCKET,
                f"{submission.exam_id}/{submission.id}/{uuid4()}.jpg",
                picture,
                "image/jpeg",
            )
            regions.append(AnswerRegion(
                submission_id=submission.id,
                question_id=name[:50],
                image_url=image_url,
                extracted_text=answer.text or None,
                ocr_confidence=answer.confidence,
            ))
        # Saved together, so an error half way does not leave some answers missing.
        db.add_all(regions)
        db.commit()
        return regions

    @staticmethod
    async def _grade_region(db: Session, graph, submission: Submission, rubric: Rubric, region: AnswerRegion) -> None:
        if not region.extracted_text and region.ocr_confidence is None:
            image = await asyncio.to_thread(StorageService.download, region.image_url)
            result = await ocr_service.extract_text(image, region.question_id)
            region.extracted_text = result.get("extracted_text")
            region.ocr_confidence = result.get("confidence", 0.0)
            db.commit()

        state = PipelineService._initial_state(
            db, submission, rubric, region, region.extracted_text, region.ocr_confidence
        )
        # The graph makes blocking calls, so it runs in a thread to keep the API responsive.
        grade, embedding = PipelineService._to_grade(region.id, await asyncio.to_thread(graph.invoke, state))
        GradeService.create_grade(db, grade, embedding=embedding)

    @staticmethod
    def regrade_with_text(db: Session, grade: Grade, text: str, user_id: UUID) -> Grade:
        """
        Grade one answer again with the text a TA corrected. Nothing changes if
        the AI cannot grade it, and a TA's decision is never overwritten.
        """
        if grade.ta_status != TAStatus.PENDING.value:
            raise GradeChangedError("This answer was already reviewed, so it cannot be graded again.")
        grade_id = grade.id
        region = db.query(AnswerRegion).filter(AnswerRegion.id == grade.answer_region_id).first()
        region_id = region.id
        submission = db.query(Submission).filter(Submission.id == region.submission_id).first()
        rubric = db.query(Rubric).filter(Rubric.exam_id == submission.exam_id).first()
        if not rubric or not rubric.get_criteria():
            raise RuntimeError("This exam has no rubric, so the answer cannot be graded.")

        state = PipelineService._initial_state(db, submission, rubric, region, text, None)
        db.commit()  # do not keep a database connection busy while the LLM works
        new, embedding = PipelineService._to_grade(region_id, build_graph().invoke(state))
        return GradeService.replace_pending_grade(db, grade_id, new, embedding, text, user_id)

    @staticmethod
    def _initial_state(
        db: Session,
        submission: Submission,
        rubric: Rubric,
        region: AnswerRegion,
        text: str | None,
        ocr_confidence: float | None,
    ) -> dict:
        criteria = criteria_for_region(region.question_id, rubric.get_criteria())
        return {
            "answer_region_id": str(region.id),
            "question_id": region.question_id,
            "raw_ocr_text": text,
            "ocr_confidence": ocr_confidence,
            "rubric": {"criteria": criteria, "max_marks": max_marks(criteria)},
            "all_embeddings": GradeService.get_exam_embeddings(
                db, submission.exam_id, region.question_id, exclude_submission_id=submission.id
            ),
            "cleaned_text": None,
            "criteria_breakdown": [],
            "awarded_marks": 0,
            "max_marks": max_marks(criteria),
            "justification": "",
            "confidence_score": 0.0,
            "needs_reeval": False,
            "reeval_count": 0,
            "plagiarism_flag": False,
            "similar_submission_ids": [],
            "embedding": [],
            "needs_manual_review": False,
            "manual_review_reason": "",
            "errors": [],
        }

    @staticmethod
    def _to_grade(region_id: UUID, final_state: dict) -> tuple[GradeCreate, list | None]:
        return (
            GradeCreate(
                answer_region_id=region_id,
                awarded_marks=final_state["awarded_marks"],
                max_marks=final_state["max_marks"],
                criteria_breakdown=final_state["criteria_breakdown"],
                justification=final_state["justification"],
                confidence_score=final_state["confidence_score"],
                plagiarism_flag=final_state["plagiarism_flag"],
                similar_submission_ids=final_state["similar_submission_ids"],
            ),
            final_state["embedding"] or None,
        )
