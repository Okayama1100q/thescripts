from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, require_teacher
from app.core.supabase_client import first_or_none, get_supabase_admin, get_supabase_auth_client

router = APIRouter(prefix="/auth", tags=["auth"])


ALLOWED_SUBJECTS = {"Mathematics", "Physics"}


class LoginRequest(BaseModel):
    identifier: str  # User ID (username) or Email
    password: str


class ChangePasswordRequest(BaseModel):
    new_password: str


class RegisterStudentRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    subjects_enrolled: List[str] = []
    batch_timing: str
    batch_id: Optional[str] = None
    roll_number: Optional[str] = None


class AcceptInvitationRequest(BaseModel):
    token: str
    password: str
    full_name: Optional[str] = None
    date_of_birth: Optional[str] = None
    guardian_name: Optional[str] = None
    guardian_phone: Optional[str] = None


class CreateInvitationRequest(BaseModel):
    email: EmailStr
    full_name: str
    roll_number: Optional[str] = None
    batch_id: Optional[str] = None


@router.post("/login")
async def unified_login(payload: LoginRequest, settings: Settings = Depends(get_settings)):
    """
    Common login endpoint for both administrators/teachers and students.
    Accepts User ID (username) or Email, resolves identity server-side,
    authenticates via Supabase Auth, and returns role + redirect path.
    Never reveals whether an admin account exists.
    """
    if not settings.is_supabase_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service unavailable.")

    identifier = payload.identifier.strip()
    if not identifier or not payload.password:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid User ID or password")

    sb = get_supabase_admin()
    email_to_auth: Optional[str] = None

    if "@" in identifier:
        email_to_auth = identifier.lower()
    else:
        # Resolve username securely on the backend (try profiles.username first, fallback to auth user_metadata)
        try:
            prof = first_or_none(sb.table("profiles").select("email").ilike("username", identifier))
            if prof and prof.get("email"):
                email_to_auth = prof["email"]
        except Exception:
            pass

        if not email_to_auth:
            try:
                users = sb.auth.admin.list_users()
                matched = next(
                    (
                        u
                        for u in users
                        if str((u.user_metadata or {}).get("username", "")).lower() == identifier.lower()
                    ),
                    None,
                )
                if matched and matched.email:
                    email_to_auth = matched.email
            except Exception:
                pass

    if not email_to_auth:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid User ID or password")

    try:
        auth_client = get_supabase_auth_client()
        res = auth_client.auth.sign_in_with_password({"email": email_to_auth, "password": payload.password})
        if not res or not res.session or not res.user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid User ID or password")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid User ID or password")

    user_id = res.user.id
    profile = first_or_none(sb.table("profiles").select("id, email, full_name, role, is_active").eq("id", user_id))
    if not profile or not profile.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid User ID or password")

    role = str(profile["role"]).lower()
    redirect_to = "/admin/dashboard" if role in ("teacher", "admin") else "/student/dashboard"

    return {
        "access_token": res.session.access_token,
        "refresh_token": res.session.refresh_token,
        "role": role,
        "full_name": profile.get("full_name") or "",
        "email": profile.get("email") or email_to_auth,
        "redirect_to": redirect_to,
    }


@router.post("/change-password")
async def change_own_password(
    payload: ChangePasswordRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Allow an authenticated user (admin or student) to update their own password in Supabase Auth."""
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")
    sb = get_supabase_admin()
    try:
        sb.auth.admin.update_user_by_id(user.id, {"password": payload.new_password})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not update password: {exc}") from exc
    return {"status": "password_updated"}


@router.get("/subjects")
async def list_public_subjects():
    """Return active CBSE Class 12 subjects (Physics and Mathematics only)."""
    sb = get_supabase_admin()
    res = (
        sb.table("subjects")
        .select("id, code, name, evaluation_module")
        .in_("code", ["MATH-12", "PHYS-12"])
        .eq("is_active", True)
        .order("name")
        .execute()
    )
    return {"subjects": res.data or []}


@router.get("/batches")
async def list_public_batches():
    """Return active batches for student registration selection."""
    sb = get_supabase_admin()
    res = (
        sb.table("batches")
        .select("id, name, academic_year")
        .eq("is_archived", False)
        .order("created_at", desc=True)
        .execute()
    )
    return {"batches": res.data or []}


@router.post("/register-student")
async def register_student(payload: RegisterStudentRequest, settings: Settings = Depends(get_settings)):
    """
    Idempotent student registration:
    1. Validates fields & restricts subjects to Physics and Mathematics.
    2. Creates Supabase Auth user (or recovers existing Auth user without duplicate accounts).
    3. Creates profiles, student_profiles, and optional batch_members.
    4. Verifies all required records exist in DB before returning success.
    """
    if not settings.is_supabase_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase is not configured.")
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if not payload.subjects_enrolled:
        raise HTTPException(status_code=400, detail="Select at least one subject (Physics and/or Mathematics).")
    invalid_subjs = [s for s in payload.subjects_enrolled if s not in ALLOWED_SUBJECTS]
    if invalid_subjs:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported subject(s): {', '.join(invalid_subjs)}. Only Physics and Mathematics are allowed.",
        )

    sb = get_supabase_admin()
    email_lower = payload.email.lower().strip()

    try:
        created = sb.auth.admin.create_user(
            {
                "email": email_lower,
                "password": payload.password,
                "email_confirm": True,
                "user_metadata": {
                    "full_name": payload.full_name.strip(),
                    "role": "student",
                    "subjects_enrolled": payload.subjects_enrolled,
                    "batch_timing": payload.batch_timing,
                },
            }
        )
        user_id = created.user.id
    except Exception as exc:
        if "already been registered" in str(exc).lower() or "already exists" in str(exc).lower():
            sb_users = sb.auth.admin.list_users()
            matched = next((u for u in sb_users if (u.email or "").lower() == email_lower), None)
            if not matched:
                raise HTTPException(status_code=400, detail="An account with this email already exists.") from exc
            existing_prof = first_or_none(sb.table("profiles").select("id, role").eq("id", matched.id))
            if existing_prof:
                raise HTTPException(status_code=409, detail="Account already registered. Please sign in.")
            user_id = matched.id
        else:
            raise HTTPException(status_code=400, detail=f"Could not create student account: {exc}") from exc

    profile_row = {
        "id": user_id,
        "email": email_lower,
        "full_name": payload.full_name.strip(),
        "role": "student",
        "is_active": True,
    }
    try:
        sb.table("profiles").upsert(profile_row).execute()
    except Exception as exc:
        err_str = str(exc)
        if "auth_user_id" in err_str or "phone_number" in err_str or "23502" in err_str:
            try:
                sb.table("profiles").upsert(
                    {**profile_row, "auth_user_id": user_id, "phone_number": "0000000000"}
                ).execute()
            except Exception as exc2:
                raise HTTPException(status_code=400, detail=f"Failed to save student profile: {exc2}") from exc2
        else:
            raise HTTPException(status_code=400, detail=f"Failed to save student profile: {exc}") from exc

    try:
        sb.table("student_profiles").upsert(
            {
                "profile_id": user_id,
                "roll_number": payload.roll_number,
                "subjects_enrolled": payload.subjects_enrolled,
                "batch_timing": payload.batch_timing,
                "ai_consent_verified": True,
            },
            on_conflict="profile_id",
        ).execute()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to save student details: {exc}") from exc

    if payload.batch_id:
        sb.table("batch_members").upsert(
            {"batch_id": payload.batch_id, "student_id": user_id},
            on_conflict="batch_id,student_id",
        ).execute()

    v_prof = first_or_none(sb.table("profiles").select("id, role").eq("id", user_id))
    v_sp = first_or_none(sb.table("student_profiles").select("profile_id, subjects_enrolled").eq("profile_id", user_id))
    if not v_prof or not v_sp:
        raise HTTPException(status_code=500, detail="Registration verification failed: profile records missing after insert.")

    return {
        "status": "registered",
        "id": user_id,
        "email": email_lower,
        "full_name": payload.full_name.strip(),
        "role": "student",
        "subjects_enrolled": payload.subjects_enrolled,
        "batch_timing": payload.batch_timing,
        "batch_id": payload.batch_id,
    }


@router.get("/me")
async def get_me(user: AuthenticatedUser = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "full_name": user.full_name,
        "is_demo": user.is_demo,
    }


@router.post("/invitations")
async def create_student_invitation(
    payload: CreateInvitationRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    """Only teachers/admins can issue student invitations. Public teacher registration is never allowed."""
    sb = get_supabase_admin()
    ins = (
        sb.table("student_invitations")
        .insert(
            {
                "email": payload.email.lower(),
                "full_name": payload.full_name,
                "roll_number": payload.roll_number,
                "batch_id": payload.batch_id,
                "invited_by": teacher.id,
            }
        )
        .execute()
    )
    inv = ins.data[0]
    return {"invitation": inv, "invite_path": f"/login?invite={inv['token']}"}


@router.get("/invitations/{token}")
async def verify_invitation(token: str, settings: Settings = Depends(get_settings)):
    if not settings.is_supabase_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase is not configured.")
    sb = get_supabase_admin()
    inv = first_or_none(
        sb.table("student_invitations")
        .select("id, email, full_name, roll_number, batch_id, accepted_at, expires_at")
        .eq("token", token)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invitation token not found.")
    if inv.get("accepted_at"):
        raise HTTPException(status_code=400, detail="Invitation has already been accepted.")
    return inv


@router.post("/invitations/accept")
async def accept_invitation(payload: AcceptInvitationRequest, settings: Settings = Depends(get_settings)):
    """Register a student account from a teacher-issued invitation token. Role is hardcoded to 'student'."""
    if not settings.is_supabase_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase is not configured.")
    sb = get_supabase_admin()
    inv = first_or_none(sb.table("student_invitations").select("*").eq("token", payload.token))
    if not inv or inv.get("accepted_at"):
        raise HTTPException(status_code=400, detail="Invalid or already used invitation.")

    created = sb.auth.admin.create_user(
        {
            "email": inv["email"],
            "password": payload.password,
            "email_confirm": True,
            "user_metadata": {"full_name": payload.full_name or inv["full_name"], "role": "student"},
        }
    )
    user_id = created.user.id

    sb.table("profiles").insert(
        {
            "id": user_id,
            "email": inv["email"],
            "full_name": payload.full_name or inv["full_name"],
            "role": "student",  # Server-enforced; never teacher
        }
    ).execute()

    sb.table("student_profiles").insert(
        {
            "profile_id": user_id,
            "roll_number": inv.get("roll_number"),
            "date_of_birth": payload.date_of_birth,
            "guardian_name": payload.guardian_name,
            "guardian_phone": payload.guardian_phone,
            "ai_consent_verified": True,
            "invited_by": inv["invited_by"],
        }
    ).execute()

    if inv.get("batch_id"):
        sb.table("batch_members").insert({"batch_id": inv["batch_id"], "student_id": user_id}).execute()

    sb.table("student_invitations").update({"accepted_at": "now()"}).eq("id", inv["id"]).execute()
    return {"status": "registered", "email": inv["email"], "role": "student"}
