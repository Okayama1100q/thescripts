from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.security import AuthenticatedUser, require_student
from app.core.supabase_client import create_signed_storage_url, first_or_none, get_supabase_admin

router = APIRouter(prefix="/student", tags=["student"])


class UpdateStudentProfileRequest(BaseModel):
    full_name: Optional[str] = None
    subjects_enrolled: Optional[List[str]] = None
    batch_timing: Optional[str] = None


@router.put("/profile")
async def update_own_student_profile(
    payload: UpdateStudentProfileRequest,
    student: AuthenticatedUser = Depends(require_student),
):
    """Allow student to update permitted profile fields (syncs to teacher dashboard)."""
    sb = get_supabase_admin()
    if payload.full_name is not None and payload.full_name.strip():
        sb.table("profiles").update({"full_name": payload.full_name.strip()}).eq("id", student.id).execute()

    sp_updates = {}
    if payload.subjects_enrolled is not None:
        invalid = [s for s in payload.subjects_enrolled if s not in ("Physics", "Mathematics")]
        if invalid:
            raise HTTPException(status_code=400, detail="Only Physics and Mathematics are supported.")
        sp_updates["subjects_enrolled"] = payload.subjects_enrolled
    if payload.batch_timing is not None:
        sp_updates["batch_timing"] = payload.batch_timing

    if sp_updates:
        sb.table("student_profiles").upsert({"profile_id": student.id, **sp_updates}, on_conflict="profile_id").execute()

    return {"status": "updated"}


@router.get("/dashboard")
async def get_student_dashboard(student: AuthenticatedUser = Depends(require_student)):
    sb = get_supabase_admin()
    memberships = sb.table("batch_members").select("batch_id").eq("student_id", student.id).execute().data or []
    batch_ids = {m["batch_id"] for m in memberships}

    assignments = sb.table("exam_assignments").select("examination_id").eq("student_id", student.id).execute().data or []
    assigned_exam_ids = {a["examination_id"] for a in assignments}

    sp = first_or_none(sb.table("student_profiles").select("subjects_enrolled").eq("profile_id", student.id)) or {}
    enrolled_subjects = set(sp.get("subjects_enrolled") or [])

    all_published = (
        sb.table("examinations")
        .select("*, subjects(id, name, code)")
        .in_("status", ["SCHEDULED", "ACTIVE", "COMPLETED"])
        .order("exam_date")
        .execute()
        .data
        or []
    )

    exams = []
    for ex in all_published:
        subj = ex.get("subjects") or {}
        if (
            ex["id"] in assigned_exam_ids
            or ex["batch_id"] in batch_ids
            or subj.get("name") in enrolled_subjects
            or subj.get("id") in enrolled_subjects
            or subj.get("code") in enrolled_subjects
            or not enrolled_subjects
        ):
            exams.append(ex)

    subs = sb.table("submissions").select("*").eq("student_id", student.id).order("created_at", desc=True).execute().data or []
    pubs = sb.table("result_publications").select("submission_id, published_at").eq("student_id", student.id).eq("is_published", True).execute().data or []
    pub_sub_ids = [p["submission_id"] for p in pubs]
    released_evals = (
        sb.table("evaluations")
        .select("*, examinations(title, exam_date, subjects(name))")
        .in_("submission_id", pub_sub_ids or ["00000000-0000-0000-0000-000000000000"])
        .execute()
        .data
        or []
    )
    announcements = sb.table("announcements").select("*").order("created_at", desc=True).limit(10).execute().data or []

    return {
        "upcoming_examinations": [e for e in exams if e["status"] == "SCHEDULED"],
        "active_examinations": [e for e in exams if e["status"] == "ACTIVE"],
        "submissions": subs,
        "released_results": released_evals,
        "announcements": announcements,
    }


@router.get("/examinations/{exam_id}/viewer")
async def get_student_exam_viewer(exam_id: str, student: AuthenticatedUser = Depends(require_student)):
    """Return active exam details, server timestamp, and signed URL for the question paper."""
    sb = get_supabase_admin()
    exam = sb.table("examinations").select("*, subjects(name)").eq("id", exam_id).single().execute().data
    if exam["status"] not in ("ACTIVE", "COMPLETED"):
        raise HTTPException(status_code=403, detail="Examination is not currently active.")

    files = sb.table("question_files").select("*").eq("examination_id", exam_id).execute().data or []
    paper_url = create_signed_storage_url(files[0]["storage_bucket"], files[0]["storage_path"]) if files else None
    questions = sb.table("questions").select("id, question_number, question_text, maximum_marks").eq("examination_id", exam_id).order("display_order").execute().data or []

    return {
        "examination": exam,
        "question_paper_url": paper_url,
        "questions": questions,
    }
