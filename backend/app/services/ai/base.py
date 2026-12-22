from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


class AIProviderError(RuntimeError):
    """Raised when the configured AI provider fails or returns invalid data."""


class AIUnavailableError(RuntimeError):
    """Raised when AI is not configured, ineligible, or blocked by student-data policy."""


@dataclass
class AIUsageMetrics:
    provider: str
    model: str
    tokens_input: int = 0
    tokens_output: int = 0
    estimated_cost_usd: float = 0.0


class AIService(ABC):
    """Provider-independent AI service interface for OCR, extraction, generation, and evaluation."""

    @abstractmethod
    async def extract_question_paper(
        self,
        file_bytes: bytes,
        mime_type: str,
        subject_name: str,
        class_level: str,
    ) -> tuple[Dict[str, Any], AIUsageMetrics]:
        """Extract sections, questions, LaTeX, diagrams, internal choices, and marks from a question paper."""

    @abstractmethod
    async def generate_answer_solution(
        self,
        question_text: str,
        maximum_marks: float,
        subject_name: str,
        class_level: str,
        instructions: str = "",
        diagram_context: str = "",
    ) -> tuple[Dict[str, Any], AIUsageMetrics]:
        """Generate a complete solution, step-wise marking rubric, and alternative methods (draft until teacher approval)."""

    @abstractmethod
    async def ocr_handwritten_page(
        self,
        image_bytes: bytes,
        mime_type: str,
        page_number: int,
        subject_name: str,
    ) -> tuple[Dict[str, Any], AIUsageMetrics]:
        """Perform multimodal handwriting OCR on a single preprocessed answer page, returning structured JSON."""

    @abstractmethod
    async def map_answers_to_questions(
        self,
        ocr_pages: List[Dict[str, Any]],
        questions: List[Dict[str, Any]],
    ) -> tuple[Dict[str, Any], AIUsageMetrics]:
        """Map extracted page contents to question IDs, handling out-of-order, multi-page, crossed-out, and choice answers."""

    @abstractmethod
    async def evaluate_question_steps(
        self,
        question: Dict[str, Any],
        rubric_steps: List[Dict[str, Any]],
        expected_solution: Dict[str, Any],
        student_answer_text: str,
        student_latex: List[Any],
        page_numbers: List[int],
        subject_module: str,
        allow_error_carry_forward: bool,
        allow_inferred_steps: bool,
    ) -> tuple[Dict[str, Any], AIUsageMetrics]:
        """Evaluate a student's answer against the approved rubric steps. Student text is strictly untrusted data."""
