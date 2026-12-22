from decimal import Decimal
import pytest

from app.core.config import Settings
from app.schemas.evaluation import RubricStepSpec
from app.services.evaluation.grading_validator import (
    GradingValidationError,
    compute_exam_total_with_choice_groups,
    validate_and_score_question,
)
from app.services.evaluation.math_validator import (
    check_algebraic_equivalence,
    verify_derivative,
    verify_integral,
)
from app.services.evaluation.preprocessing import (
    detect_duplicate_pages,
    extract_pdf_pages_as_images,
    preprocess_page_image,
)
from app.services.pdf_generator import generate_evaluated_pdf


def test_sympy_algebraic_equivalence_and_calculus():
    res = check_algebraic_equivalence(r"\frac{x^2 - 1}{x - 1}", "x + 1")
    assert res.valid is True
    assert res.equivalent is True

    deriv = verify_derivative("x^3 + 2*x", "x", "3*x^2 + 2")
    assert deriv.equivalent is True

    integ = verify_integral("x * exp(x)", "x", "x*exp(x) - exp(x) + C")
    assert integ.equivalent is True


def test_sympy_rejects_arbitrary_code_execution():
    res = check_algebraic_equivalence("__import__('os').system('echo pwned')", "1")
    assert res.valid is False
    assert res.needs_review is True


def test_strict_grading_validator_ignores_ai_total_and_computes_decimal():
    rubric = [
        RubricStepSpec(rubric_step_id="step_1", description="Method", maximum_marks=Decimal("1.0")),
        RubricStepSpec(rubric_step_id="step_2", description="Substitution", maximum_marks=Decimal("2.0")),
        RubricStepSpec(rubric_step_id="step_3", description="Final result", maximum_marks=Decimal("2.0")),
    ]
    # AI deliberately lies about total (claims 5), backend must recompute 1 + 2 + 1 = 4.00
    raw_ai = {
        "question_number": "32",
        "maximum_marks": 5,
        "awarded_marks": 5,
        "status": "correct",
        "review_required": False,
        "steps": [
            {"rubric_step_id": "step_1", "description": "Method", "maximum_marks": 1, "awarded_marks": 1, "status": "correct", "evidence": "Integration by parts", "page_number": 1, "feedback": "OK"},
            {"rubric_step_id": "step_2", "description": "Substitution", "maximum_marks": 2, "awarded_marks": 2, "status": "correct", "evidence": "uv - int v du", "page_number": 1, "feedback": "OK"},
            {"rubric_step_id": "step_3", "description": "Final result", "maximum_marks": 2, "awarded_marks": 1, "status": "partially_correct", "evidence": "sign error", "page_number": 1, "feedback": "Sign error"},
        ],
        "errors": [{"type": "sign_error", "description": "Sign error", "marks_deducted": 1}],
        "feedback": "Check final sign.",
    }
    validated, _ = validate_and_score_question(raw_ai, rubric, Decimal("5.0"), Decimal("0.5"), [1])
    assert validated.awarded_marks == Decimal("4.00")
    assert validated.status == "partially_correct"


def test_strict_grading_validator_rejects_missing_rubric_step():
    rubric = [
        RubricStepSpec(rubric_step_id="step_1", description="Step 1", maximum_marks=Decimal("2.0")),
        RubricStepSpec(rubric_step_id="step_2", description="Step 2", maximum_marks=Decimal("2.0")),
    ]
    raw_ai = {
        "question_number": "1",
        "maximum_marks": 4,
        "awarded_marks": 2,
        "status": "partially_correct",
        "steps": [
            {"rubric_step_id": "step_1", "description": "Step 1", "maximum_marks": 2, "awarded_marks": 2, "status": "correct", "evidence": "ok", "page_number": 1, "feedback": "ok"}
        ],
        "feedback": "ok",
    }
    with pytest.raises(GradingValidationError):
        validate_and_score_question(raw_ai, rubric, Decimal("4.0"))


def test_internal_choice_group_scoring():
    questions = [
        {"id": "q1", "choice_group_id": None},
        {"id": "q2a", "choice_group_id": "cg1"},
        {"id": "q2b", "choice_group_id": "cg1"},
    ]
    choice_groups = [{"id": "cg1", "required_count": 1}]
    scores = {"q1": Decimal("4.0"), "q2a": Decimal("2.5"), "q2b": Decimal("4.5")}
    total = compute_exam_total_with_choice_groups(scores, questions, choice_groups)
    assert total == Decimal("8.50")


def test_ai_eligibility_and_underage_guardrails():
    cfg = Settings(GEMINI_API_KEY="real-key", AI_PROVIDER_ELIGIBLE=True, AI_STUDENT_DATA_COMPLIANT=True, AI_ALLOW_UNDERAGE_PROCESSING=False, MINIMUM_STUDENT_AGE_FOR_AI=13)
    ok, _ = cfg.check_ai_eligibility(student_age=17, ai_consent_verified=True)
    assert ok is True

    underage_ok, reason = cfg.check_ai_eligibility(student_age=11, ai_consent_verified=True)
    assert underage_ok is False
    assert "underage" in (reason or "").lower()


def test_preprocessing_and_evaluated_pdf_generation():
    from PIL import Image, ImageDraw
    import io

    img = Image.new("RGB", (600, 800), (248, 248, 246))
    draw = ImageDraw.Draw(img)
    draw.text((40, 60), "Q32. I = integral x e^x dx = x e^x - e^x + C", fill=(23, 23, 23))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw_png = buf.getvalue()

    proc1 = preprocess_page_image(raw_png, page_number=1)
    proc2 = preprocess_page_image(raw_png, page_number=2)
    assert proc1.width > 0
    assert detect_duplicate_pages([proc1, proc2]) == [2]

    pdf_bytes = generate_evaluated_pdf(
        page_images=[proc1.image_bytes],
        annotations=[{"page_number": 1, "annotation_type": "tick", "coordinates": {"x": 0.8, "y": 0.2}}],
        question_evaluations=[{"question_number": "32", "final_awarded_marks": 4.0, "maximum_marks": 5.0, "ai_feedback": "Good method"}],
        exam_title="CBSE Class 12 Mathematics",
        student_name="Aarav Verma",
        total_marks=4.0,
        maximum_marks=5.0,
    )
    assert pdf_bytes.startswith(b"%PDF")
    extracted = extract_pdf_pages_as_images(pdf_bytes)
    assert len(extracted) == 2
