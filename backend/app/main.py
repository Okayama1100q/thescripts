from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.routers import answer_bank, auth, demo, evaluation, examinations, health, results, student, submissions, teacher

settings = get_settings()

app = FastAPI(
    title="Scripts API",
    description="Every step deserves a mark. CBSE Class 12 Examination Management & AI-Assisted Evaluation API.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {
        "service": "Scripts API",
        "tagline": "Every step deserves a mark.",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
    }


app.include_router(health.router)
app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(teacher.router, prefix=settings.API_V1_PREFIX)
app.include_router(examinations.router, prefix=settings.API_V1_PREFIX)
app.include_router(answer_bank.router, prefix=settings.API_V1_PREFIX)
app.include_router(submissions.router, prefix=settings.API_V1_PREFIX)
app.include_router(evaluation.router, prefix=settings.API_V1_PREFIX)
app.include_router(results.router, prefix=settings.API_V1_PREFIX)
app.include_router(student.router, prefix=settings.API_V1_PREFIX)
app.include_router(demo.router, prefix=settings.API_V1_PREFIX)
