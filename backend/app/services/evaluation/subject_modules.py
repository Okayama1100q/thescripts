from __future__ import annotations

from typing import Any, Dict, List
from app.services.evaluation.math_validator import check_algebraic_equivalence


class SubjectEvaluatorConfig:
    """Subject-specific grading focus for CBSE Class 12 (Physics and Mathematics)."""

    ALLOWED_SUBJECT_CODES = {"MATH-12", "PHYS-12"}
    ALLOWED_SUBJECT_NAMES = {"Mathematics", "Physics"}

    MODULES = {
        "mathematics": {
            "focus": "Mathematical equivalence, alternative valid methods, step marking, integration constants, domain assumptions.",
            "requires_sympy": True,
            "requires_units": False,
        },
        "physics": {
            "focus": "Formula selection, derivations, numerical substitution, SI units, vector directions, graphs, and circuit diagrams.",
            "requires_sympy": True,
            "requires_units": True,
        },
    }

    @classmethod
    def get_config(cls, module_name: str) -> Dict[str, Any]:
        return cls.MODULES.get(module_name.lower(), cls.MODULES["mathematics"])


def run_subject_post_validation(
    subject_module: str,
    rubric_steps: List[Dict[str, Any]],
    student_latex: List[Any],
) -> Dict[str, Any]:
    """Run deterministic subject-specific checks (SymPy equivalence on Math/Physics steps)."""
    cfg = SubjectEvaluatorConfig.get_config(subject_module)
    if not cfg["requires_sympy"]:
        return {"sympy_checked": False, "checks": []}

    checks = []
    student_exprs = [
        item.get("latex", "") if isinstance(item, dict) else str(item)
        for item in student_latex
        if item
    ]

    for step in rubric_steps:
        expected_expr = step.get("expected_expression")
        if not expected_expr or not student_exprs:
            continue

        is_integral_step = "integral" in step.get("description", "").lower() or "\\int" in expected_expr
        best_match = None
        for s_expr in student_exprs:
            res = check_algebraic_equivalence(
                expected_expr,
                s_expr,
                ignore_integration_constant=is_integral_step,
            )
            if res.equivalent is True:
                best_match = res
                break
            if best_match is None:
                best_match = res

        if best_match is not None:
            checks.append(
                {
                    "rubric_step_id": step.get("rubric_step_id"),
                    "expected_expression": expected_expr,
                    "valid": best_match.valid,
                    "equivalent": best_match.equivalent,
                    "reason": best_match.reason,
                    "needs_review": best_match.needs_review,
                }
            )

    return {"sympy_checked": True, "checks": checks}
