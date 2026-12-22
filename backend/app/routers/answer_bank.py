from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, require_teacher
from app.core.supabase_client import create_signed_storage_url, first_or_none, get_supabase_admin
from app.services.ai.base import AIUnavailableError
from app.services.ai.factory import get_ai_service
from app.services.answer_bank_generator import (
    _save_solution_and_rubric,
    is_generation_running,
    process_uploaded_answer_bank_file,
    run_answer_bank_generation_job,
)
from app.workers.tasks import evaluate_submission_task

router = APIRouter(prefix="/answer-bank", tags=["answer-bank"])


class SolutionUpdateRequest(BaseModel):
    expected_answer: str
    detailed_solution: str
    mathematical_expressions: List[str] = []
    important_concepts: List[str] = []
    required_formulas: List[str] = []
    alternative_methods: List[Dict[str, Any]] = []
    diagram_requirements: Optional[str] = ""
    common_mistakes: List[str] = []
    unit_requirements: Optional[str] = ""
    teacher_instructions: Optional[str] = ""
    rubric_steps: List[Dict[str, Any]] = []
    allow_error_carry_forward: bool = True
    allow_inferred_steps: bool = False


class GenerateRequest(BaseModel):
    question_ids: Optional[List[str]] = None
    only_missing: bool = True


def _ensure_not_locked(bank: Optional[Dict[str, Any]]) -> None:
    if bank and bank.get("status") == "APPROVED":
        raise HTTPException(
            status_code=409,
            detail="Answer bank is approved and locked. Click 'Unlock & Edit' to create a new revision.",
        )


@router.get("/{exam_id}")
async def get_answer_bank(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    exam = first_or_none(
        sb.table("examinations")
        .select("id, title, maximum_marks, class_level, subjects(name, code)")
        .eq("id", exam_id)
        .eq("teacher_id", teacher.id)
    )
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found.")

    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    sections = (
        sb.table("exam_sections")
        .select("*")
        .eq("examination_id", exam_id)
        .order("display_order")
        .execute()
        .data
        or []
    )
    questions = (
        sb.table("questions")
        .select("*")
        .eq("examination_id", exam_id)
        .order("display_order")
        .execute()
        .data
        or []
    )
    solutions: List[Dict[str, Any]] = []
    if bank:
        solutions = (
            sb.table("answer_solutions")
            .select("*, marking_rubrics(*, rubric_steps(*))")
            .eq("answer_bank_id", bank["id"])
            .execute()
            .data
            or []
        )

    question_file = first_or_none(
        sb.table("question_files")
        .select("id, file_name, page_count, file_size_bytes, mime_type, ocr_extracted_json")
        .eq("examination_id", exam_id)
    )
    generation_job = ((question_file or {}).get("ocr_extracted_json") or {}).get("generation_job")
    if is_generation_running(exam_id) and generation_job:
        generation_job["status"] = "PROCESSING"

    uploaded_files: List[Dict[str, Any]] = []
    try:
        items = sb.storage.from_("answer-banks").list(f"{teacher.id}/{exam_id}") or []
        for item in items:
            name = item.get("name")
            if name and not name.startswith("."):
                path = f"{teacher.id}/{exam_id}/{name}"
                uploaded_files.append(
                    {
                        "name": name,
                        "storage_path": path,
                        "signed_url": create_signed_storage_url("answer-banks", path),
                    }
                )
    except Exception:
        uploaded_files = []

    sol_qids = {s["question_id"] for s in solutions}
    completed_count = len([q for q in questions if q["id"] in sol_qids])
    missing_count = max(0, len(questions) - completed_count)
    counted_marks = sum(float(q.get("maximum_marks") or 0) for q in questions)

    status_label = "NOT_CREATED"
    if generation_job and generation_job.get("status") == "PROCESSING":
        status_label = "PROCESSING"
    elif bank:
        status_label = "APPROVED_LOCKED" if bank.get("status") == "APPROVED" else "DRAFT"

    return {
        "examination": exam,
        "answer_bank": bank,
        "is_locked": bool(bank and bank.get("status") == "APPROVED"),
        "status_label": status_label,
        "sections": sections,
        "questions": questions,
        "solutions": solutions,
        "question_file": (
            {
                "id": question_file["id"],
                "file_name": question_file["file_name"],
                "page_count": question_file.get("page_count"),
                "file_size_bytes": question_file.get("file_size_bytes"),
                "mime_type": question_file.get("mime_type"),
            }
            if question_file
            else None
        ),
        "uploaded_files": uploaded_files,
        "generation_job": generation_job,
        "summary": {
            "total_questions": len(questions),
            "completed_answers": completed_count,
            "missing_answers": missing_count,
            "maximum_marks": float(exam.get("maximum_marks") or 0),
            "counted_marks": round(counted_marks, 2),
        },
    }


@router.post("/{exam_id}/generate-from-paper")
async def generate_answer_bank_from_question_paper(
    exam_id: str,
    background_tasks: BackgroundTasks,
    only_missing: bool = True,
    teacher: AuthenticatedUser = Depends(require_teacher),
    settings: Settings = Depends(get_settings),
):
    """Start or resume resilient background Answer Bank generation from the uploaded question paper."""
    sb = get_supabase_admin()
    exam = first_or_none(
        sb.table("examinations").select("id").eq("id", exam_id).eq("teacher_id", teacher.id)
    )
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found.")

    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    _ensure_not_locked(bank)

    qf = first_or_none(sb.table("question_files").select("id").eq("examination_id", exam_id))
    if not qf:
        raise HTTPException(status_code=400, detail="Upload a question paper before generating an answer bank.")

    try:
        get_ai_service(settings)
    except AIUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if is_generation_running(exam_id):
        return {"status": "PROCESSING", "already_running": True, "message": "Generation is already in progress."}

    background_tasks.add_task(
        run_answer_bank_generation_job,
        exam_id=exam_id,
        teacher_id=teacher.id,
        settings=settings,
        only_missing=only_missing,
    )
    return {
        "status": "PROCESSING",
        "already_running": False,
        "message": "Background answer bank generation started.",
    }


@router.post("/{exam_id}/upload")
async def upload_answer_bank_file(
    exam_id: str,
    file: UploadFile = File(...),
    teacher: AuthenticatedUser = Depends(require_teacher),
    settings: Settings = Depends(get_settings),
):
    """Upload a printed or handwritten answer key PDF/image, extract answers via OCR, and populate the workspace."""
    sb = get_supabase_admin()
    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    _ensure_not_locked(bank)

    file_bytes = await file.read()
    mime = file.content_type or "application/pdf"
    fname = file.filename or "answer_bank.pdf"
    if fname.lower().endswith(".pdf"):
        mime = "application/pdf"

    try:
        result = await process_uploaded_answer_bank_file(
            exam_id=exam_id,
            teacher_id=teacher.id,
            file_bytes=file_bytes,
            mime_type=mime,
            file_name=fname,
            settings=settings,
        )
        return result
    except AIUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to extract answers from uploaded file: {exc}") from exc


@router.post("/{exam_id}/generate")
async def generate_answer_bank_with_ai(
    exam_id: str,
    question_ids: Optional[List[str]] = None,
    teacher: AuthenticatedUser = Depends(require_teacher),
    settings: Settings = Depends(get_settings),
):
    """Regenerate specific question(s) or missing solutions using AI."""
    sb = get_supabase_admin()
    exam = first_or_none(
        sb.table("examinations").select("*, subjects(name)").eq("id", exam_id).eq("teacher_id", teacher.id)
    )
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found.")

    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    _ensure_not_locked(bank)
    if not bank:
        bank = (
            sb.table("answer_banks")
            .insert({"examination_id": exam_id, "title": f"{exam['title']} Answer Bank", "created_by": teacher.id})
            .execute()
            .data[0]
        )

    try:
        ai = get_ai_service(settings)
    except AIUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    q_query = sb.table("questions").select("*").eq("examination_id", exam_id).order("display_order")
    if question_ids:
        q_query = q_query.in_("id", question_ids)
    questions = q_query.execute().data or []
    if not questions:
        raise HTTPException(status_code=400, detail="No questions found to generate answers for.")

    batch_payload = [
        {
            "question_id": q["id"],
            "question_number": q["question_number"],
            "question_text": q["question_text"],
            "maximum_marks": float(q["maximum_marks"]),
            "question_type": q.get("question_type", "subjective"),
        }
        for q in questions
    ]
    res, _ = await ai.generate_answer_solutions_batch(
        questions_batch=batch_payload,
        subject_name=(exam.get("subjects") or {}).get("name", "Physics"),
        class_level=exam.get("class_level", "Class 12"),
        instructions=exam.get("instructions") or "",
    )
    sols_by_qid = {str(s.get("question_id")): s for s in (res.get("solutions") or [])}
    sols_by_qnum = {str(s.get("question_number")): s for s in (res.get("solutions") or [])}

    generated = 0
    for q in questions:
        sol_item = sols_by_qid.get(q["id"]) or sols_by_qnum.get(str(q["question_number"]))
        if sol_item:
            _save_solution_and_rubric(sb, bank["id"], q, sol_item, teacher.id, "ai_generated")
            generated += 1

    return {"answer_bank_id": bank["id"], "generated_count": generated, "status": "DRAFT"}


@router.put("/{exam_id}/questions/{question_id}")
async def update_solution_and_rubric(
    exam_id: str,
    question_id: str,
    payload: SolutionUpdateRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    sb = get_supabase_admin()
    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    _ensure_not_locked(bank)
    if not bank:
        exam = first_or_none(sb.table("examinations").select("id, title").eq("id", exam_id).eq("teacher_id", teacher.id))
        if not exam:
            raise HTTPException(status_code=404, detail="Examination not found.")
        bank = (
            sb.table("answer_banks")
            .insert({"examination_id": exam_id, "title": f"{exam['title']} Answer Bank", "created_by": teacher.id})
            .execute()
            .data[0]
        )

    q = first_or_none(sb.table("questions").select("*").eq("id", question_id).eq("examination_id", exam_id))
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")

    if payload.rubric_steps:
        step_sum = round(sum(float(s.get("maximum_marks") or 0) for s in payload.rubric_steps), 2)
        q_max = round(float(q["maximum_marks"]), 2)
        if abs(step_sum - q_max) > 0.01:
            raise HTTPException(
                status_code=400,
                detail=f"Step marks ({step_sum}) must sum to question maximum ({q_max}).",
            )

    existing_sol = first_or_none(sb.table("answer_solutions").select("*").eq("question_id", question_id))
    next_ver = (existing_sol["version_number"] + 1) if existing_sol else 1

    sol = (
        sb.table("answer_solutions")
        .upsert(
            {
                "answer_bank_id": bank["id"],
                "question_id": question_id,
                "expected_answer": payload.expected_answer,
                "detailed_solution": payload.detailed_solution,
                "mathematical_expressions": payload.mathematical_expressions,
                "important_concepts": payload.important_concepts,
                "required_formulas": payload.required_formulas,
                "alternative_methods": payload.alternative_methods,
                "diagram_requirements": payload.diagram_requirements,
                "common_mistakes": payload.common_mistakes,
                "unit_requirements": payload.unit_requirements,
                "teacher_instructions": payload.teacher_instructions,
                "answer_source": "manual" if not existing_sol else existing_sol["answer_source"],
                "verification_status": "DRAFT",
                "version_number": next_ver,
                "updated_by": teacher.id,
            },
            on_conflict="question_id",
        )
        .execute()
        .data[0]
    )

    rubric = (
        sb.table("marking_rubrics")
        .upsert(
            {
                "question_id": question_id,
                "answer_solution_id": sol["id"],
                "total_marks": q["maximum_marks"],
                "allow_error_carry_forward": payload.allow_error_carry_forward,
                "allow_inferred_steps": payload.allow_inferred_steps,
                "verification_status": "DRAFT",
                "version_number": next_ver,
            },
            on_conflict="question_id",
        )
        .execute()
        .data[0]
    )

    sb.table("rubric_steps").delete().eq("rubric_id", rubric["id"]).execute()
    for idx, step in enumerate(payload.rubric_steps, start=1):
        sb.table("rubric_steps").insert(
            {
                "rubric_id": rubric["id"],
                "step_key": step.get("step_key") or step.get("rubric_step_id") or f"step_{idx}",
                "step_order": idx,
                "description": step.get("description", ""),
                "expected_expression": step.get("expected_expression"),
                "maximum_marks": float(step.get("maximum_marks", 0)),
                "is_mandatory": bool(step.get("is_mandatory", True)),
                "keywords": step.get("keywords", []),
            }
        ).execute()

    return {"solution": sol, "rubric": rubric}


@router.post("/{exam_id}/approve")
async def approve_answer_bank(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    """Validate completeness, lock the answer bank, snapshot a version, and queue awaiting submissions."""
    sb = get_supabase_admin()
    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    if not bank:
        raise HTTPException(status_code=400, detail="Generate or upload an answer bank before approving.")
    if bank.get("status") == "APPROVED":
        return {"answer_bank": bank, "already_approved": True}

    questions = sb.table("questions").select("*").eq("examination_id", exam_id).execute().data or []
    solutions = (
        sb.table("answer_solutions")
        .select("*, marking_rubrics(*, rubric_steps(*))")
        .eq("answer_bank_id", bank["id"])
        .execute()
        .data
        or []
    )
    sol_by_qid = {s["question_id"]: s for s in solutions}
    if questions:
        missing = [q["question_number"] for q in questions if q["id"] not in sol_by_qid]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot approve: missing answers for question(s): {', '.join(missing[:10])}.",
            )

    next_version = bank["current_version"] + 1 if bank.get("approved_at") else bank["current_version"]

    sb.table("answer_solutions").update({"verification_status": "APPROVED"}).eq("answer_bank_id", bank["id"]).execute()
    for sol in solutions:
        sb.table("marking_rubrics").update(
            {"verification_status": "APPROVED", "approved_by": teacher.id, "approved_at": "now()"}
        ).eq("answer_solution_id", sol["id"]).execute()

    sb.table("answer_bank_versions").upsert(
        {
            "answer_bank_id": bank["id"],
            "version_number": next_version,
            "change_summary": f"Teacher approved and locked Answer Bank v{next_version}",
            "snapshot_json": {"solutions": solutions},
            "created_by": teacher.id,
        },
        on_conflict="answer_bank_id,version_number",
    ).execute()

    updated = (
        sb.table("answer_banks")
        .update({"status": "APPROVED", "current_version": next_version, "approved_by": teacher.id, "approved_at": "now()"})
        .eq("id", bank["id"])
        .execute()
        .data[0]
    )

    # Auto-queue any OCR_COMPLETED submissions awaiting an approved answer bank
    queued_count = 0
    awaiting_subs = (
        sb.table("submissions")
        .select("id")
        .eq("examination_id", exam_id)
        .in_("status", ["OCR_COMPLETED", "SUBMITTED"])
        .execute()
        .data
        or []
    )
    for sub in awaiting_subs:
        try:
            job = (
                sb.table("evaluation_jobs")
                .insert({"submission_id": sub["id"], "status": "QUEUED", "current_stage": "Queued after answer bank approval"})
                .execute()
                .data[0]
            )
            evaluate_submission_task.delay(sub["id"], job["id"])
            queued_count += 1
        except Exception:
            pass

    return {"answer_bank": updated, "queued_submissions": queued_count}


@router.post("/{exam_id}/unlock")
async def unlock_answer_bank(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    """Unlock an approved answer bank to create a new editable draft revision while preserving history."""
    sb = get_supabase_admin()
    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    if not bank:
        raise HTTPException(status_code=404, detail="Answer bank not found.")
    if bank.get("status") != "APPROVED":
        return {"answer_bank": bank, "status": "DRAFT"}

    updated = (
        sb.table("answer_banks")
        .update({"status": "DRAFT"})
        .eq("id", bank["id"])
        .execute()
        .data[0]
    )
    sb.table("answer_solutions").update({"verification_status": "DRAFT"}).eq("answer_bank_id", bank["id"]).execute()
    return {"answer_bank": updated, "message": "Answer bank unlocked as a new editable draft."}


@router.get("/{exam_id}/versions")
async def list_answer_bank_versions(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    if not bank:
        return {"versions": []}
    versions = (
        sb.table("answer_bank_versions")
        .select("id, version_number, change_summary, created_at, created_by")
        .eq("answer_bank_id", bank["id"])
        .order("version_number", desc=True)
        .execute()
        .data
        or []
    )
    return {"versions": versions}
