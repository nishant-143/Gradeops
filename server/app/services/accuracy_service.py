"""
Compares the AI's marks with marks a teacher gave without seeing them.

The teacher fills in a sheet (CSV) that lists the answers but not the AI marks,
because people tend to agree with a mark they have already seen. Nothing is
stored: the comparison is calculated from the uploaded sheet.
"""

import csv
import io
import math
from collections import defaultdict
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AnswerRegion, Grade, Submission

COLUMNS = ["answer_id", "student_name", "roll_number", "question", "max_marks", "teacher_marks"]
# With fewer answers than this, one or two of them change the result a lot
SMALL_SAMPLE = 30
MAX_LISTED = 5


def _cell(value: Any) -> str:
    """Stop Excel from running a name such as "=1+1" as a formula."""
    text = str(value or "")
    return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text


def _graded_answers(db: Session, exam_id: UUID) -> List[tuple]:
    """(grade, region, submission) of every answer the AI really graded."""
    return (
        db.query(Grade, AnswerRegion, Submission)
        .join(AnswerRegion, AnswerRegion.id == Grade.answer_region_id)
        .join(Submission, Submission.id == AnswerRegion.submission_id)
        # Confidence 0 means the answer went straight to a TA, without AI marks
        .filter(Submission.exam_id == exam_id, Grade.ai_confidence_score > 0, Grade.ai_awarded_marks.isnot(None))
        .order_by(Submission.student_name, Submission.id, AnswerRegion.question_id)
        .all()
    )


def _read_rows(content: bytes) -> List[Dict[str, str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # saved by older Excel versions
    first_line = text.split("\n", 1)[0]
    # Excel writes semicolons in countries that use a decimal comma
    delimiter = max(",;\t", key=first_line.count)
    try:
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        missing = {"answer_id", "teacher_marks"} - {(name or "").strip() for name in reader.fieldnames or []}
        if missing:
            raise ValueError(f"The sheet has no column {' or '.join(sorted(missing))}. Use the downloaded marking sheet.")
        return [
            {(key or "").strip(): (value or "").strip() for key, value in row.items() if not isinstance(value, list)}
            for row in reader
        ]
    except csv.Error as exc:
        raise ValueError(f"The file is not a readable CSV: {exc}") from exc


def _read_marks(text: str, max_marks: int) -> float | None:
    try:
        marks = float(text.replace(",", "."))
    except ValueError:
        return None
    return marks if math.isfinite(marks) and 0 <= marks <= max_marks else None


def _statistics(pairs: List[Dict[str, Any]]) -> Dict[str, Any]:
    count = len(pairs)
    differences = [pair["ai_marks"] - pair["teacher_marks"] for pair in pairs]
    return {
        "answers": count,
        "exact_percent": sum(d == 0 for d in differences) / count * 100,
        "within_one_percent": sum(abs(d) <= 1 for d in differences) / count * 100,
        "average_error": sum(abs(d) for d in differences) / count,
        # Compares questions with different maximum marks
        "average_error_percent": sum(abs(d) / p["max_marks"] for d, p in zip(differences, pairs)) / count * 100,
        # Above 0: the AI gives more marks than the teacher
        "bias": sum(differences) / count,
    }


class AccuracyService:
    @staticmethod
    def marking_sheet(db: Session, exam_id: UUID) -> str:
        """CSV for the teacher, with an empty teacher_marks column."""
        rows = _graded_answers(db, exam_id)
        if not rows:
            return ""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(COLUMNS)
        for grade, region, submission in rows:
            writer.writerow([
                region.id,
                _cell(submission.student_name),
                _cell(submission.roll_number),
                _cell(region.question_id),
                grade.max_marks,
                "",
            ])
        return output.getvalue()

    @staticmethod
    def compare(db: Session, exam_id: UUID, content: bytes) -> Dict[str, Any]:
        """Raises ValueError with a readable message if the sheet has mistakes."""
        answers = {str(region.id): (grade, region, submission)
                   for grade, region, submission in _graded_answers(db, exam_id)}
        pairs, problems, seen = [], [], set()
        for line, row in enumerate(_read_rows(content), start=2):
            text = row.get("teacher_marks", "")
            if not text:
                continue  # the teacher may mark only some of the answers
            answer_id = row.get("answer_id", "").lower()
            if answer_id not in answers:
                problems.append(f"row {line} is not an AI-graded answer of this exam")
                continue
            if answer_id in seen:
                problems.append(f"row {line} repeats an answer")
                continue
            seen.add(answer_id)
            grade, region, submission = answers[answer_id]
            marks = _read_marks(text, grade.max_marks)
            if marks is None:
                problems.append(f"row {line}: teacher_marks must be a number from 0 to {grade.max_marks}")
                continue
            pairs.append({
                "student_name": submission.student_name or "Unnamed student",
                "question": region.question_id,
                "ai_marks": grade.ai_awarded_marks,
                "teacher_marks": marks,
                "max_marks": grade.max_marks,
                "text_corrected": region.original_ocr_text is not None,
            })
        if problems:
            more = f", and {len(problems) - MAX_LISTED} more" if len(problems) > MAX_LISTED else ""
            raise ValueError(f"Please fix the sheet: {'; '.join(problems[:MAX_LISTED])}{more}")
        if not pairs:
            raise ValueError("The teacher_marks column is empty. Fill it in for at least one answer.")

        by_question = defaultdict(list)
        for pair in pairs:
            by_question[pair["question"]].append(pair)
        different = [pair for pair in pairs if pair["ai_marks"] != pair["teacher_marks"]]
        different.sort(key=lambda p: abs(p["ai_marks"] - p["teacher_marks"]) / p["max_marks"], reverse=True)
        return {
            **_statistics(pairs),
            "graded_answers": len(answers),
            "small_sample": len(pairs) < SMALL_SAMPLE,
            "corrected_texts": sum(pair["text_corrected"] for pair in pairs),
            "questions": [{"question": name, **_statistics(group)} for name, group in sorted(by_question.items())],
            "largest_differences": different[:MAX_LISTED],
        }
