from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, require_teacher
from app.core.supabase_client import create_signed_storage_url, first_or_none, get_supabase_admin
from app.workers.tasks import evaluate_submission_task

router = APIRouter(prefix="/submissions", tags=["submissions"])


class FinalizeSubmissionRequest(BaseModel):
    typed_answers_json: dict = {}


@router.post("/start/{exam_id}")
async def start_or_resume_submission(exam_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    sb = get_supabase_admin()
    existing = first_or_none(
        sb.table("submissions")
        .select("*")
        .eq("examination_id", exam_id)
        .eq("student_id", user.id)
    )
    if existing:
        pages = sb.table("submission_pages").select("*").eq("submission_id", existing["id"]).order("page_number").execute().data or []
        return {"submission": existing, "pages": pages}

    ins = (
        sb.table("submissions")
        .insert({"examination_id": exam_id, "student_id": user.id, "status": "DRAFT"})
        .execute()
    )
    return {"submission": ins.data[0], "pages": []}


@router.post("/{submission_id}/pages")
async def upload_submission_page(
    submission_id: str,
    page_number: int = Form(...),
    rotation_degrees: int = Form(0),
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
):
    sb = get_supabase_admin()
    sub = sb.table("submissions").select("*").eq("id", submission_id).single().execute().data
    if sub["student_id"] != user.id and user.role not in ("teacher", "admin"):
        raise HTTPException(status_code=403, detail="Not authorized for this submission.")
    if sub["is_locked"] and user.role == "student":
        raise HTTPException(status_code=400, detail="Submission is locked after final submit.")

    file_bytes = await file.read()
    mime = (file.content_type or "").lower()
    fname = file.filename or "answer_booklet.pdf"
    if mime != "application/pdf" and not fname.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted for answer booklet submission.")
    mime = "application/pdf"
    storage_path = f"{sub['student_id']}/{submission_id}/orig_{page_number}_{fname}"

    sb.storage.from_("student-submissions").upload(storage_path, file_bytes, {"content-type": mime, "upsert": "true"})

    page_row = (
        sb.table("submission_pages")
        .upsert(
            {
                "submission_id": submission_id,
                "page_number": page_number,
                "original_path": storage_path,
                "rotation_degrees": rotation_degrees,
            },
            on_conflict="submission_id,page_number",
        )
        .execute()
        .data[0]
    )
    count = len(sb.table("submission_pages").select("id").eq("submission_id", submission_id).execute().data or [])
    sb.table("submissions").update({"page_count": count}).eq("id", submission_id).execute()

    return {"page": page_row, "signed_url": create_signed_storage_url("student-submissions", storage_path)}


@router.post("/{submission_id}/submit")
async def finalize_and_queue_evaluation(
    submission_id: str,
    payload: Optional[FinalizeSubmissionRequest] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = get_supabase_admin()
    sub = sb.table("submissions").select("*").eq("id", submission_id).single().execute().data
    if sub["student_id"] != user.id and user.role not in ("teacher", "admin"):
        raise HTTPException(status_code=403, detail="Forbidden.")

    # Duplicate job prevention
    active_job = first_or_none(
        sb.table("evaluation_jobs")
        .select("*")
        .eq("submission_id", submission_id)
        .in_("status", ["QUEUED", "PREPROCESSING", "OCR", "MAPPING", "EVALUATING"])
    )
    if active_job:
        return {"submission": sub, "job": active_job, "message": "Evaluation job already in progress."}

    sb.table("submissions").update(
        {
            "status": "SUBMITTED",
            "submitted_at": "now()",
            "is_locked": True,
            "typed_answers_json": (payload.typed_answers_json if payload else {}),
        }
    ).eq("id", submission_id).execute()

    # Check if an approved answer bank is available before queuing AI evaluation
    bank = first_or_none(sb.table("answer_banks").select("id, status").eq("examination_id", sub["examination_id"]))
    if not bank or bank.get("status") != "APPROVED":
        job = (
            sb.table("evaluation_jobs")
            .insert({"submission_id": submission_id, "status": "QUEUED", "current_stage": "Awaiting approved answer bank"})
            .execute()
            .data[0]
        )
        return {
            "status": "SUBMITTED",
            "job": job,
            "worker_queued": False,
            "note": "Submission saved. Automatic evaluation will run once the teacher approves the answer bank.",
        }

    job = (
        sb.table("evaluation_jobs")
        .insert({"submission_id": submission_id, "status": "QUEUED", "current_stage": "Queued for worker"})
        .execute()
        .data[0]
    )

    try:
        evaluate_submission_task.delay(submission_id, job["id"])
        return {"status": "SUBMITTED", "job": job, "worker_queued": True}
    except Exception as exc:
        sb.table("evaluation_jobs").update(
            {"status": "QUEUED", "current_stage": "Saved in DB; waiting for Celery/Redis worker"}
        ).eq("id", job["id"]).execute()
        return {"status": "SUBMITTED", "job": job, "worker_queued": False, "note": f"Submission saved for teacher review (worker offline: {exc})"}


@router.post("/{submission_id}/reopen")
async def reopen_submission(submission_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    updated = (
        sb.table("submissions")
        .update({"is_locked": False, "status": "DRAFT", "reopened_by": teacher.id, "reopened_at": "now()"})
        .eq("id", submission_id)
        .execute()
        .data[0]
    )
    return {"submission": updated}
