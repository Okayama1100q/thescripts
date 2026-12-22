from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from app.schemas.evaluation import QuestionEvaluationOutput, RubricStepSpec


class GradingValidationError(ValueError):
    """Raised when an AI grading response violates strict deterministic invariants."""


def _quantize_to_increment(value: Decimal, increment: Decimal) -> Decimal:
    """Validate/snap a mark value to the teacher-configured increment."""
    if increment <= Decimal("0"):
        return value
    steps = (value / increment).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return (steps * increment).quantize(Decimal("0.01"))


def validate_and_score_question(
    raw_ai_output: Dict[str, Any],
    rubric_steps: List[RubricStepSpec],
    question_maximum_marks: Decimal,
    permitted_increment: Decimal = Decimal("0.50"),
    valid_page_numbers: List[int] | None = None,
) -> Tuple[QuestionEvaluationOutput, List[str]]:
    """
    Strictly validate an AI grading response and independently compute the final score
    using exact Decimal arithmetic. Never trust an AI-generated total.
    """
    warnings: List[str] = []
    parsed = QuestionEvaluationOutput.model_validate(raw_ai_output)

    # 1. Verify rubric step maximums match question maximum
    rubric_sum = sum((s.maximum_marks for s in rubric_steps), Decimal("0"))
    if rubric_sum != question_maximum_marks:
        raise GradingValidationError(
            f"Rubric step maximums ({rubric_sum}) do not match question maximum ({question_maximum_marks})."
        )

    # 2. Verify every rubric step appears exactly once
    expected_ids = [s.rubric_step_id for s in rubric_steps]
    actual_ids = [s.rubric_step_id for s in parsed.steps]
    if len(actual_ids) != len(set(actual_ids)):
        raise GradingValidationError("Duplicate rubric_step_id in grading response.")
    if set(actual_ids) != set(expected_ids):
        missing = set(expected_ids) - set(actual_ids)
        extra = set(actual_ids) - set(expected_ids)
        raise GradingValidationError(f"Rubric step mismatch. Missing={missing}, Extra={extra}")

    spec_by_id = {s.rubric_step_id: s for s in rubric_steps}
    computed_total = Decimal("0")

    for step in parsed.steps:
        spec = spec_by_id[step.rubric_step_id]

        # 3. Step maximum must match rubric
        if step.maximum_marks != spec.maximum_marks:
            step.maximum_marks = spec.maximum_marks
            warnings.append(f"Corrected maximum_marks for {step.rubric_step_id} to {spec.maximum_marks}.")

        # 4. No negative marks and no step exceeds its maximum
        if step.awarded_marks < Decimal("0"):
            raise GradingValidationError(f"Negative marks on {step.rubric_step_id}.")
        if step.awarded_marks > spec.maximum_marks:
            warnings.append(f"Clamped {step.rubric_step_id} awarded_marks from {step.awarded_marks} to {spec.maximum_marks}.")
            step.awarded_marks = spec.maximum_marks

        # 5. Enforce teacher-configured mark increment
        snapped = _quantize_to_increment(step.awarded_marks, permitted_increment)
        if snapped != step.awarded_marks:
            warnings.append(
                f"Adjusted {step.rubric_step_id} from {step.awarded_marks} to {snapped} to match increment {permitted_increment}."
            )
            step.awarded_marks = min(snapped, spec.maximum_marks)

        # 6. Validate page reference if provided
        if valid_page_numbers and step.page_number is not None and step.page_number not in valid_page_numbers:
            warnings.append(
                f"Step {step.rubric_step_id} referenced page {step.page_number} outside student answer pages {valid_page_numbers}."
            )
            parsed.review_required = True

        computed_total += step.awarded_marks

    # 7. Independently calculate final score; never trust AI-generated total
    if computed_total > question_maximum_marks:
        computed_total = question_maximum_marks
    parsed.maximum_marks = question_maximum_marks
    parsed.awarded_marks = computed_total.quantize(Decimal("0.01"))

    if parsed.awarded_marks == Decimal("0"):
        if all(s.status == "missing" for s in parsed.steps):
            parsed.status = "unattempted"
        else:
            parsed.status = "incorrect"
    elif parsed.awarded_marks == question_maximum_marks:
        parsed.status = "correct"
    else:
        parsed.status = "partially_correct"

    if parsed.alternative_method_used:
        parsed.review_required = True
        warnings.append("Alternative solution method used; flagged for teacher verification.")

    return parsed, warnings


def compute_exam_total_with_choice_groups(
    question_scores: Dict[str, Decimal],
    questions: List[Dict[str, Any]],
    choice_groups: List[Dict[str, Any]],
) -> Decimal:
    """
    Compute total marks accurately using exact Decimal arithmetic while respecting internal choice groups
    (selecting the top `required_count` attempted scores per choice group).
    """
    total = Decimal("0")
    grouped_q_ids: set[str] = set()

    for group in choice_groups:
        gid = group["id"]
        req_count = int(group.get("required_count", 1))
        group_qs = [q for q in questions if q.get("choice_group_id") == gid]
        group_scores = sorted(
            [question_scores.get(q["id"], Decimal("0")) for q in group_qs],
            reverse=True,
        )
        total += sum(group_scores[:req_count], Decimal("0"))
        for q in group_qs:
            grouped_q_ids.add(q["id"])

    for q in questions:
        if q["id"] not in grouped_q_ids:
            total += question_scores.get(q["id"], Decimal("0"))

    return total.quantize(Decimal("0.01"))
