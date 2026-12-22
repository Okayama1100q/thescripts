from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, require_teacher
from app.core.supabase_client import get_supabase_admin
from app.services.reconciliation import inspect_user_consistency, reconcile_incomplete_users
from app.workers.tasks import evaluate_submission_task

router = APIRouter(prefix="/teacher", tags=["teacher"])


class CreateBatchRequest(BaseModel):
    name: str
    academic_year: str = "2026-2027"
    class_level: str = "Class 12"
    description: Optional[str] = ""


class CreateAnnouncementRequest(BaseModel):
    title: str
    body: str
    batch_id: Optional[str] = None
    is_pinned: bool = False


class ResolveFlagRequest(BaseModel):
    resolution_notes: str = "Resolved by teacher"


@router.get("/dashboard")
async def get_teacher_dashboard(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    batches = sb.table("batches").select("id, name, academic_year").eq("teacher_id", teacher.id).execute().data or []
    students_all = sb.table("profiles").select("id").eq("role", "student").execute().data or []
    exams = sb.table("examinations").select("id, title, status, exam_date, maximum_marks").eq("teacher_id", teacher.id).execute().data or []
    exam_ids = [e["id"] for e in exams]
    subs = (
        sb.table("submissions")
        .select("id, status, examination_id, student_id, submitted_at, page_count, profiles!submissions_student_id_fkey(full_name, email), examinations(title)")
        .in_("examination_id", exam_ids or ["00000000-0000-0000-0000-000000000000"])
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    evals = sb.table("evaluations").select("percentage, final_total_marks, maximum_marks").in_("examination_id", exam_ids or ["00000000-0000-0000-0000-000000000000"]).execute().data or []
    flags = sb.table("review_flags").select("id").eq("is_resolved", False).execute().data or []

    avg_pct = round(sum(float(e["percentage"]) for e in evals) / len(evals), 2) if evals else 0.0

    return {
        "stats": {
            "registered_students": len(students_all),
            "active_examinations": sum(1 for e in exams if e["status"] == "ACTIVE"),
            "upcoming_examinations": sum(1 for e in exams if e["status"] == "SCHEDULED"),
            "total_submissions": len(subs),
            "pending_evaluations": sum(1 for s in subs if s["status"] in ("SUBMITTED", "PROCESSING", "OCR_COMPLETED", "EVALUATING")),
            "completed_evaluations": sum(1 for s in subs if s["status"] in ("EVALUATED", "APPROVED", "RELEASED")),
            "manual_reviews": len(flags),
            "unreleased_results": sum(1 for s in subs if s["status"] in ("EVALUATED", "APPROVED")),
            "class_average_percentage": avg_pct,
        },
        "recent_submissions": subs[:15],
        "upcoming_examinations": [e for e in exams if e["status"] in ("ACTIVE", "SCHEDULED")][:5],
    }


@router.get("/batches")
async def list_batches(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    batches = sb.table("batches").select("*, batch_members(student_id)").eq("teacher_id", teacher.id).order("created_at", desc=True).execute().data or []
    return {"batches": batches}


@router.post("/batches")
async def create_batch(payload: CreateBatchRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    ins = sb.table("batches").insert({**payload.model_dump(), "teacher_id": teacher.id}).execute()
    return {"batch": ins.data[0]}


@router.get("/students")
async def list_students(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    profiles = (
        sb.table("profiles")
        .select("id, full_name, email, created_at")
        .eq("role", "student")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    sp_rows = sb.table("student_profiles").select("*").execute().data or []
    sp_by_id = {r["profile_id"]: r for r in sp_rows}

    students = []
    for p in profiles:
        sp = sp_by_id.get(p["id"], {})
        students.append(
            {
                "student_id": p["id"],
                "profiles": {"id": p["id"], "full_name": p["full_name"], "email": p["email"]},
                "roll_number": sp.get("roll_number"),
                "subjects_enrolled": sp.get("subjects_enrolled") or [],
                "batch_timing": sp.get("batch_timing") or "",
                "created_at": p.get("created_at"),
            }
        )
    return {"students": students, "invitations": []}


@router.get("/review-queue")
async def list_review_queue(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    flags = sb.table("review_flags").select("*, submissions(examination_id, student_id, status)").eq("is_resolved", False).order("created_at", desc=True).execute().data or []
    return {"review_items": flags}


@router.post("/review-queue/{flag_id}/resolve")
async def resolve_review_flag(flag_id: str, payload: ResolveFlagRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    updated = (
        sb.table("review_flags")
        .update({"is_resolved": True, "resolved_by": teacher.id, "resolved_at": "now()", "resolution_notes": payload.resolution_notes})
        .eq("id", flag_id)
        .execute()
        .data[0]
    )
    return {"flag": updated}


@router.get("/analytics")
async def get_teacher_analytics(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    exams = sb.table("examinations").select("id, title, maximum_marks").eq("teacher_id", teacher.id).execute().data or []
    exam_ids = [e["id"] for e in exams]
    evals = sb.table("evaluations").select("ai_total_marks, final_total_marks, maximum_marks, percentage, examination_id").in_("examination_id", exam_ids or ["00000000-0000-0000-0000-000000000000"]).execute().data or []
    pcts = [float(e["percentage"]) for e in evals]
    return {
        "class_average": round(sum(pcts) / len(pcts), 2) if pcts else 0.0,
        "highest_percentage": max(pcts) if pcts else 0.0,
        "lowest_percentage": min(pcts) if pcts else 0.0,
        "evaluations_count": len(evals),
        "ai_vs_teacher": [
            {"ai": float(e["ai_total_marks"]), "teacher": float(e["final_total_marks"])}
            for e in evals[:25]
        ],
    }


@router.get("/announcements")
async def list_teacher_announcements(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    data = sb.table("announcements").select("*").eq("author_id", teacher.id).order("created_at", desc=True).execute().data or []
    return {"announcements": data}


class UpdateStudentByTeacherRequest(BaseModel):
    subjects_enrolled: Optional[List[str]] = None
    batch_timing: Optional[str] = None
    batch_id: Optional[str] = None
    roll_number: Optional[str] = None


@router.put("/students/{student_id}")
async def update_student_details(
    student_id: str,
    payload: UpdateStudentByTeacherRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    """Allow teacher to update student's subjects (Physics/Math only), batch timing, or batch assignment."""
    sb = get_supabase_admin()
    updates = {}
    if payload.subjects_enrolled is not None:
        invalid = [s for s in payload.subjects_enrolled if s not in ("Physics", "Mathematics")]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Only Physics and Mathematics are supported (got {invalid}).")
        updates["subjects_enrolled"] = payload.subjects_enrolled
    if payload.batch_timing is not None:
        updates["batch_timing"] = payload.batch_timing
    if payload.roll_number is not None:
        updates["roll_number"] = payload.roll_number

    if updates:
        sb.table("student_profiles").upsert({"profile_id": student_id, **updates}, on_conflict="profile_id").execute()

    if payload.batch_id:
        sb.table("batch_members").upsert(
            {"batch_id": payload.batch_id, "student_id": student_id},
            on_conflict="batch_id,student_id",
        ).execute()

    return {"status": "updated", "student_id": student_id}


@router.get("/diagnostics")
async def get_system_diagnostics(
    teacher: AuthenticatedUser = Depends(require_teacher),
    settings: Settings = Depends(get_settings),
):
    """Protected teacher-only system diagnostics & profile consistency report (no secrets)."""
    sb = get_supabase_admin()
    consistency = inspect_user_consistency()
    failed_jobs = sb.table("evaluation_jobs").select("id, submission_id, error_message, created_at").eq("status", "FAILED").execute().data or []
    pending_subs = sb.table("submissions").select("id").in_("status", ["SUBMITTED", "PROCESSING", "OCR_COMPLETED", "EVALUATING"]).execute().data or []

    return {
        "consistency": consistency,
        "failed_evaluation_jobs": len(failed_jobs),
        "failed_jobs_list": failed_jobs[:20],
        "pending_submissions": len(pending_subs),
        "ai_provider": settings.AI_PROVIDER,
        "ai_configured": settings.is_ai_configured,
    }


@router.post("/diagnostics/reconcile")
async def run_profile_reconciliation(teacher: AuthenticatedUser = Depends(require_teacher)):
    """Recover missing profiles/student_profiles for existing auth.users without altering passwords."""
    return reconcile_incomplete_users()


@router.post("/diagnostics/retry-failed-jobs")
async def retry_failed_evaluation_jobs(teacher: AuthenticatedUser = Depends(require_teacher)):
    """Re-queue all FAILED evaluation jobs."""
    sb = get_supabase_admin()
    failed = sb.table("evaluation_jobs").select("id, submission_id").eq("status", "FAILED").execute().data or []
    retried = 0
    for job in failed:
        try:
            sb.table("evaluation_jobs").update({"status": "QUEUED", "current_stage": "Manual retry"}).eq("id", job["id"]).execute()
            evaluate_submission_task.delay(job["submission_id"], job["id"])
            retried += 1
        except Exception:
            pass
    return {"found_failed": len(failed), "retried": retried}


@router.post("/announcements")
async def create_announcement(payload: CreateAnnouncementRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    ins = sb.table("announcements").insert({**payload.model_dump(), "author_id": teacher.id}).execute()
    return {"announcement": ins.data[0]}
