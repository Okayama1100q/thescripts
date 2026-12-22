from __future__ import annotations

from dataclasses import dataclass
import hashlib
import threading
import time
from typing import Dict, Optional, Tuple
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.supabase_client import first_or_none, get_supabase_admin

bearer_scheme = HTTPBearer(auto_error=False)

# Short-lived in-memory cache for verified tokens -> AuthenticatedUser to avoid
# repeating remote Supabase Auth + profiles round-trips on every API request.
_AUTH_CACHE_TTL_SECONDS = 60.0
_AUTH_CACHE_MAX_SIZE = 512
_auth_cache: Dict[str, Tuple[float, "AuthenticatedUser"]] = {}
_auth_cache_lock = threading.Lock()


def _get_cached_user(token_hash: str) -> Optional["AuthenticatedUser"]:
    now = time.time()
    with _auth_cache_lock:
        entry = _auth_cache.get(token_hash)
        if not entry:
            return None
        expires_at, user = entry
        if now >= expires_at:
            _auth_cache.pop(token_hash, None)
            return None
        return user


def _set_cached_user(token_hash: str, user: "AuthenticatedUser", jwt_exp: Optional[float] = None) -> None:
    now = time.time()
    ttl_deadline = now + _AUTH_CACHE_TTL_SECONDS
    if jwt_exp is not None:
        ttl_deadline = min(ttl_deadline, float(jwt_exp))
    if ttl_deadline <= now:
        return
    with _auth_cache_lock:
        if len(_auth_cache) >= _AUTH_CACHE_MAX_SIZE:
            # Evict expired entries first, otherwise clear oldest
            expired = [k for k, (exp_ts, _) in _auth_cache.items() if exp_ts <= now]
            for k in expired:
                _auth_cache.pop(k, None)
            if len(_auth_cache) >= _AUTH_CACHE_MAX_SIZE:
                _auth_cache.clear()
        _auth_cache[token_hash] = (ttl_deadline, user)


@dataclass
class AuthenticatedUser:
    id: str
    email: str
    role: str  # 'teacher' | 'admin' | 'student'
    full_name: str = ""
    is_demo: bool = False


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
        )

    token = credentials.credentials

    # Explicit demo token handling ONLY when ENABLE_DEMO_MODE=true and APP_ENV != production
    if settings.ENABLE_DEMO_MODE and settings.APP_ENV != "production" and token.startswith("demo:"):
        role = token.split(":", 1)[1]
        if role == "teacher":
            return AuthenticatedUser(
                id="00000000-0000-0000-0000-000000000001",
                email="teacher.demo@scripts.edu",
                role="teacher",
                full_name="Dr. Ananya Sharma (Demo)",
                is_demo=True,
            )
        if role == "student":
            return AuthenticatedUser(
                id="00000000-0000-0000-0000-000000000002",
                email="aarav.demo@scripts.edu",
                role="student",
                full_name="Aarav Verma (Demo)",
                is_demo=True,
            )

    if not settings.is_supabase_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is not configured on the backend.",
        )

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cached = _get_cached_user(token_hash)
    if cached is not None:
        return cached

    jwt_exp: Optional[float] = None
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "HS256")
        unverified_claims = jwt.decode(token, options={"verify_signature": False})
        jwt_exp = unverified_claims.get("exp")
        if alg == "HS256" and settings.SUPABASE_JWT_SECRET:
            payload = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
            )
            user_id = payload.get("sub")
            email = payload.get("email", "")
        else:
            sb = get_supabase_admin()
            try:
                user_res = sb.auth.get_user(token)
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Session expired or invalid: {exc}") from exc
            if not user_res or not user_res.user:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token.")
            user_id = user_res.user.id
            email = user_res.user.email or ""
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid or expired token: {exc}") from exc

    # Always resolve role from server-controlled profiles table (never trust client-supplied role)
    sb = get_supabase_admin()
    profile = first_or_none(sb.table("profiles").select("id, email, full_name, role, is_active").eq("id", user_id))
    if not profile:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User profile not found.")
    if not profile.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    auth_user = AuthenticatedUser(
        id=profile["id"],
        email=profile.get("email") or email,
        role=profile["role"],
        full_name=profile.get("full_name", ""),
        is_demo=False,
    )
    _set_cached_user(token_hash, auth_user, jwt_exp=jwt_exp)
    return auth_user


async def require_teacher(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if user.role not in ("teacher", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher or Admin role required for this action.",
        )
    return user


async def require_student(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student role required for this action.",
        )
    return user
