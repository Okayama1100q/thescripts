from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Dict, List

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin
from app.schemas.evaluation import RubricStepSpec
from app.services.ai.factory import get_ai_service
from app.services.evaluation.grading_validator import (
    GradingValidationError,
    compute_exam_total_with_choice_groups,
    validate_and_score_question,
)
from app.services.evaluation.preprocessing import (
    detect_duplicate_pages,
    extract_pdf_pages_as_images,
    preprocess_page_image,
)
from app.services.evaluation.subject_modules import run_subject_post_validation

logger = logging.getLogger(__name__)


async def run_submission_evaluation_pipeline(
    submission_id: str,
    job_id: str,
    settings: Settings | None = None,
) -> Dict[str, Any]:
    """
    Execute the complete 6-stage evaluation pipeline for a student submission:
      1. Document Preprocessing
      2. Handwriting OCR
      3. Question Mapping
      4. Step Evaluation
      5. Mathematical Validation (SymPy)
      6. Strict Grading Output + Review Flags + Teacher Notification
    """
    cfg = settings or get_settings()
    sb = get_supabase_admin()

    def update_job(status: str, stage: str, **extra: Any) -> None:
        sb.table("evaluation_jobs").update({"status": status, "current_stage": stage, **extra}).eq("id", job_id).execute()

    # Load submission, exam, student profile & consent
    sub_res = sb.table("submissions").select("*").eq("id", submission_id).single().execute()
    submission = sub_res.data
    exam_res = sb.table("examinations").select("*, subjects(*)").eq("id", submission["examination_id"]).single().execute()
    exam = exam_res.data
    subject = exam.get("subjects") or {}
    subject_name = subject.get("name", "Mathematics")
    subject_module = subject.get("evaluation_module", "mathematics")

    student_profile = (
        sb.table("student_profiles")
        .select("date_of_birth, ai_consent_verified")
        .eq("profile_id", submission["student_id"])
        .maybe_single()
        .execute()
        .data
        or {}
    )

    ai_service = get_ai_service(
        settings=cfg,
        ai_consent_verified=bool(student_profile.get("ai_consent_verified", True)),
    )

    total_in_tokens = 0
    total_out_tokens = 0
    total_cost = 0.0

    def record_usage(usage: Any) -> None:
        nonlocal total_in_tokens, total_out_tokens, total_cost
        total_in_tokens += usage.tokens_input
        total_out_tokens += usage.tokens_output
        total_cost += usage.estimated_cost_usd

    # ------------------------------------------------------------------
    # STAGE 1: DOCUMENT PREPROCESSING
    # ------------------------------------------------------------------
    update_job("PREPROCESSING", "Downloading and preprocessing answer pages")
    sb.table("submissions").update({"status": "PROCESSING"}).eq("id", submission_id).execute()

    pages_res = (
        sb.table("submission_pages")
        .select("*")
        .eq("submission_id", submission_id)
        .order("page_number")
        .execute()
    )
    raw_pages = pages_res.data or []
    processed_pages = []
    expanded_page_num = 1

    for page_row in raw_pages:
        raw_bytes = sb.storage.from_(page_row["original_bucket"]).download(page_row["original_path"])
        if page_row["original_path"].lower().endswith(".pdf"):
            pdf_imgs = extract_pdf_pages_as_images(raw_bytes)
            for img_bytes in pdf_imgs:
                proc = preprocess_page_image(img_bytes, expanded_page_num, page_row.get("rotation_degrees", 0))
                processed_pages.append((page_row["id"], proc))
                expanded_page_num += 1
        else:
            proc = preprocess_page_image(raw_bytes, page_row["page_number"], page_row.get("rotation_degrees", 0))
            processed_pages.append((page_row["id"], proc))
            expanded_page_num += 1

    dup_pages = detect_duplicate_pages([p for _, p in processed_pages])

    for page_id, proc in processed_pages:
        proc_path = f"{submission['student_id']}/{submission_id}/page_{proc.page_number}.png"
        sb.storage.from_("processed-pages").upload(
            proc_path,
            proc.image_bytes,
            {"content-type": "image/png", "upsert": "true"},
        )
        is_dup = proc.page_number in dup_pages
        sb.table("submission_pages").update(
            {
                "processed_path": proc_path,
                "quality_metrics": proc.quality_metrics,
                "is_duplicate": is_dup,
                "is_unreadable": proc.is_unreadable,
            }
        ).eq("id", page_id).execute()

        if proc.is_unreadable or proc.is_blurry:
            sb.table("review_flags").insert(
                {
                    "submission_id": submission_id,
                    "flag_type": "unreadable_handwriting" if proc.is_unreadable else "low_quality_image",
                    "severity": "HIGH" if proc.is_unreadable else "MEDIUM",
                    "description": f"Page {proc.page_number} quality warning (blur={proc.blur_score}, brightness={proc.brightness}).",
                }
            ).execute()

    # ------------------------------------------------------------------
    # STAGE 2: HANDWRITING OCR
    # ------------------------------------------------------------------
    update_job("OCR", "Extracting handwritten text and LaTeX")
    ocr_pages_json: List[Dict[str, Any]] = []

    for page_id, proc in processed_pages:
        ocr_json, usage = await ai_service.ocr_handwritten_page(
            image_bytes=proc.image_bytes,
            mime_type=proc.mime_type,
            page_number=proc.page_number,
            subject_name=subject_name,
        )
        record_usage(usage)
        ocr_pages_json.append(ocr_json)

        sb.table("ocr_results").upsert(
            {
                "submission_id": submission_id,
                "page_id": page_id,
                "page_number": proc.page_number,
                "raw_json": ocr_json,
                "extracted_text": ocr_json.get("extracted_text", ""),
                "latex_blocks": ocr_json.get("latex_blocks", []),
                "uncertain_spans": ocr_json.get("uncertain_spans", []),
                "diagrams": ocr_json.get("diagrams", []),
                "tables": ocr_json.get("tables", []),
                "provider": usage.provider,
                "model_name": usage.model,
                "confidence_score": ocr_json.get("confidence_score", 0.0),
            },
            on_conflict="submission_id,page_id",
        ).execute()

        if ocr_json.get("uncertain_spans") or float(ocr_json.get("confidence_score", 1.0)) < 0.7:
            sb.table("review_flags").insert(
                {
                    "submission_id": submission_id,
                    "flag_type": "low_quality_ocr",
                    "severity": "MEDIUM",
                    "description": f"Page {proc.page_number} has uncertain OCR spans or low confidence ({ocr_json.get('confidence_score')}).",
                }
            ).execute()

    sb.table("submissions").update({"status": "OCR_COMPLETED"}).eq("id", submission_id).execute()

    # ------------------------------------------------------------------
    # STAGE 3: QUESTION MAPPING
    # ------------------------------------------------------------------
    update_job("MAPPING", "Mapping handwritten answers to questions")
    questions = (
        sb.table("questions")
        .select("*")
        .eq("examination_id", exam["id"])
        .order("display_order")
        .execute()
        .data
        or []
    )
    choice_groups = (
        sb.table("question_choice_groups")
        .select("*")
        .eq("examination_id", exam["id"])
        .execute()
        .data
        or []
    )

    mapping_result, map_usage = await ai_service.map_answers_to_questions(ocr_pages_json, questions)
    record_usage(map_usage)

    mappings_by_qid: Dict[str, Dict[str, Any]] = {}
    for m in mapping_result.get("mappings", []):
        qid = m["question_id"]
        mappings_by_qid[qid] = m
        sb.table("student_answers").upsert(
            {
                "submission_id": submission_id,
                "question_id": qid,
                "question_number": m["question_number"],
                "extracted_answer_text": m.get("extracted_answer_text", ""),
                "extracted_latex": m.get("extracted_latex", []),
                "page_numbers": m.get("page_numbers", []),
                "mapping_confidence": m.get("mapping_confidence", 1.0),
                "is_crossed_out": bool(m.get("is_crossed_out", False)),
                "is_missing": bool(m.get("is_missing", False)),
            },
            on_conflict="submission_id,question_id",
        ).execute()

        if m.get("needs_review") or float(m.get("mapping_confidence", 1.0)) < 0.75:
            sb.table("review_flags").insert(
                {
                    "submission_id": submission_id,
                    "question_id": qid,
                    "flag_type": "uncertain_question_mapping",
                    "severity": "MEDIUM",
                    "description": m.get("review_reason") or f"Low mapping confidence for Q{m['question_number']}.",
                }
            ).execute()

    # ------------------------------------------------------------------
    # STAGES 4, 5, 6: STEP EVALUATION, SYMPY VALIDATION & STRICT GRADING
    # ------------------------------------------------------------------
    update_job("EVALUATING", "Evaluating rubric steps", total_questions=len(questions), completed_questions=0)
    sb.table("submissions").update({"status": "EVALUATING"}).eq("id", submission_id).execute()

    # Enforce approved & locked Answer Bank before grading student answers
    approved_bank = (
        sb.table("answer_banks")
        .select("*")
        .eq("examination_id", exam["id"])
        .eq("status", "APPROVED")
        .maybe_single()
        .execute()
        .data
    )
    if not approved_bank:
        update_job(
            "COMPLETED",
            "AWAITING_APPROVED_ANSWER_BANK",
            total_questions=len(questions),
            completed_questions=0,
        )
        sb.table("submissions").update({"status": "OCR_COMPLETED"}).eq("id", submission_id).execute()
        return {
            "submission_id": submission_id,
            "status": "OCR_COMPLETED",
            "stage": "AWAITING_APPROVED_ANSWER_BANK",
            "message": "Handwriting OCR completed. Evaluation will run automatically once the Answer Bank is approved.",
        }

    # Create or load evaluation record
    existing_eval = sb.table("evaluations").select("*").eq("submission_id", submission_id).maybe_single().execute().data
    if existing_eval:
        evaluation_id = existing_eval["id"]
    else:
        ev_ins = (
            sb.table("evaluations")
            .insert(
                {
                    "submission_id": submission_id,
                    "examination_id": exam["id"],
                    "student_id": submission["student_id"],
                    "maximum_marks": float(exam["maximum_marks"]),
                }
            )
            .execute()
        )
        evaluation_id = ev_ins.data[0]["id"]

    question_scores: Dict[str, Decimal] = {}
    any_review_required = False

    for idx, q in enumerate(questions, start=1):
        qid = q["id"]

        # Never overwrite manual teacher corrections during automatic re-evaluation
        existing_qe = (
            sb.table("question_evaluations")
            .select("*")
            .eq("evaluation_id", evaluation_id)
            .eq("question_id", qid)
            .maybe_single()
            .execute()
            .data
        )
        if existing_qe and existing_qe.get("has_teacher_override"):
            question_scores[qid] = Decimal(str(existing_qe["final_awarded_marks"]))
            update_job("EVALUATING", f"Preserved manual override for Q{q['question_number']}", completed_questions=idx)
            continue

        sol = (
            sb.table("answer_solutions")
            .select("*")
            .eq("answer_bank_id", approved_bank["id"])
            .eq("question_id", qid)
            .maybe_single()
            .execute()
            .data
            or {}
        )
        rubric = sb.table("marking_rubrics").select("*").eq("question_id", qid).maybe_single().execute().data or {}
        steps_raw = (
            sb.table("rubric_steps")
            .select("*")
            .eq("rubric_id", rubric["id"])
            .order("step_order")
            .execute()
            .data
            if rubric
            else []
        )

        if not steps_raw:
            # Fallback single-step rubric if teacher hasn't split steps
            steps_raw = [
                {
                    "rubric_step_id": "step_1",
                    "description": "Complete solution",
                    "maximum_marks": q["maximum_marks"],
                    "is_mandatory": True,
                    "keywords": [],
                }
            ]

        rubric_specs = [
            RubricStepSpec(
                rubric_step_id=s.get("step_key") or s.get("rubric_step_id", "step_1"),
                description=s["description"],
                expected_expression=s.get("expected_expression"),
                maximum_marks=Decimal(str(s["maximum_marks"])),
                is_mandatory=s.get("is_mandatory", True),
                keywords=s.get("keywords", []),
            )
            for s in steps_raw
        ]

        mapped = mappings_by_qid.get(qid, {})
        student_text = mapped.get("extracted_answer_text", "")
        student_latex = mapped.get("extracted_latex", [])
        page_nums = mapped.get("page_numbers", [])

        raw_eval, eval_usage = await ai_service.evaluate_question_steps(
            question=q,
            rubric_steps=[s.model_dump(mode="json") for s in rubric_specs],
            expected_solution=sol,
            student_answer_text=student_text,
            student_latex=student_latex,
            page_numbers=page_nums,
            subject_module=subject_module,
            allow_error_carry_forward=bool(rubric.get("allow_error_carry_forward", True)),
            allow_inferred_steps=bool(rubric.get("allow_inferred_steps", False)),
        )
        record_usage(eval_usage)

        sympy_report = run_subject_post_validation(subject_module, steps_raw, student_latex)

        try:
            validated_q, val_warnings = validate_and_score_question(
                raw_ai_output=raw_eval,
                rubric_steps=rubric_specs,
                question_maximum_marks=Decimal(str(q["maximum_marks"])),
                permitted_increment=Decimal(str(q.get("permitted_increment", "0.50"))),
                valid_page_numbers=page_nums or None,
            )
        except GradingValidationError as exc:
            any_review_required = True
            sb.table("review_flags").insert(
                {
                    "submission_id": submission_id,
                    "question_id": qid,
                    "flag_type": "invalid_grading_response",
                    "severity": "HIGH",
                    "description": str(exc),
                }
            ).execute()
            update_job("EVALUATING", f"Flagged Q{q['question_number']} for invalid grading output", completed_questions=idx)
            continue

        if validated_q.review_required or val_warnings:
            any_review_required = True

        qe_payload = {
            "evaluation_id": evaluation_id,
            "question_id": qid,
            "question_number": q["question_number"],
            "maximum_marks": float(validated_q.maximum_marks),
            "ai_awarded_marks": float(validated_q.awarded_marks),
            "final_awarded_marks": float(validated_q.awarded_marks),
            "status": validated_q.status,
            "review_required": validated_q.review_required,
            "ai_feedback": validated_q.feedback,
            "errors_json": [e.model_dump(mode="json") for e in validated_q.errors],
            "sympy_validation_json": sympy_report,
            "raw_ai_response": raw_eval,
        }
        qe_res = sb.table("question_evaluations").upsert(qe_payload, on_conflict="evaluation_id,question_id").execute()
        qe_id = qe_res.data[0]["id"]

        for step in validated_q.steps:
            sb.table("step_evaluations").upsert(
                {
                    "question_evaluation_id": qe_id,
                    "rubric_step_id": step.rubric_step_id,
                    "description": step.description,
                    "maximum_marks": float(step.maximum_marks),
                    "ai_awarded_marks": float(step.awarded_marks),
                    "final_awarded_marks": float(step.awarded_marks),
                    "status": step.status,
                    "evidence": step.evidence,
                    "page_number": step.page_number,
                    "feedback": step.feedback,
                },
                on_conflict="question_evaluation_id,rubric_step_id",
            ).execute()

        question_scores[qid] = validated_q.awarded_marks
        update_job("EVALUATING", f"Evaluated Q{q['question_number']}", completed_questions=idx)

    final_total = compute_exam_total_with_choice_groups(question_scores, questions, choice_groups)
    max_marks = Decimal(str(exam["maximum_marks"]))
    pct = ((final_total / max_marks) * Decimal("100")).quantize(Decimal("0.01")) if max_marks > 0 else Decimal("0")

    sb.table("evaluations").update(
        {
            "ai_total_marks": float(final_total),
            "final_total_marks": float(final_total),
            "percentage": float(pct),
        }
    ).eq("id", evaluation_id).execute()

    final_sub_status = "REVIEW_REQUIRED" if any_review_required else "EVALUATED"
    sb.table("submissions").update({"status": final_sub_status}).eq("id", submission_id).execute()

    update_job(
        "COMPLETED",
        "Evaluation complete",
        ai_tokens_input=total_in_tokens,
        ai_tokens_output=total_out_tokens,
        estimated_cost_usd=total_cost,
    )

    # Notify teacher (never auto-publish results)
    sb.table("notifications").insert(
        {
            "recipient_id": exam["teacher_id"],
            "title": f"Evaluation ready: {exam['title']}",
            "message": f"Submission {submission_id[:8]} scored {final_total}/{max_marks} ({final_sub_status}).",
            "link_url": f"/teacher/studio/{submission_id}",
        }
    ).execute()

    return {
        "submission_id": submission_id,
        "evaluation_id": evaluation_id,
        "final_total_marks": float(final_total),
        "maximum_marks": float(max_marks),
        "status": final_sub_status,
    }
