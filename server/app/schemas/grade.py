"""
Pydantic schemas for Grade API validation.
Separate from ORM models (app/models/grade.py).
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator


class TAStatusEnum(str, Enum):
    """TA decision status."""
    PENDING = "pending"
    APPROVED = "approved"
    OVERRIDDEN = "overridden"


class CriterionResultBase(BaseModel):
    """Result for a single criterion."""
    id: str = Field(..., description="Criterion ID")
    awarded: int = Field(..., ge=0, description="Marks awarded")
    justification: str = Field(..., description="Why this score")


class GradeBase(BaseModel):
    """Base grade schema."""
    awarded_marks: Optional[int] = Field(None, ge=0, description="Marks awarded")
    ai_awarded_marks: Optional[int] = Field(None, ge=0, description="Original AI marks")
    max_marks: int = Field(..., ge=0, description="Total possible marks")
    criteria_breakdown: List[CriterionResultBase] = Field(..., description="Per-criterion scores")
    ai_criteria_breakdown: List[CriterionResultBase] = Field(default=[], description="Immutable AI breakdown")
    justification: str = Field(..., max_length=2000, description="Grade explanation")
    ai_justification: str = Field(default="", description="Immutable AI justification")
    confidence_score: float = Field(..., ge=0, le=1, description="AI confidence (0-1)")
    ai_confidence_score: float = Field(default=0, ge=0, le=1, description="Immutable AI confidence")
    plagiarism_flag: bool = Field(default=False, description="Plagiarism detected?")
    similar_submission_ids: List[str] = Field(default=[], description="Similar submissions")
    ta_note: Optional[str] = Field(None, description="TA review note")


class GradeCreate(GradeBase):
    """Schema for creating a grade (from LangGraph)."""
    answer_region_id: UUID = Field(..., description="AnswerRegion UUID")

    @model_validator(mode="after")
    def validate_awarded_marks(self):
        """Ensure awarded_marks <= max_marks."""
        if self.awarded_marks is not None and self.awarded_marks > self.max_marks:
            raise ValueError("awarded_marks cannot exceed max_marks")
        return self


class GradeUpdate(BaseModel):
    """Schema for updating a grade (TA override)."""
    awarded_marks: Optional[int] = None
    ta_status: Optional[TAStatusEnum] = None
    justification: Optional[str] = None
    criteria_breakdown: Optional[List[CriterionResultBase]] = None


class GradeApprove(BaseModel):
    """Schema for TA grade approval."""
    feedback: Optional[str] = Field(None, max_length=1000, description="TA feedback")
    awarded_marks: Optional[int] = Field(
        None, description="The marks the TA saw. Refused if the answer was graded again since."
    )


class GradeRegrade(BaseModel):
    """Schema for grading an answer again with corrected text."""
    extracted_text: str = Field(..., max_length=50000, description="What the student really wrote")

    @field_validator("extracted_text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The text cannot be empty")
        return value


class GradeOverride(BaseModel):
    """Schema for TA grade override."""
    criteria_breakdown: List[CriterionResultBase] = Field(..., description="Adjusted criterion scores")
    reason: str = Field(..., min_length=1, max_length=1900, description="Reason for override")


class GradeResponse(GradeBase):
    """Schema for grade API response."""
    id: UUID = Field(..., description="Grade UUID")
    answer_region_id: UUID = Field(..., description="AnswerRegion UUID")
    ta_status: TAStatusEnum = Field(..., description="TA review status")
    overridden_by: Optional[UUID] = Field(None, description="TA user ID who overrode")
    overridden_at: Optional[datetime] = Field(None, description="Override timestamp")
    created_at: datetime = Field(..., description="When grade was created")
    updated_at: datetime = Field(..., description="When TA made decision")
    
    class Config:
        from_attributes = True


class GradeQueueResponse(BaseModel):
    """Schema for TA review queue item."""
    grade: GradeResponse
    submission_id: Optional[UUID] = Field(None, description="Submission UUID")
    student_name: Optional[str] = Field(None, description="Student name")
    similar_students: List[str] = Field(default=[], description="Students with a very similar answer")
    criteria: List[Dict[str, Any]] = Field(default=[], description="Rubric criteria with id, description and marks")
    ocr_confidence: Optional[float] = Field(None, description="How sure the OCR engine was (0-1)")
    text_corrected: bool = Field(False, description="Whether a person corrected the OCR text")
    question_id: str = Field(..., description="Question ID")
    image_url: str = Field(..., description="Answer image URL")
    extracted_text: Optional[str] = Field(None, description="OCR'd text")


class GradeQueueListResponse(BaseModel):
    """Schema for list of grades in TA queue."""
    queue: List[GradeQueueResponse]
    total: int = Field(..., description="Total items in queue")
    pending_count: int = Field(..., description="Pending TA review")
    approved_count: int = Field(..., description="TA approved")
    overridden_count: int = Field(..., description="TA overridden")
