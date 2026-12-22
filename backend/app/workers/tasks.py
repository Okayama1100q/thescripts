from __future__ import annotations

import asyncio
import logging
from celery import shared_task

from app.core.supabase_client import get_supabase_admin
from app.services.ai.base import AIUnavailableError
from app.services.evaluation.pipeline import run_submission_evaluation_pipeline

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name="scripts.evaluate_submission",
    max_retries=3,
    default_retry_delay=15,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
)
def evaluate_submission_task(self, submission_id: str, job_id: str) -> dict:
    """Asynchronous Celery task executing the 6-stage evaluation pipeline."""
    sb = get_supabase_admin()
    try:
        sb.table("evaluation_jobs").update({"celery_task_id": self.request.id}).eq("id", job_id).execute()
        return asyncio.run(run_submission_evaluation_pipeline(submission_id=submission_id, job_id=job_id))
    except AIUnavailableError as exc:
        logger.error("AI unavailable for submission %s: %s", submission_id, exc)
        sb.table("evaluation_jobs").update({"status": "FAILED", "error_message": str(exc)}).eq("id", job_id).execute()
        sb.table("submissions").update({"status": "FAILED"}).eq("id", submission_id).execute()
        raise
    except Exception as exc:
        logger.exception("Evaluation pipeline failed for submission %s", submission_id)
        retry_count = self.request.retries + 1
        sb.table("evaluation_jobs").update(
            {"status": "FAILED", "error_message": str(exc), "retry_count": retry_count}
        ).eq("id", job_id).execute()
        sb.table("submissions").update({"status": "FAILED"}).eq("id", submission_id).execute()
        raise
