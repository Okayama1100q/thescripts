from __future__ import annotations

import io
from decimal import Decimal
from typing import Any, Dict, List, Optional
import fitz  # PyMuPDF
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, require_teacher
from app.core.supabase_client import create_signed_storage_url, first_or_none, get_supabase_admin

router = APIRouter(prefix="/examinations", tags=["examinations"])


class ExamCreateRequest(BaseModel):
    title: str
    subject_id: str
    batch_id: str  # UUID or "ALL"
    class_level: str = "Class 12"
    chapter_ids: List[str] = []
    exam_date: str
    start_time: str
    duration_minutes: int
    grace_period_minutes: int = 15
    maximum_marks: float
    pass_marks: float
    instructions: str = ""


class ExamUpdateRequest(BaseModel):
    title: Optional[str] = None
    subject_id: Optional[str] = None
    batch_id: Optional[str] = None
    exam_date: Optional[str] = None
    start_time: Optional[str] = None
    duration_minutes: Optional[int] = None
    grace_period_minutes: Optional[int] = None
    maximum_marks: Optional[float] = None
    pass_marks: Optional[float] = None
    instructions: Optional[str] = None
    status: Optional[str] = None


class QuestionInput(BaseModel):
    id: Optional[str] = None
    section_code: Optional[str] = None
    choice_group_label: Optional[str] = None
    question_number: str
    question_text: str
    latex_expressions: List[str] = []
    maximum_marks: float
    permitted_increment: float = 0.5
    display_order: int = 1


class SaveQuestionsRequest(BaseModel):
    sections: List[Dict[str, Any]] = []
    choice_groups: List[Dict[str, Any]] = []
    questions: List[QuestionInput]


@router.get("/metadata")
async def get_exam_metadata(teacher: AuthenticatedUser = Depends(require_teacher)):
    """Return active subjects (Physics and Mathematics only) and teacher batches."""
    sb = get_supabase_admin()
    subjects = (
        sb.table("subjects")
        .select("id, code, name, evaluation_module")
        .in_("code", ["MATH-12", "PHYS-12"])
        .eq("is_active", True)
        .order("name")
        .execute()
        .data
        or []
    )
    batches = sb.table("batches").select("id, name, academic_year").eq("teacher_id", teacher.id).order("created_at", desc=True).execute().data or []
    return {"subjects": subjects, "batches": batches}


@router.get("")
async def list_examinations(teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    res = (
        sb.table("examinations")
        .select("*, subjects(name, code, evaluation_module), batches(name)")
        .eq("teacher_id", teacher.id)
        .order("created_at", desc=True)
        .execute()
    )
    return {"examinations": res.data or []}


@router.post("")
async def create_examination(payload: ExamCreateRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    if payload.pass_marks > payload.maximum_marks:
        raise HTTPException(status_code=400, detail="Pass marks cannot exceed maximum marks.")
    sb = get_supabase_admin()
    subj = first_or_none(sb.table("subjects").select("id, code, is_active").eq("id", payload.subject_id))
    if not subj or subj["code"] not in ("MATH-12", "PHYS-12") or not subj.get("is_active", True):
        raise HTTPException(status_code=400, detail="Only active Physics and Mathematics subjects are allowed.")

    data = payload.model_dump()
    if payload.batch_id == "ALL":
        batches = sb.table("batches").select("id").eq("teacher_id", teacher.id).execute().data or []
        if not batches:
            raise HTTPException(status_code=400, detail="Create at least one batch before assigning All Batches.")
        data["batch_id"] = batches[0]["id"]
        if "[ALL_BATCHES]" not in (data.get("instructions") or ""):
            data["instructions"] = f"[ALL_BATCHES] {data.get('instructions') or ''}".strip()

    ins = (
        sb.table("examinations")
        .insert(
            {
                **data,
                "teacher_id": teacher.id,
                "status": "DRAFT",
            }
        )
        .execute()
    )
    return {"examination": ins.data[0]}


@router.put("/{exam_id}")
async def update_examination(exam_id: str, payload: ExamUpdateRequest, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    existing = first_or_none(sb.table("examinations").select("*").eq("id", exam_id).eq("teacher_id", teacher.id))
    if not existing:
        raise HTTPException(status_code=404, detail="Examination not found.")
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}

    if updates.get("batch_id") == "ALL":
        batches = sb.table("batches").select("id").eq("teacher_id", teacher.id).execute().data or []
        if not batches:
            raise HTTPException(status_code=400, detail="No batches found.")
        updates["batch_id"] = batches[0]["id"]
        instr = updates.get("instructions", existing.get("instructions") or "")
        if "[ALL_BATCHES]" not in instr:
            updates["instructions"] = f"[ALL_BATCHES] {instr}".strip()

    max_m = updates.get("maximum_marks", existing["maximum_marks"])
    pass_m = updates.get("pass_marks", existing["pass_marks"])
    if float(pass_m) > float(max_m):
        raise HTTPException(status_code=400, detail="Pass marks cannot exceed maximum marks.")

    updated = sb.table("examinations").update(updates).eq("id", exam_id).eq("teacher_id", teacher.id).execute().data[0]
    return {"examination": updated}


@router.delete("/{exam_id}")
async def delete_examination(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    existing = first_or_none(sb.table("examinations").select("id").eq("id", exam_id).eq("teacher_id", teacher.id))
    if not existing:
        raise HTTPException(status_code=404, detail="Examination not found.")
    sb.table("examinations").delete().eq("id", exam_id).eq("teacher_id", teacher.id).execute()
    return {"status": "deleted", "id": exam_id}


@router.get("/{exam_id}")
async def get_examination(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    exam = first_or_none(sb.table("examinations").select("*, subjects(*), batches(*)").eq("id", exam_id).eq("teacher_id", teacher.id))
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found.")
    sections = sb.table("exam_sections").select("*").eq("examination_id", exam_id).order("display_order").execute().data or []
    choice_groups = sb.table("question_choice_groups").select("*").eq("examination_id", exam_id).execute().data or []
    questions = sb.table("questions").select("*").eq("examination_id", exam_id).order("display_order").execute().data or []
    files = sb.table("question_files").select("*").eq("examination_id", exam_id).execute().data or []
    for f in files:
        f["signed_url"] = create_signed_storage_url(f["storage_bucket"], f["storage_path"])
    return {
        "examination": exam,
        "sections": sections,
        "choice_groups": choice_groups,
        "questions": questions,
        "files": files,
    }


@router.post("/{exam_id}/question-paper")
async def upload_question_paper(
    exam_id: str,
    file: UploadFile = File(...),
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    """Upload and store the original question paper PDF/image in private Supabase Storage (no mandatory OCR)."""
    sb = get_supabase_admin()
    existing = first_or_none(sb.table("examinations").select("id").eq("id", exam_id).eq("teacher_id", teacher.id))
    if not existing:
        raise HTTPException(status_code=404, detail="Examination not found.")

    file_bytes = await file.read()
    mime = file.content_type or "application/pdf"
    fname = file.filename or "question_paper.pdf"
    storage_path = f"{teacher.id}/{exam_id}/{fname}"

    page_count = 1
    if mime == "application/pdf" or fname.lower().endswith(".pdf"):
        mime = "application/pdf"
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        page_count = len(doc)
        doc.close()

    sb.storage.from_("question-papers").upload(storage_path, file_bytes, {"content-type": mime, "upsert": "true"})

    # Replace any previous question file for this examination so only the current paper is active
    sb.table("question_files").delete().eq("examination_id", exam_id).execute()
    qf = (
        sb.table("question_files")
        .insert(
            {
                "examination_id": exam_id,
                "file_name": fname,
                "storage_path": storage_path,
                "mime_type": mime,
                "file_size_bytes": len(file_bytes),
                "page_count": page_count,
                "uploaded_by": teacher.id,
            }
        )
        .execute()
        .data[0]
    )
    signed_url = create_signed_storage_url("question-papers", storage_path)
    return {
        "file": qf,
        "signed_url": signed_url,
        "page_count": page_count,
        "file_size_bytes": len(file_bytes),
    }


@router.delete("/{exam_id}/question-paper")
async def remove_question_paper(exam_id: str, teacher: AuthenticatedUser = Depends(require_teacher)):
    sb = get_supabase_admin()
    existing = first_or_none(sb.table("examinations").select("id").eq("id", exam_id).eq("teacher_id", teacher.id))
    if not existing:
        raise HTTPException(status_code=404, detail="Examination not found.")
    sb.table("question_files").delete().eq("examination_id", exam_id).execute()
    return {"status": "removed"}


@router.put("/{exam_id}/questions")
async def save_exam_questions(
    exam_id: str,
    payload: SaveQuestionsRequest,
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    """Validate total marks (including internal choice groups) and persist editable questions."""
    sb = get_supabase_admin()
    exam = sb.table("examinations").select("*").eq("id", exam_id).eq("teacher_id", teacher.id).single().execute().data

    # Validate marks accounting for internal choices
    grouped_labels = {cg["group_label"]: cg for cg in payload.choice_groups}
    total_marks = Decimal("0")
    for cg in payload.choice_groups:
        total_marks += Decimal(str(cg["maximum_marks"]))
    for q in payload.questions:
        if not q.choice_group_label or q.choice_group_label not in grouped_labels:
            total_marks += Decimal(str(q.maximum_marks))

    expected_max = Decimal(str(exam["maximum_marks"]))
    if total_marks != expected_max:
        raise HTTPException(
            status_code=400,
            detail=f"Question marks ({total_marks}) must equal examination maximum marks ({expected_max}).",
        )

    # Clear & rebuild sections, choice groups, and questions cleanly
    sb.table("questions").delete().eq("examination_id", exam_id).execute()
    sb.table("question_choice_groups").delete().eq("examination_id", exam_id).execute()
    sb.table("exam_sections").delete().eq("examination_id", exam_id).execute()

    section_map: Dict[str, str] = {}
    for idx, s in enumerate(payload.sections, start=1):
        ins = (
            sb.table("exam_sections")
            .insert(
                {
                    "examination_id": exam_id,
                    "section_code": s["section_code"],
                    "title": s["title"],
                    "instructions": s.get("instructions", ""),
                    "display_order": idx,
                }
            )
            .execute()
        )
        section_map[s["section_code"]] = ins.data[0]["id"]

    cg_map: Dict[str, str] = {}
    for cg in payload.choice_groups:
        ins = (
            sb.table("question_choice_groups")
            .insert(
                {
                    "examination_id": exam_id,
                    "section_id": section_map.get(cg.get("section_code", "")),
                    "group_label": cg["group_label"],
                    "required_count": cg.get("required_count", 1),
                    "maximum_marks": cg["maximum_marks"],
                }
            )
            .execute()
        )
        cg_map[cg["group_label"]] = ins.data[0]["id"]

    inserted_questions = []
    for idx, q in enumerate(payload.questions, start=1):
        ins = (
            sb.table("questions")
            .insert(
                {
                    "examination_id": exam_id,
                    "section_id": section_map.get(q.section_code or ""),
                    "choice_group_id": cg_map.get(q.choice_group_label or ""),
                    "question_number": q.question_number,
                    "question_text": q.question_text,
                    "latex_expressions": q.latex_expressions,
                    "maximum_marks": q.maximum_marks,
                    "permitted_increment": q.permitted_increment,
                    "display_order": q.display_order or idx,
                }
            )
            .execute()
        )
        inserted_questions.append(ins.data[0])

    return {"questions": inserted_questions, "validated_total_marks": float(total_marks)}


@router.post("/{exam_id}/publish")
async def publish_examination(
    exam_id: str,
    mode: str = "ACTIVE",  # ACTIVE or SCHEDULED
    teacher: AuthenticatedUser = Depends(require_teacher),
):
    if mode not in ("ACTIVE", "SCHEDULED"):
        raise HTTPException(status_code=400, detail="Mode must be ACTIVE or SCHEDULED.")
    sb = get_supabase_admin()
    exam = sb.table("examinations").select("*").eq("id", exam_id).eq("teacher_id", teacher.id).single().execute().data

    # Assign all students in the batch (or all teacher batches if [ALL_BATCHES])
    if "[ALL_BATCHES]" in (exam.get("instructions") or ""):
        t_batches = sb.table("batches").select("id").eq("teacher_id", teacher.id).execute().data or []
        b_ids = [b["id"] for b in t_batches]
        members = sb.table("batch_members").select("student_id").in_("batch_id", b_ids or ["00000000-0000-0000-0000-000000000000"]).execute().data or []
    else:
        members = sb.table("batch_members").select("student_id").eq("batch_id", exam["batch_id"]).execute().data or []
    for m in members:
        sb.table("exam_assignments").upsert(
            {"examination_id": exam_id, "student_id": m["student_id"]},
            on_conflict="examination_id,student_id",
        ).execute()

    updated = (
        sb.table("examinations")
        .update({"status": mode, "published_at": "now()"})
        .eq("id", exam_id)
        .execute()
        .data[0]
    )
    return {"examination": updated, "assigned_students": len(members)}
