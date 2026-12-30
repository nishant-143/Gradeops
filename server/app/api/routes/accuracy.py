"""
Grading accuracy routes: compare the AI's marks with a teacher's.

Endpoints:
- GET /accuracy/{exam_id}/sheet - Marking sheet (CSV) without the AI marks
- POST /accuracy/{exam_id} - Upload the filled sheet, get the comparison
"""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.access import get_exam_for
from app.core.dependencies import require_role
from app.core.supabase import get_db_session
from app.services.accuracy_service import AccuracyService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/accuracy", tags=["accuracy"])

MAX_SHEET_BYTES = 5 * 1024 * 1024


@router.get("/{exam_id}/sheet")
def download_marking_sheet(
    exam_id: str,
    db: Session = Depends(get_db_session),
    user=Depends(require_role("instructor")),
):
    exam = get_exam_for(db, user, exam_id)
    sheet = AccuracyService.marking_sheet(db, exam.id)
    if not sheet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The AI has not graded any answer yet")
    # The byte order mark makes Excel show accented names correctly
    return Response(
        content=sheet.encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=marking_sheet_{exam.id}.csv"},
    )


@router.post("/{exam_id}", response_model=dict)
def compare_with_teacher(
    exam_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
    user=Depends(require_role("instructor")),
):
    exam = get_exam_for(db, user, exam_id)
    content = file.file.read(MAX_SHEET_BYTES + 1)
    if len(content) > MAX_SHEET_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The sheet is too large")
    try:
        return AccuracyService.compare(db, exam.id, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
