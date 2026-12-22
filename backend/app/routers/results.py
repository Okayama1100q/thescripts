from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.security import AuthenticatedUser, require_student, require_teacher
from app.core.supabase_client import create_signed_storage_url, first_or_none, get_supabase_admin

router = APIRouter(prefix="/results", tags=["results"])


class ReleaseResultsRequest(BaseModel):
    examination_id: str
    submission_ids: Optional[List[str]] = None  # None => release all APPROVED for exam


class WithdrawResultRequest(BaseModel):
    submission_id: str
    reason: str = "Teacher withdrew result for re-evaluation"


@router.post("/release")
async def release_results(payload: ReleaseResultsRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    """Only teachers can release results, and only APPROVED submissions can be released."""
    sb = get_supabase_admin()
    query = sb.table("submissions").select("id, student_id, status").eq("examination_id", payload.examination_id).eq("status", "APPROVED")
    if payload.submission_ids:
        query = query.in_("id", payload.submission_ids)
    subs = query.execute().data or []

    if not subs:
        raise HTTPException(status_code=400, detail="No APPROVED submissions found to release.")

    released_count = 0
    for s in subs:
        sb.table("result_publications").upsert(
            {
                "examination_id": payload.examination_id,
                "submission_id": s["id"],
                "student_id": s["student_id"],
                "is_published": True,
                "published_by": teacher.id,
                "published_at": "now()",
                "withdrawn_at": None,
            },
            on_conflict="submission_id",
        ).execute()
        sb.table("submissions").update({"status": "RELEASED"}).eq("id", s["id"]).execute()
        sb.table("notifications").insert(
            {
                "recipient_id": s["student_id"],
                "title": "Examination Result Released",
                "message": "Your evaluated answer sheet and step-wise marks are now available.",
                "link_url": f"/student/results/{s['id']}",
            }
        ).execute()
        released_count += 1

    return {"released_count": released_count}


@router.post("/withdraw")
async def withdraw_result(payload: WithdrawResultRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    sb.table("result_publications").update(
        {"is_published": False, "withdrawn_at": "now()", "withdrawn_reason": payload.reason}
    ).eq("submission_id", payload.submission_id).execute()
    sb.table("submissions").update({"status": "APPROVED"}).eq("id", payload.submission_id).execute()
    return {"status": "withdrawn"}


@router.get("/student/{submission_id}")
async def get_protected_student_result(submission_id: str, student: AuthenticatedUser = Depends(require_student)):
    """
    Protected student result endpoint.
    Strictly verifies result_publications.is_published == True before returning any marks or feedback.
    """
    sb = get_supabase_admin()
    pub = first_or_none(
        sb.table("result_publications")
        .select("*")
        .eq("submission_id", submission_id)
        .eq("student_id", student.id)
        .eq("is_published", True)
    )
    if not pub:
        raise HTTPException(
            status_code=403,
            detail="Results for this submission have not been released by your teacher.",
        )

    ev = sb.table("evaluations").select("*").eq("submission_id", submission_id).single().execute().data
    exam = sb.table("examinations").select("id, title, maximum_marks, pass_marks, exam_date, subjects(name)").eq("id", ev["examination_id"]).single().execute().data
    q_evals = sb.table("question_evaluations").select("*, step_evaluations(*)").eq("evaluation_id", ev["id"]).execute().data or []
    student_answers = sb.table("student_answers").select("question_id, question_number, extracted_answer_text, page_numbers").eq("submission_id", submission_id).execute().data or []
    solutions = sb.table("answer_solutions").select("question_id, expected_answer, detailed_solution").in_("question_id", [q["question_id"] for q in q_evals] or ["00000000-0000-0000-0000-000000000000"]).execute().data or []

    pdf_url = None
    if ev.get("evaluated_pdf_path"):
        pdf_url = create_signed_storage_url(ev.get("evaluated_pdf_bucket", "evaluated-papers"), ev["evaluated_pdf_path"])

    return {
        "examination": exam,
        "evaluation": {
            "final_total_marks": ev["final_total_marks"],
            "maximum_marks": ev["maximum_marks"],
            "percentage": ev["percentage"],
            "evaluated_pdf_url": pdf_url,
        },
        "question_evaluations": q_evals,
        "student_answers": student_answers,
        "solutions": solutions,
    }
