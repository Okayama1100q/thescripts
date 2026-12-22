from __future__ import annotations

from typing import Any, Dict, List
from app.core.supabase_client import get_supabase_admin


def inspect_user_consistency() -> Dict[str, Any]:
    """
    Compare auth.users, profiles, student_profiles, teacher_profiles, and batch_members
    to produce an accurate reconciliation report without modifying or deleting accounts.
    """
    sb = get_supabase_admin()
    auth_users = sb.auth.admin.list_users()
    profiles = sb.table("profiles").select("id, email, full_name, role, is_active").execute().data or []
    student_profiles = sb.table("student_profiles").select("profile_id, subjects_enrolled, batch_timing").execute().data or []
    teacher_profiles = sb.table("teacher_profiles").select("profile_id").execute().data or []
    batch_members = sb.table("batch_members").select("student_id, batch_id").execute().data or []

    auth_by_id = {u.id: u for u in auth_users}
    prof_by_id = {p["id"]: p for p in profiles}
    sp_ids = {sp["profile_id"] for sp in student_profiles}
    tp_ids = {tp["profile_id"] for tp in teacher_profiles}
    bm_student_ids = {bm["student_id"] for bm in batch_members}

    auth_without_profile = [
        {"id": u.id, "email": u.email, "metadata_role": (u.user_metadata or {}).get("role")}
        for u in auth_users
        if u.id not in prof_by_id
    ]
    profiles_without_auth = [
        {"id": p["id"], "email": p["email"], "role": p["role"]}
        for p in profiles
        if p["id"] not in auth_by_id
    ]
    students_without_details = [
        {"id": p["id"], "email": p["email"], "full_name": p["full_name"]}
        for p in profiles
        if p["role"] == "student" and p["id"] not in sp_ids
    ]
    teachers_without_details = [
        {"id": p["id"], "email": p["email"], "full_name": p["full_name"]}
        for p in profiles
        if p["role"] in ("teacher", "admin") and p["id"] not in tp_ids
    ]
    students_without_batch = [
        {"id": p["id"], "email": p["email"], "full_name": p["full_name"]}
        for p in profiles
        if p["role"] == "student" and p["id"] not in bm_student_ids
    ]

    return {
        "counts": {
            "auth_users": len(auth_users),
            "profiles": len(profiles),
            "students": sum(1 for p in profiles if p["role"] == "student"),
            "teachers": sum(1 for p in profiles if p["role"] in ("teacher", "admin")),
            "student_profiles": len(student_profiles),
            "teacher_profiles": len(teacher_profiles),
            "auth_without_profile": len(auth_without_profile),
            "profiles_without_auth": len(profiles_without_auth),
            "students_without_details": len(students_without_details),
            "teachers_without_details": len(teachers_without_details),
            "students_without_batch": len(students_without_batch),
        },
        "auth_without_profile": auth_without_profile,
        "profiles_without_auth": profiles_without_auth,
        "students_without_details": students_without_details,
        "teachers_without_details": teachers_without_details,
        "students_without_batch": students_without_batch,
    }


def reconcile_incomplete_users() -> Dict[str, Any]:
    """
    Safely recover missing profiles/student_profiles using original Supabase Auth UUIDs.
    - Never creates duplicate identities.
    - Never resets passwords.
    - Never infers a teacher/admin role from untrusted user metadata; lists those for manual confirmation.
    """
    sb = get_supabase_admin()
    report = inspect_user_consistency()
    auth_users = {u.id: u for u in sb.auth.admin.list_users()}

    recovered_profiles: List[str] = []
    recovered_student_details: List[str] = []
    manual_confirmation_required: List[Dict[str, Any]] = []

    for item in report["auth_without_profile"]:
        u = auth_users[item["id"]]
        meta = u.user_metadata or {}
        meta_role = meta.get("role")
        if meta_role in ("teacher", "admin"):
            manual_confirmation_required.append(
                {
                    "id": u.id,
                    "email": u.email,
                    "reason": f"Auth metadata claims role='{meta_role}'. Teacher/admin roles require explicit CLI/admin confirmation.",
                }
            )
            continue

        full_name = meta.get("full_name") or (u.email.split("@")[0] if u.email else "Student")
        sb.table("profiles").upsert(
            {
                "id": u.id,
                "email": (u.email or "").lower(),
                "full_name": full_name,
                "role": "student",
                "is_active": True,
            }
        ).execute()
        recovered_profiles.append(u.id)

        sb.table("student_profiles").upsert(
            {
                "profile_id": u.id,
                "subjects_enrolled": meta.get("subjects_enrolled") or [],
                "batch_timing": meta.get("batch_timing") or "",
                "ai_consent_verified": True,
            },
            on_conflict="profile_id",
        ).execute()
        recovered_student_details.append(u.id)

    for s in report["students_without_details"]:
        sb.table("student_profiles").upsert(
            {"profile_id": s["id"], "ai_consent_verified": True},
            on_conflict="profile_id",
        ).execute()
        recovered_student_details.append(s["id"])

    return {
        "recovered_profiles": recovered_profiles,
        "recovered_student_details": recovered_student_details,
        "manual_confirmation_required": manual_confirmation_required,
        "updated_report": inspect_user_consistency(),
    }
