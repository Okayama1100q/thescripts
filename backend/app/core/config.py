from __future__ import annotations

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "development"
    APP_NAME: str = "Scripts"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:3000"
    LOG_LEVEL: str = "INFO"

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # AI Provider (backend-only)
    AI_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    AI_OCR_MODEL: str = "gemini-3.5-flash"
    AI_EVALUATION_MODEL: str = "gemini-3.5-flash"
    AI_GENERATION_MODEL: str = "gemini-3.5-flash"
    AI_MAX_CONCURRENT_JOBS: int = 4
    AI_REQUEST_TIMEOUT_SECONDS: int = 90

    # Compliance & Student Data Guardrails
    AI_PROVIDER_ELIGIBLE: bool = True
    AI_STUDENT_DATA_COMPLIANT: bool = True
    AI_ALLOW_UNDERAGE_PROCESSING: bool = False
    MINIMUM_STUDENT_AGE_FOR_AI: int = 13

    # Explicit Development Demo Mode (strictly separated from production)
    ENABLE_DEMO_MODE: bool = False

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY and "your-project" not in self.SUPABASE_URL)

    @property
    def is_ai_configured(self) -> bool:
        if self.AI_PROVIDER == "gemini":
            return bool(self.GEMINI_API_KEY and "your-gemini" not in self.GEMINI_API_KEY)
        return False

    def check_ai_eligibility(self, student_age: int | None = None, ai_consent_verified: bool = True) -> tuple[bool, str | None]:
        """Verify provider eligibility, credentials, and student-data compliance before AI processing."""
        if not self.AI_PROVIDER_ELIGIBLE:
            return False, "AI provider is marked ineligible in server configuration (AI_PROVIDER_ELIGIBLE=false)."
        if not self.AI_STUDENT_DATA_COMPLIANT:
            return False, "Student-data compliance requirements are not met (AI_STUDENT_DATA_COMPLIANT=false)."
        if not self.is_ai_configured:
            return False, f"AI provider '{self.AI_PROVIDER}' credentials are not configured on the backend."
        if not ai_consent_verified:
            return False, "Student AI processing consent has not been verified."
        if student_age is not None and student_age < self.MINIMUM_STUDENT_AGE_FOR_AI and not self.AI_ALLOW_UNDERAGE_PROCESSING:
            return False, f"Restricted AI processing is disabled for underage users (< {self.MINIMUM_STUDENT_AGE_FOR_AI} years)."
        return True, None


@lru_cache
def get_settings() -> Settings:
    return Settings()
