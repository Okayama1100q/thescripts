from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.security import AuthenticatedUser, require_teacher
from app.core.supabase_client import create_signed_storage_url, first_or_none, get_supabase_admin
from app.services.pdf_generator import generate_evaluated_pdf
from app.workers.tasks import evaluate_submission_task

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


class OverrideQuestionMarksRequest(BaseModel):
    step_awards: Dict[str, float]
    teacher_comments: Optional[str] = None
    reason: Optional[str] = "Manual teacher review"


class AddAnnotationRequest(BaseModel):
    page_number: int
    question_id: Optional[str] = None
    annotation_type: str
    coordinates: Dict[str, Any]
    color: str = "#16865D"
    text_content: Optional[str] = None


class RemapAnswerRequest(BaseModel):
    extracted_answer_text: str
    page_numbers: List[int]


@router.get("/studio/{submission_id}")
async def get_studio_workspace(submission_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    sub = sb.table("submissions").select("*, profiles!submissions_student_id_fkey(full_name, email)").eq("id", submission_id).single().execute().data
    exam = sb.table("examinations").select("*, subjects(name, evaluation_module)").eq("id", sub["examination_id"]).single().execute().data
    q_files = sb.table("question_files").select("*").eq("examination_id", exam["id"]).execute().data or []
    question_paper_url = create_signed_storage_url(q_files[0]["storage_bucket"], q_files[0]["storage_path"]) if q_files else None
    pages = sb.table("submission_pages").select("*").eq("submission_id", submission_id).order("page_number").execute().data or []
    for p in pages:
        bucket = p.get("processed_bucket") if p.get("processed_path") else p["original_bucket"]
        path = p.get("processed_path") or p["original_path"]
        p["signed_url"] = create_signed_storage_url(bucket, path)
        p["original_signed_url"] = create_signed_storage_url(p["original_bucket"], p["original_path"])
        p["is_pdf"] = path.lower().endswith(".pdf")
        p["original_is_pdf"] = (p.get("original_path") or "").lower().endswith(".pdf")

    questions = sb.table("questions").select("*").eq("examination_id", exam["id"]).order("display_order").execute().data or []
    solutions = sb.table("answer_solutions").select("*").in_("question_id", [q["id"] for q in questions] or ["00000000-0000-0000-0000-000000000000"]).execute().data or []
    student_answers = sb.table("student_answers").select("*").eq("submission_id", submission_id).execute().data or []
    evaluation = first_or_none(sb.table("evaluations").select("*").eq("submission_id", submission_id))
    q_evals = []
    if evaluation:
        q_evals = sb.table("question_evaluations").select("*, step_evaluations(*)").eq("evaluation_id", evaluation["id"]).execute().data or []

    annotations = sb.table("annotations").select("*").eq("submission_id", submission_id).execute().data or []
    flags = sb.table("review_flags").select("*").eq("submission_id", submission_id).execute().data or []

    return {
        "submission": sub,
        "examination": exam,
        "question_paper_url": question_paper_url,
        "pages": pages,
        "questions": questions,
        "solutions": solutions,
        "student_answers": student_answers,
        "evaluation": evaluation,
        "question_evaluations": q_evals,
        "annotations": annotations,
        "review_flags": flags,
    }


@router.put("/studio/{submission_id}/questions/{question_id}/marks")
async def override_question_marks(
    submission_id: str,
    question_id: str,
    payload: OverrideQuestionMarksRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    """Modify step marks without ever losing original AI marks, and record audit history."""
    sb = get_supabase_admin()
    evaluation = sb.table("evaluations").select("*").eq("submission_id", submission_id).single().execute().data
    qe = (
        sb.table("question_evaluations")
        .select("*")
        .eq("evaluation_id", evaluation["id"])
        .eq("question_id", question_id)
        .single()
        .execute()
        .data
    )

    prev_marks = Decimal(str(qe["final_awarded_marks"]))
    new_total = Decimal("0")

    for step_id, awarded in payload.step_awards.items():
        awarded_dec = Decimal(str(awarded))
        if awarded_dec < Decimal("0"):
            raise HTTPException(status_code=400, detail="Step marks cannot be negative.")
        new_total += awarded_dec
        sb.table("step_evaluations").update(
            {
                "teacher_awarded_marks": float(awarded_dec),
                "final_awarded_marks": float(awarded_dec),
            }
        ).eq("question_evaluation_id", qe["id"]).eq("rubric_step_id", step_id).execute()

    qmax = Decimal(str(qe["maximum_marks"]))
    if new_total > qmax:
        raise HTTPException(status_code=400, detail=f"Total ({new_total}) exceeds question maximum ({qmax}).")

    sb.table("question_evaluations").update(
        {
            "teacher_awarded_marks": float(new_total),
            "final_awarded_marks": float(new_total),
            "has_teacher_override": True,
            "teacher_comments": payload.teacher_comments,
            "status": "correct" if new_total == qmax else ("incorrect" if new_total == 0 else "partially_correct"),
        }
    ).eq("id", qe["id"]).execute()

    sb.table("teacher_overrides").insert(
        {
            "question_evaluation_id": qe["id"],
            "teacher_id": teacher.id,
            "previous_marks": float(prev_marks),
            "new_marks": float(new_total),
            "reason": payload.reason,
            "step_changes": payload.step_awards,
        }
    ).execute()

    # Recompute overall evaluation total using exact Decimal arithmetic
    all_qes = sb.table("question_evaluations").select("final_awarded_marks").eq("evaluation_id", evaluation["id"]).execute().data or []
    overall_total = sum((Decimal(str(item["final_awarded_marks"])) for item in all_qes), Decimal("0"))
    exam_max = Decimal(str(evaluation["maximum_marks"]))
    pct = ((overall_total / exam_max) * Decimal("100")).quantize(Decimal("0.01")) if exam_max > 0 else Decimal("0")

    sb.table("evaluations").update(
        {"final_total_marks": float(overall_total), "percentage": float(pct)}
    ).eq("id", evaluation["id"]).execute()

    return {"question_total": float(new_total), "evaluation_total": float(overall_total), "percentage": float(pct)}


@router.post("/studio/{submission_id}/questions/{question_id}/approve")
async def approve_question_evaluation(
    submission_id: str,
    question_id: str,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    sb = get_supabase_admin()
    evaluation = sb.table("evaluations").select("id").eq("submission_id", submission_id).single().execute().data
    sb.table("question_evaluations").update({"is_approved": True, "review_required": False}).eq("evaluation_id", evaluation["id"]).eq("question_id", question_id).execute()
    return {"status": "approved"}


@router.post("/studio/{submission_id}/approve-paper")
async def approve_entire_paper(submission_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    """Approve paper and generate downloadable evaluated PDF with annotations."""
    sb = get_supabase_admin()
    sub = sb.table("submissions").select("*, profiles!submissions_student_id_fkey(full_name)").eq("id", submission_id).single().execute().data
    exam = sb.table("examinations").select("*").eq("id", sub["examination_id"]).single().execute().data
    ev = sb.table("evaluations").select("*").eq("submission_id", submission_id).single().execute().data
    q_evals = sb.table("question_evaluations").select("*").eq("evaluation_id", ev["id"]).execute().data or []
    anns = sb.table("annotations").select("*").eq("submission_id", submission_id).execute().data or []
    pages = sb.table("submission_pages").select("*").eq("submission_id", submission_id).order("page_number").execute().data or []

    page_bytes_list: List[bytes] = []
    for p in pages:
        bucket = p.get("processed_bucket") if p.get("processed_path") else p["original_bucket"]
        path = p.get("processed_path") or p["original_path"]
        page_bytes_list.append(sb.storage.from_(bucket).download(path))

    pdf_bytes = generate_evaluated_pdf(
        page_images=page_bytes_list,
        annotations=anns,
        question_evaluations=q_evals,
        exam_title=exam["title"],
        student_name=(sub.get("profiles") or {}).get("full_name", "Student"),
        total_marks=float(ev["final_total_marks"]),
        maximum_marks=float(ev["maximum_marks"]),
    )

    pdf_path = f"{sub['student_id']}/{submission_id}/evaluated_booklet.pdf"
    sb.storage.from_("evaluated-papers").upload(pdf_path, pdf_bytes, {"content-type": "application/pdf", "upsert": "true"})

    sb.table("question_evaluations").update({"is_approved": True, "review_required": False}).eq("evaluation_id", ev["id"]).execute()
    sb.table("evaluations").update(
        {"approved_by": teacher.id, "approved_at": "now()", "evaluated_pdf_path": pdf_path}
    ).eq("id", ev["id"]).execute()
    sb.table("submissions").update({"status": "APPROVED"}).eq("id", submission_id).execute()

    return {"status": "APPROVED", "evaluated_pdf_path": pdf_path}


@router.post("/studio/{submission_id}/annotations")
async def add_annotation(
    submission_id: str,
    payload: AddAnnotationRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    sb = get_supabase_admin()
    ins = (
        sb.table("annotations")
        .insert({**payload.model_dump(), "submission_id": submission_id, "created_by": teacher.id})
        .execute()
    )
    return {"annotation": ins.data[0]}


@router.put("/studio/{submission_id}/questions/{question_id}/remap")
async def remap_student_answer(
    submission_id: str,
    question_id: str,
    payload: RemapAnswerRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    sb = get_supabase_admin()
    updated = (
        sb.table("student_answers")
        .update(
            {
                "extracted_answer_text": payload.extracted_answer_text,
                "page_numbers": payload.page_numbers,
                "manually_remapped": True,
                "remapped_by": teacher.id,
            }
        )
        .eq("submission_id", submission_id)
        .eq("question_id", question_id)
        .execute()
        .data
    )
    return {"student_answer": updated}


@router.post("/studio/{submission_id}/re-evaluate")
async def trigger_re_evaluation(submission_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    job = (
        sb.table("evaluation_jobs")
        .insert({"submission_id": submission_id, "status": "QUEUED", "current_stage": "Teacher-triggered re-evaluation"})
        .execute()
        .data[0]
    )
    evaluate_submission_task.delay(submission_id, job["id"])
    return {"job": job}
