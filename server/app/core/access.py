"""
Checks that a user may work with an exam or anything that belongs to it.

Instructors reach only their own exams. TAs review every exam. A record the user
may not see is reported as missing, so its existence is not revealed.
"""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import AnswerRegion, Exam, Grade, PipelineJob, Rubric, Submission


def parse_uuid(value: str, name: str) -> UUID:
    try:
        return UUID(str(value))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {name} ID format")


def is_instructor(user) -> bool:
    return getattr(user.role, "value", str(user.role)) == "instructor"


def _not_found(name: str, record_id: UUID) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{name} {record_id} not found")


def _may_see(user, exam: Exam | None) -> bool:
    return exam is not None and (not is_instructor(user) or exam.instructor_id == user.id)


def get_exam_for(db: Session, user, exam_id: str) -> Exam:
    exam_uuid = parse_uuid(exam_id, "exam")
    exam = db.query(Exam).filter(Exam.id == exam_uuid).first()
    if not _may_see(user, exam):
        raise _not_found("Exam", exam_uuid)
    return exam


def _get_child(db: Session, user, query, name: str, record_id: UUID):
    """`query` returns (record, exam) for one record."""
    row = query.first()
    if not row or not _may_see(user, row[1]):
        raise _not_found(name, record_id)
    return row[0]


def get_rubric_for(db: Session, user, rubric_id: str) -> Rubric:
    uid = parse_uuid(rubric_id, "rubric")
    query = db.query(Rubric, Exam).join(Exam, Exam.id == Rubric.exam_id).filter(Rubric.id == uid)
    return _get_child(db, user, query, "Rubric", uid)


def get_submission_for(db: Session, user, submission_id: str) -> Submission:
    uid = parse_uuid(submission_id, "submission")
    query = db.query(Submission, Exam).join(Exam, Exam.id == Submission.exam_id).filter(Submission.id == uid)
    return _get_child(db, user, query, "Submission", uid)


def get_region_for(db: Session, user, region_id: str) -> AnswerRegion:
    uid = parse_uuid(region_id, "answer region")
    query = (
        db.query(AnswerRegion, Exam)
        .join(Submission, Submission.id == AnswerRegion.submission_id)
        .join(Exam, Exam.id == Submission.exam_id)
        .filter(AnswerRegion.id == uid)
    )
    return _get_child(db, user, query, "Answer region", uid)


def get_grade_for(db: Session, user, grade_id: str) -> Grade:
    uid = parse_uuid(grade_id, "grade")
    query = (
        db.query(Grade, Exam)
        .join(AnswerRegion, AnswerRegion.id == Grade.answer_region_id)
        .join(Submission, Submission.id == AnswerRegion.submission_id)
        .join(Exam, Exam.id == Submission.exam_id)
        .filter(Grade.id == uid)
    )
    return _get_child(db, user, query, "Grade", uid)


def get_job_for(db: Session, user, job_id: str) -> PipelineJob:
    uid = parse_uuid(job_id, "pipeline")
    query = (
        db.query(PipelineJob, Exam)
        .join(Submission, Submission.id == PipelineJob.submission_id)
        .join(Exam, Exam.id == Submission.exam_id)
        .filter(PipelineJob.id == uid)
    )
    return _get_child(db, user, query, "Pipeline job", uid)


def get_exam_id_of(db: Session, grade: Grade) -> UUID:
    return (
        db.query(Submission.exam_id)
        .join(AnswerRegion, AnswerRegion.submission_id == Submission.id)
        .filter(AnswerRegion.id == grade.answer_region_id)
        .scalar()
    )
