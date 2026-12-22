from __future__ import annotations

from app.core.config import Settings, get_settings
from app.services.ai.base import AIService, AIUnavailableError
from app.services.ai.gemini_adapter import GeminiAdapter


def get_ai_service(
    settings: Settings | None = None,
    student_age: int | None = None,
    ai_consent_verified: bool = True,
) -> AIService:
    """Return the configured AI adapter after verifying eligibility, credentials, and compliance."""
    cfg = settings or get_settings()
    eligible, reason = cfg.check_ai_eligibility(
        student_age=student_age,
        ai_consent_verified=ai_consent_verified,
    )
    if not eligible:
        raise AIUnavailableError(reason or "AI service is unavailable.")

    if cfg.AI_PROVIDER == "gemini":
        return GeminiAdapter(cfg)

    raise AIUnavailableError(f"Unsupported AI_PROVIDER '{cfg.AI_PROVIDER}'.")
