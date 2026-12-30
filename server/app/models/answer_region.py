"""
AnswerRegion model for cropped answer images per question.
One answer region = one question's answer from one student.

Lifecycle:
    1. Created by OpenCV when processing submission PDF
    2. OCR'd by Qwen-VL on HF Spaces
    3. Graded by LangGraph pipeline
    4. TA reviews and approves/overrides in dashboard

Note: This is the ORM model (database schema).
For API validation, use schemas/answer_region.py
"""

from datetime import datetime
from sqlalchemy import Column, String, DateTime, Float, func, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
import uuid

from .base import Base


class AnswerRegion(Base):
    """
    Represents a cropped answer image for one question answered by one student.
    
    Created when:
        - PDF is uploaded and split into pages
        - OpenCV crops each question's answer region
        - Image stored in Supabase Storage (answer-images bucket)
    
    Then:
        - Qwen-VL OCRs the image (returns extracted_text)
        - LangGraph grades the text
        - TA reviews the grade in dashboard
    
    Attributes:
        id: Unique region identifier
        submission_id: FK to submissions
        question_id: Question number/ID (string for flexibility)
        image_url: URL to cropped image in Supabase Storage (answer-images bucket)
        extracted_text: OCR'd text from image (filled by Qwen-VL)
        created_at: When region was cropped
        updated_at: When OCR/grading happened
    
    Constraints:
        - image_url should point to answer-images bucket
        - extracted_text filled after OCR (initially nullable)
    """
    __tablename__ = "answer_regions"
    __table_args__ = {"schema": "public"}

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
        comment="Unique answer region identifier"
    )
    
    submission_id = Column(
        UUID(as_uuid=True),
        ForeignKey("public.submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="FK to submissions"
    )
    
    question_id = Column(
        String(50),
        nullable=False,
        comment="Question ID/number (e.g., 'Q1', 'Q2a', etc.)"
    )
    
    image_url = Column(
        String(500),
        nullable=False,
        comment="URL to cropped answer image in Supabase Storage (answer-images bucket)"
    )
    
    extracted_text = Column(
        Text,
        nullable=True,
        comment="OCR'd text from image (filled by the OCR service)"
    )

    ocr_confidence = Column(
        Float,
        nullable=True,
        comment="How sure the OCR engine was (0-1). Null if OCR has not run."
    )

    original_ocr_text = Column(
        Text,
        nullable=True,
        comment="What OCR read before a person corrected it. Null if never corrected."
    )

    text_corrected_by = Column(
        UUID(as_uuid=True),
        ForeignKey("public.users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who last corrected the text"
    )
    
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="When answer region was created (image cropped)"
    )
    
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="When OCR/grading updated this record"
    )

    def __repr__(self) -> str:
        return (
            f"<AnswerRegion(id={self.id}, submission_id={self.submission_id}, "
            f"question={self.question_id})>"
        )
    
    def correct_text(self, text: str, user_id) -> None:
        """Replace the OCR text with what a person read, keeping the first OCR text."""
        if self.original_ocr_text is None:
            self.original_ocr_text = self.extracted_text or ""
        self.extracted_text = text
        self.text_corrected_by = user_id
        # A person typed this text, so the OCR score no longer applies.
        self.ocr_confidence = None

    def has_extraction(self) -> bool:
        """Check if OCR has extracted text from this answer region."""
        return self.extracted_text is not None and len(self.extracted_text.strip()) > 0
