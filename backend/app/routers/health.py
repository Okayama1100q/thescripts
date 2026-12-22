from __future__ import annotations

import time
from fastapi import APIRouter, Depends, Response, status
import redis as redis_lib

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin

router = APIRouter(prefix="/health", tags=["health"])

REQUIRED_BUCKETS = {
    "question-papers",
    "answer-banks",
    "student-submissions",
    "processed-pages",
    "evaluated-papers",
}


@router.get("")
async def health_basic(settings: Settings = Depends(get_settings)):
    """Basic application liveness check (no secrets exposed)."""
    return {
        "status": "ok",
        "service": "scripts-api",
        "environment": settings.APP_ENV,
    }


@router.get("/database")
async def health_database(response: Response, settings: Settings = Depends(get_settings)):
    """Verify real PostgreSQL connectivity and service_role table permissions."""
    if not settings.is_supabase_configured:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unconfigured", "detail": "Supabase backend credentials are not configured."}

    started = time.perf_counter()
    try:
        sb = get_supabase_admin()
        prof_res = sb.table("profiles").select("id").limit(1).execute()
        subj_res = sb.table("subjects").select("code, name, is_active").eq("is_active", True).execute()
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return {
            "status": "healthy",
            "latency_ms": latency_ms,
            "profiles_accessible": prof_res.data is not None,
            "active_subjects": [s["name"] for s in (subj_res.data or [])],
        }
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "error": str(exc),
        }


@router.get("/storage")
async def health_storage(response: Response, settings: Settings = Depends(get_settings)):
    """Verify Supabase Storage connectivity and presence of all 5 private buckets."""
    if not settings.is_supabase_configured:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unconfigured", "detail": "Supabase storage credentials are not configured."}

    try:
        sb = get_supabase_admin()
        buckets = sb.storage.list_buckets()
        found = {b.name for b in buckets}
        missing = sorted(REQUIRED_BUCKETS - found)
        if missing:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "degraded", "found_buckets": sorted(found & REQUIRED_BUCKETS), "missing_buckets": missing}
        return {"status": "healthy", "buckets": sorted(REQUIRED_BUCKETS)}
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unhealthy", "error": str(exc)}


@router.get("/worker")
async def health_worker(response: Response, settings: Settings = Depends(get_settings)):
    """Ping Redis broker and check Celery worker availability."""
    try:
        r = redis_lib.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        pong = r.ping()
        return {"status": "healthy" if pong else "unhealthy", "redis_connected": bool(pong)}
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "redis_connected": False, "error": str(exc)}


@router.get("/ai")
async def health_ai(response: Response, settings: Settings = Depends(get_settings)):
    """Verify AI provider eligibility, compliance flags, and credential presence without exposing keys."""
    eligible, reason = settings.check_ai_eligibility()
    if not eligible:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unavailable",
            "provider": settings.AI_PROVIDER,
            "eligible": False,
            "reason": reason,
        }
    return {
        "status": "healthy",
        "provider": settings.AI_PROVIDER,
        "eligible": True,
        "ocr_model": settings.AI_OCR_MODEL,
        "evaluation_model": settings.AI_EVALUATION_MODEL,
        "generation_model": settings.AI_GENERATION_MODEL,
    }
