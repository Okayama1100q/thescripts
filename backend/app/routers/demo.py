from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from app.core.config import Settings, get_settings

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("/status")
async def get_demo_status(settings: Settings = Depends(get_settings)):
    return {
        "demo_mode_enabled": settings.ENABLE_DEMO_MODE and settings.APP_ENV != "production",
        "app_env": settings.APP_ENV,
        "supabase_configured": settings.is_supabase_configured,
        "ai_configured": settings.is_ai_configured,
        "ai_provider": settings.AI_PROVIDER,
    }


@router.get("/sample-dataset")
async def get_synthetic_demo_dataset(settings: Settings = Depends(get_settings)):
    """
    Explicit development demo dataset, strictly gated behind ENABLE_DEMO_MODE=true
    and never active in production.
    """
    if not (settings.ENABLE_DEMO_MODE and settings.APP_ENV != "production"):
        raise HTTPException(status_code=403, detail="Demo mode is disabled.")

    return {
        "label": "DEVELOPMENT DEMO MODE — SYNTHETIC CBSE CLASS 12 DATA",
        "teacher": {
            "name": "Dr. Ananya Sharma",
            "email": "teacher.demo@scripts.edu",
            "subjects": ["Mathematics (041)", "Physics (042)"],
        },
        "teacher_stats": {
            "registered_students": 42,
            "active_examinations": 2,
            "upcoming_examinations": 3,
            "total_submissions": 118,
            "pending_evaluations": 6,
            "completed_evaluations": 112,
            "manual_reviews": 4,
            "unreleased_results": 9,
            "class_average_percentage": 81.4,
        },
        "sample_exam": {
            "id": "demo-exam-math-12",
            "title": "CBSE Class 12 Pre-Board: Integral Calculus & Differential Equations",
            "subject": "Mathematics",
            "batch": "Batch Alpha 2026-27",
            "maximum_marks": 40,
            "pass_marks": 14,
            "duration_minutes": 90,
            "status": "ACTIVE",
        },
        "sample_evaluation": {
            "question_number": "32",
            "maximum_marks": 5,
            "awarded_marks": 4,
            "status": "partially_correct",
            "review_required": False,
            "steps": [
                {
                    "rubric_step_id": "step_1",
                    "description": "Correct method: Integration by parts setup (u = x, dv = e^x dx)",
                    "maximum_marks": 1,
                    "awarded_marks": 1,
                    "status": "correct",
                    "evidence": "Let u = x, dv = e^x dx => du = dx, v = e^x",
                    "page_number": 3,
                    "feedback": "Correct method",
                },
                {
                    "rubric_step_id": "step_2",
                    "description": "Apply formula u*v - integral(v du)",
                    "maximum_marks": 2,
                    "awarded_marks": 2,
                    "status": "correct",
                    "evidence": "I = x e^x - integral(e^x dx)",
                    "page_number": 3,
                    "feedback": "Accurate substitution",
                },
                {
                    "rubric_step_id": "step_3",
                    "description": "Final integration and constant + C",
                    "maximum_marks": 2,
                    "awarded_marks": 1,
                    "status": "partially_correct",
                    "evidence": "x e^x + e^x + C",
                    "page_number": 3,
                    "feedback": "Sign error in final term (- e^x written as + e^x).",
                },
            ],
            "errors": [
                {
                    "type": "sign_error",
                    "description": "Incorrect final sign on -e^x",
                    "marks_deducted": 1,
                }
            ],
            "feedback": "Review the final simplification.",
        },
    }
