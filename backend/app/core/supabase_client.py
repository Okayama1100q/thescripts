from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, Optional
from supabase import Client, ClientOptions, create_client
from app.core.config import get_settings


def first_or_none(query: Any) -> Optional[Dict[str, Any]]:
    """Safely execute a .maybe_single() query (supabase>=2.34 returns None on 0 rows)."""
    res = query.maybe_single().execute()
    return res.data if res else None


@lru_cache
def get_supabase_admin() -> Client:
    """
    Trusted backend administration client using SUPABASE_SERVICE_ROLE_KEY.
    Never overridden by any user session. Never exposed to frontends.
    """
    settings = get_settings()
    if not settings.is_supabase_configured:
        raise RuntimeError("Supabase URL and Service Role Key must be configured.")
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)


def get_supabase_auth_client() -> Client:
    """
    Ephemeral Supabase client for password authentication (sign_in_with_password).
    Never shares state with the singleton get_supabase_admin() client.
    """
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise RuntimeError("Supabase URL and Anon/Publishable Key must be configured.")
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)


def get_supabase_user_client(access_token: str) -> Client:
    """
    Authenticated user-scoped Supabase client using SUPABASE_ANON_KEY + user Bearer token
    so PostgreSQL Row Level Security (RLS) is enforced for user-initiated queries.
    """
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise RuntimeError("Supabase URL and Anon/Publishable Key must be configured.")
    options = ClientOptions(headers={"Authorization": f"Bearer {access_token}"})
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY, options=options)


def create_signed_storage_url(bucket: str, path: str, expires_in_seconds: int = 900) -> str:
    """Create a short-lived signed URL for a private Supabase Storage object after authorization."""
    client = get_supabase_admin()
    res = client.storage.from_(bucket).create_signed_url(path, expires_in_seconds)
    if isinstance(res, dict):
        return res.get("signedURL") or res.get("signedUrl") or ""
    return getattr(res, "signed_url", "") or ""
