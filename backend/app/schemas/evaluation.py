from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class BoundingBox(BaseModel):
    page_number: int = Field(ge=1)
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class UncertainSpan(BaseModel):
    text: str
    reason: str
    page_number: int = Field(ge=1)
    confidence: float = Field(ge=0.0, le=1.0)


class OCRPageOutput(BaseModel):
    page_number: int = Field(ge=1)
    extracted_text: str = ""
    latex_blocks: List[Dict[str, Any]] = Field(default_factory=list)
    question_markers: List[Dict[str, Any]] = Field(default_factory=list)
    diagrams: List[Dict[str, Any]] = Field(default_factory=list)
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    uncertain_spans: List[UncertainSpan] = Field(default_factory=list)
    unreadable_regions: List[BoundingBox] = Field(default_factory=list)
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)


class StepEvaluationOutput(BaseModel):
    rubric_step_id: str
    description: str
    maximum_marks: Decimal
    awarded_marks: Decimal
    status: Literal["correct", "partially_correct", "incorrect", "missing"]
    evidence: str
    page_number: Optional[int] = None
    feedback: str

    @field_validator("maximum_marks", "awarded_marks", mode="before")
    @classmethod
    def coerce_decimal(cls, v: Any) -> Decimal:
        return Decimal(str(v))

    @field_validator("awarded_marks")
    @classmethod
    def non_negative_award(cls, v: Decimal) -> Decimal:
        if v < Decimal("0"):
            raise ValueError("Step awarded_marks cannot be negative.")
        return v


class ErrorItem(BaseModel):
    type: str
    description: str
    marks_deducted: Decimal = Decimal("0")

    @field_validator("marks_deducted", mode="before")
    @classmethod
    def coerce_decimal(cls, v: Any) -> Decimal:
        return Decimal(str(v))


class QuestionEvaluationOutput(BaseModel):
    question_number: str
    maximum_marks: Decimal
    awarded_marks: Decimal = Decimal("0")  # Overwritten by backend deterministic sum
    status: Literal["correct", "partially_correct", "incorrect", "unattempted"]
    review_required: bool = False
    steps: List[StepEvaluationOutput]
    errors: List[ErrorItem] = Field(default_factory=list)
    feedback: str
    alternative_method_used: bool = False
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("maximum_marks", "awarded_marks", mode="before")
    @classmethod
    def coerce_decimal(cls, v: Any) -> Decimal:
        return Decimal(str(v))


class RubricStepSpec(BaseModel):
    rubric_step_id: str
    description: str
    expected_expression: Optional[str] = None
    maximum_marks: Decimal
    is_mandatory: bool = True
    keywords: List[str] = Field(default_factory=list)

    @field_validator("maximum_marks", mode="before")
    @classmethod
    def coerce_decimal(cls, v: Any) -> Decimal:
        return Decimal(str(v))
