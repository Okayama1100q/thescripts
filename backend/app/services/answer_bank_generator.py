from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

import fitz

from app.core.config import Settings, get_settings
from app.core.supabase_client import first_or_none, get_supabase_admin
from app.services.ai.base import AIProviderError
from app.services.ai.factory import get_ai_service

logger = logging.getLogger(__name__)

_active_jobs_lock = threading.Lock()
_active_exam_jobs: Set[str] = set()


def is_generation_running(exam_id: str) -> bool:
    with _active_jobs_lock:
        return exam_id in _active_exam_jobs


def _try_acquire_job(exam_id: str) -> bool:
    with _active_jobs_lock:
        if exam_id in _active_exam_jobs:
            return False
        _active_exam_jobs.add(exam_id)
        return True


def _release_job(exam_id: str) -> None:
    with _active_jobs_lock:
        _active_exam_jobs.discard(exam_id)


def _update_job_state(sb: Any, qf_id: Optional[str], existing_meta: Dict[str, Any], job_state: Dict[str, Any]) -> None:
    if not qf_id:
        return
    merged = dict(existing_meta or {})
    merged["generation_job"] = {
        **job_state,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        sb.table("question_files").update({"ocr_extracted_json": merged}).eq("id", qf_id).execute()
    except Exception as exc:
        logger.warning("Failed to persist generation job state for qf=%s: %s", qf_id, exc)


def _save_solution_and_rubric(
    sb: Any,
    bank_id: str,
    question: Dict[str, Any],
    sol_payload: Dict[str, Any],
    teacher_id: str,
    answer_source: str,
) -> Dict[str, Any]:
    q_max = float(question.get("maximum_marks") or 1)
    steps = sol_payload.get("rubric_steps") or []
    if not steps:
        steps = [
            {
                "rubric_step_id": "step_1",
                "description": "Complete correct solution and final answer",
                "expected_expression": sol_payload.get("expected_answer") or "",
                "maximum_marks": q_max,
                "is_mandatory": True,
                "keywords": [],
            }
        ]
    else:
        # Normalize step maximums proportionally if AI sum differs slightly from question max
        step_sum = sum(float(s.get("maximum_marks") or 0) for s in steps)
        if step_sum > 0 and abs(step_sum - q_max) > 0.01:
            scale = q_max / step_sum
            running = 0.0
            for idx, st in enumerate(steps):
                if idx == len(steps) - 1:
                    st["maximum_marks"] = round(max(0.0, q_max - running), 2)
                else:
                    val = round(float(st.get("maximum_marks") or 0) * scale * 2) / 2
                    st["maximum_marks"] = val
                    running += val

    sol = (
        sb.table("answer_solutions")
        .upsert(
            {
                "answer_bank_id": bank_id,
                "question_id": question["id"],
                "expected_answer": sol_payload.get("expected_answer") or "",
                "detailed_solution": sol_payload.get("detailed_solution") or sol_payload.get("expected_answer") or "",
                "mathematical_expressions": sol_payload.get("mathematical_expressions") or [],
                "important_concepts": sol_payload.get("important_concepts") or [],
                "required_formulas": sol_payload.get("required_formulas") or [],
                "alternative_methods": sol_payload.get("alternative_methods") or [],
                "diagram_requirements": sol_payload.get("diagram_requirements") or "",
                "common_mistakes": sol_payload.get("common_mistakes") or [],
                "unit_requirements": sol_payload.get("unit_requirements") or "",
                "answer_source": answer_source,
                "verification_status": "DRAFT",
                "updated_by": teacher_id,
            },
            on_conflict="question_id",
        )
        .execute()
        .data[0]
    )

    rubric = (
        sb.table("marking_rubrics")
        .upsert(
            {
                "question_id": question["id"],
                "answer_solution_id": sol["id"],
                "total_marks": q_max,
                "verification_status": "DRAFT",
            },
            on_conflict="question_id",
        )
        .execute()
        .data[0]
    )

    sb.table("rubric_steps").delete().eq("rubric_id", rubric["id"]).execute()
    for idx, step in enumerate(steps, start=1):
        sb.table("rubric_steps").insert(
            {
                "rubric_id": rubric["id"],
                "step_key": step.get("rubric_step_id") or f"step_{idx}",
                "step_order": idx,
                "description": step.get("description") or f"Step {idx}",
                "expected_expression": step.get("expected_expression"),
                "maximum_marks": float(step.get("maximum_marks") or 0),
                "is_mandatory": bool(step.get("is_mandatory", True)),
                "keywords": step.get("keywords") or [],
            }
        ).execute()

    return sol


def _build_sections_progress(
    sections: List[Dict[str, Any]],
    questions: List[Dict[str, Any]],
    completed_qids: Set[str],
) -> List[Dict[str, Any]]:
    sec_by_id = {s["id"]: s for s in sections}
    grouped: Dict[str, Dict[str, Any]] = {}
    for q in questions:
        sec = sec_by_id.get(q.get("section_id") or "")
        code = sec["section_code"] if sec else "General"
        if code not in grouped:
            grouped[code] = {"section_code": code, "total": 0, "completed": 0}
        grouped[code]["total"] += 1
        if q["id"] in completed_qids:
            grouped[code]["completed"] += 1
    return list(grouped.values())


async def run_answer_bank_generation_job(
    exam_id: str,
    teacher_id: str,
    settings: Optional[Settings] = None,
    only_missing: bool = True,
) -> None:
    """
    Multi-stage resilient Answer Bank generation pipeline:
      1. Read question paper PDF/image in 3-page chunks (if questions don't exist yet).
      2. Save sections, choice groups, and question inventory to Supabase.
      3. Generate answers in batches of 4 questions with retries & fallback models.
      4. Save each batch incrementally so partial progress is never lost.
    """
    if not _try_acquire_job(exam_id):
        logger.info("Answer bank generation already running for exam %s", exam_id)
        return

    cfg = settings or get_settings()
    sb = get_supabase_admin()
    qf = first_or_none(sb.table("question_files").select("*").eq("examination_id", exam_id))
    qf_id = qf["id"] if qf else None
    qf_meta = (qf.get("ocr_extracted_json") or {}) if qf else {}

    job_state: Dict[str, Any] = {
        "status": "PROCESSING",
        "stage": "Initializing answer bank generation",
        "total_pages": (qf.get("page_count") or 1) if qf else 0,
        "processed_pages": 0,
        "total_questions": 0,
        "completed_questions": 0,
        "sections_progress": [],
        "failed_question_ids": [],
        "detected_subject": None,
        "subject_mismatch_warning": None,
        "user_message": None,
    }
    _update_job_state(sb, qf_id, qf_meta, job_state)

    try:
        exam = (
            sb.table("examinations")
            .select("*, subjects(name)")
            .eq("id", exam_id)
            .eq("teacher_id", teacher_id)
            .single()
            .execute()
            .data
        )
        subject_name = (exam.get("subjects") or {}).get("name", "Physics")
        class_level = exam.get("class_level", "Class 12")

        ai = get_ai_service(cfg)

        bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
        if not bank:
            bank = (
                sb.table("answer_banks")
                .insert(
                    {
                        "examination_id": exam_id,
                        "title": f"{exam['title']} Answer Bank",
                        "created_by": teacher_id,
                        "status": "DRAFT",
                    }
                )
                .execute()
                .data[0]
            )
        elif bank.get("status") == "APPROVED":
            raise AIProviderError("Answer bank is approved and locked. Unlock it before regenerating.")

        # STAGE 1 & 2: Extract question inventory if not yet in DB
        existing_qs = (
            sb.table("questions")
            .select("*")
            .eq("examination_id", exam_id)
            .order("display_order")
            .execute()
            .data
            or []
        )
        existing_secs = (
            sb.table("exam_sections")
            .select("*")
            .eq("examination_id", exam_id)
            .order("display_order")
            .execute()
            .data
            or []
        )

        if not existing_qs:
            if not qf:
                raise AIProviderError("Upload a question paper before generating an answer bank.")
            file_bytes = sb.storage.from_(qf["storage_bucket"]).download(qf["storage_path"])
            mime_type = qf.get("mime_type") or "application/pdf"

            extracted_sections: Dict[str, Dict[str, Any]] = {}
            extracted_questions: List[Dict[str, Any]] = []
            seen_q_nums: Set[str] = set()
            detected_subjects: List[str] = []

            if mime_type == "application/pdf" or qf["file_name"].lower().endswith(".pdf"):
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                total_pages = len(doc)
                job_state["total_pages"] = total_pages
                chunk_size = 3
                for start in range(0, total_pages, chunk_size):
                    end = min(total_pages, start + chunk_size)
                    job_state["stage"] = f"Reading question paper — {end}/{total_pages} pages"
                    _update_job_state(sb, qf_id, qf_meta, job_state)

                    chunk_doc = fitz.open()
                    chunk_doc.insert_pdf(doc, from_page=start, to_page=end - 1)
                    chunk_bytes = chunk_doc.tobytes()
                    chunk_doc.close()

                    chunk_res, _ = await ai.extract_question_paper_chunk(
                        file_bytes=chunk_bytes,
                        mime_type="application/pdf",
                        subject_name=subject_name,
                        class_level=class_level,
                        page_range_label=f"{start + 1}-{end} of {total_pages}",
                    )
                    if chunk_res.get("detected_subject"):
                        detected_subjects.append(chunk_res["detected_subject"])
                    for sec in chunk_res.get("sections") or []:
                        code = str(sec.get("section_code") or "A").strip()
                        if code and code not in extracted_sections:
                            extracted_sections[code] = sec

                    for rq in chunk_res.get("questions") or []:
                        qnum = str(rq.get("question_number") or "").strip()
                        if rq.get("continues_from_previous") and extracted_questions and not qnum:
                            extracted_questions[-1]["question_text"] += "\n" + (rq.get("question_text") or "")
                            continue
                        if not qnum:
                            qnum = str(len(extracted_questions) + 1)
                        if qnum in seen_q_nums:
                            # Merge continuation / alternative into existing question
                            for prev in extracted_questions:
                                if str(prev.get("question_number")) == qnum:
                                    prev["question_text"] += "\n" + (rq.get("question_text") or "")
                                    break
                            continue
                        seen_q_nums.add(qnum)
                        if rq.get("has_internal_choice") and rq.get("alternative_question_text"):
                            rq["question_text"] = (
                                f"{rq.get('question_text', '')}\n\n[OR]\n\n{rq.get('alternative_question_text')}"
                            )
                        extracted_questions.append(rq)

                    job_state["processed_pages"] = end
                    job_state["stage"] = f"Identifying questions — {len(extracted_questions)} detected"
                    _update_job_state(sb, qf_id, qf_meta, job_state)
                doc.close()
            else:
                job_state["total_pages"] = 1
                job_state["stage"] = "Reading question paper image"
                _update_job_state(sb, qf_id, qf_meta, job_state)
                chunk_res, _ = await ai.extract_question_paper_chunk(
                    file_bytes=file_bytes,
                    mime_type=mime_type,
                    subject_name=subject_name,
                    class_level=class_level,
                    page_range_label="1 of 1",
                )
                if chunk_res.get("detected_subject"):
                    detected_subjects.append(chunk_res["detected_subject"])
                for sec in chunk_res.get("sections") or []:
                    code = str(sec.get("section_code") or "A").strip()
                    if code:
                        extracted_sections[code] = sec
                extracted_questions = chunk_res.get("questions") or []
                job_state["processed_pages"] = 1

            # Subject mismatch check
            for ds in detected_subjects:
                if ds and ds.lower() not in ("unknown", "") and subject_name.lower() not in ds.lower():
                    job_state["detected_subject"] = ds
                    job_state["subject_mismatch_warning"] = (
                        f"Warning: Selected examination subject is {subject_name}, "
                        f"but the uploaded question paper appears to be {ds}."
                    )
                    break

            if not extracted_questions:
                raise AIProviderError("No questions could be identified from the uploaded question paper.")

            # Persist sections
            sec_id_by_code: Dict[str, str] = {}
            for s_idx, (code, sec) in enumerate(extracted_sections.items(), start=1):
                ins_sec = (
                    sb.table("exam_sections")
                    .upsert(
                        {
                            "examination_id": exam_id,
                            "section_code": code,
                            "title": sec.get("title") or f"Section {code}",
                            "instructions": sec.get("instructions") or "",
                            "display_order": s_idx,
                        },
                        on_conflict="examination_id,section_code",
                    )
                    .execute()
                    .data[0]
                )
                sec_id_by_code[code] = ins_sec["id"]
                existing_secs.append(ins_sec)

            # Persist questions
            for q_idx, rq in enumerate(extracted_questions, start=1):
                sec_code = str(rq.get("section_code") or "A").strip()
                ins_q = (
                    sb.table("questions")
                    .insert(
                        {
                            "examination_id": exam_id,
                            "section_id": sec_id_by_code.get(sec_code),
                            "question_number": str(rq.get("question_number") or q_idx),
                            "question_text": rq.get("question_text") or "",
                            "latex_expressions": rq.get("latex_expressions") or [],
                            "maximum_marks": float(rq.get("maximum_marks") or 1),
                            "question_type": rq.get("question_type") or "subjective",
                            "display_order": q_idx,
                        }
                    )
                    .execute()
                    .data[0]
                )
                existing_qs.append(ins_q)

        # STAGE 3 & 4: Generate missing solutions in batches of 4
        existing_sols = (
            sb.table("answer_solutions")
            .select("question_id")
            .eq("answer_bank_id", bank["id"])
            .execute()
            .data
            or []
        )
        completed_qids: Set[str] = {s["question_id"] for s in existing_sols}

        pending_qs = [q for q in existing_qs if (not only_missing or q["id"] not in completed_qids)]
        job_state["total_questions"] = len(existing_qs)
        job_state["completed_questions"] = len(completed_qids)
        job_state["sections_progress"] = _build_sections_progress(existing_secs, existing_qs, completed_qids)
        _update_job_state(sb, qf_id, qf_meta, job_state)

        batch_size = 4
        failed_qids: List[str] = []

        for i in range(0, len(pending_qs), batch_size):
            batch = pending_qs[i : i + batch_size]
            batch_payload = [
                {
                    "question_id": q["id"],
                    "question_number": q["question_number"],
                    "question_text": q["question_text"],
                    "maximum_marks": float(q["maximum_marks"]),
                    "question_type": q.get("question_type", "subjective"),
                }
                for q in batch
            ]
            job_state["stage"] = (
                f"Generating solutions — {len(completed_qids)}/{len(existing_qs)} questions"
            )
            _update_job_state(sb, qf_id, qf_meta, job_state)

            try:
                batch_res, _ = await ai.generate_answer_solutions_batch(
                    questions_batch=batch_payload,
                    subject_name=subject_name,
                    class_level=class_level,
                    instructions=exam.get("instructions") or "",
                )
                sols_by_qid = {str(s.get("question_id")): s for s in (batch_res.get("solutions") or [])}
                sols_by_qnum = {str(s.get("question_number")): s for s in (batch_res.get("solutions") or [])}

                for q in batch:
                    sol_item = sols_by_qid.get(q["id"]) or sols_by_qnum.get(str(q["question_number"]))
                    if not sol_item:
                        failed_qids.append(q["id"])
                        continue
                    _save_solution_and_rubric(sb, bank["id"], q, sol_item, teacher_id, "ai_generated")
                    completed_qids.add(q["id"])

                job_state["completed_questions"] = len(completed_qids)
                job_state["sections_progress"] = _build_sections_progress(existing_secs, existing_qs, completed_qids)
                _update_job_state(sb, qf_id, qf_meta, job_state)
            except Exception as batch_exc:
                logger.warning("Batch generation failed for exam %s: %s", exam_id, batch_exc)
                failed_qids.extend([q["id"] for q in batch])

        if failed_qids:
            job_state["status"] = "PARTIAL_FAILED"
            job_state["failed_question_ids"] = failed_qids
            job_state["stage"] = f"Saved {len(completed_qids)}/{len(existing_qs)} questions"
            job_state["user_message"] = "Answer generation is temporarily unavailable. Your progress has been saved."
        else:
            job_state["status"] = "COMPLETED"
            job_state["failed_question_ids"] = []
            job_state["stage"] = f"Completed {len(completed_qids)}/{len(existing_qs)} questions"
            job_state["user_message"] = None

        _update_job_state(sb, qf_id, qf_meta, job_state)

    except Exception as exc:
        logger.exception("Answer bank generation job failed for exam %s", exam_id)
        job_state["status"] = "PARTIAL_FAILED" if job_state.get("completed_questions", 0) > 0 else "FAILED"
        job_state["stage"] = "Generation paused"
        job_state["user_message"] = "Answer generation is temporarily unavailable. Your progress has been saved."
        _update_job_state(sb, qf_id, qf_meta, job_state)
    finally:
        _release_job(exam_id)


async def process_uploaded_answer_bank_file(
    exam_id: str,
    teacher_id: str,
    file_bytes: bytes,
    mime_type: str,
    file_name: str,
    settings: Optional[Settings] = None,
) -> Dict[str, Any]:
    """
    Option 2: Save teacher-uploaded answer bank to Supabase Storage, perform OCR/text extraction,
    map answers to existing questions (or create questions if none exist yet), and preserve teacher answers.
    """
    cfg = settings or get_settings()
    sb = get_supabase_admin()
    exam = (
        sb.table("examinations")
        .select("*, subjects(name)")
        .eq("id", exam_id)
        .eq("teacher_id", teacher_id)
        .single()
        .execute()
        .data
    )
    subject_name = (exam.get("subjects") or {}).get("name", "Physics")
    class_level = exam.get("class_level", "Class 12")

    storage_path = f"{teacher_id}/{exam_id}/{file_name}"
    sb.storage.from_("answer-banks").upload(storage_path, file_bytes, {"content-type": mime_type, "upsert": "true"})

    bank = first_or_none(sb.table("answer_banks").select("*").eq("examination_id", exam_id))
    if not bank:
        bank = (
            sb.table("answer_banks")
            .insert(
                {
                    "examination_id": exam_id,
                    "title": f"{exam['title']} Answer Bank",
                    "created_by": teacher_id,
                    "status": "DRAFT",
                }
            )
            .execute()
            .data[0]
        )

    existing_qs = (
        sb.table("questions")
        .select("*")
        .eq("examination_id", exam_id)
        .order("display_order")
        .execute()
        .data
        or []
    )
    existing_sols = (
        sb.table("answer_solutions")
        .select("question_id, answer_source")
        .eq("answer_bank_id", bank["id"])
        .execute()
        .data
        or []
    )
    manual_qids = {s["question_id"] for s in existing_sols if s.get("answer_source") == "manual"}

    ai = get_ai_service(cfg)
    extracted_answers: List[Dict[str, Any]] = []

    if mime_type == "application/pdf" or file_name.lower().endswith(".pdf"):
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        total_pages = len(doc)
        for start in range(0, total_pages, 4):
            end = min(total_pages, start + 4)
            chunk_doc = fitz.open()
            chunk_doc.insert_pdf(doc, from_page=start, to_page=end - 1)
            chunk_bytes = chunk_doc.tobytes()
            chunk_doc.close()
            res, _ = await ai.extract_answer_bank_from_file(
                file_bytes=chunk_bytes,
                mime_type="application/pdf",
                subject_name=subject_name,
                class_level=class_level,
                existing_questions=[
                    {"id": q["id"], "question_number": q["question_number"], "maximum_marks": q["maximum_marks"]}
                    for q in existing_qs
                ],
            )
            extracted_answers.extend(res.get("answers") or [])
        doc.close()
    else:
        res, _ = await ai.extract_answer_bank_from_file(
            file_bytes=file_bytes,
            mime_type=mime_type,
            subject_name=subject_name,
            class_level=class_level,
            existing_questions=[
                {"id": q["id"], "question_number": q["question_number"], "maximum_marks": q["maximum_marks"]}
                for q in existing_qs
            ],
        )
        extracted_answers.extend(res.get("answers") or [])

    q_by_id = {q["id"]: q for q in existing_qs}
    q_by_num = {str(q["question_number"]).strip(): q for q in existing_qs}
    saved_count = 0

    for item in extracted_answers:
        qnum = str(item.get("question_number") or "").strip()
        target_q = q_by_id.get(item.get("question_id") or "") or q_by_num.get(qnum)
        if not target_q:
            target_q = (
                sb.table("questions")
                .insert(
                    {
                        "examination_id": exam_id,
                        "question_number": qnum or str(len(existing_qs) + 1),
                        "question_text": item.get("question_text_if_missing") or f"Question {qnum}",
                        "maximum_marks": float(item.get("maximum_marks") or 1),
                        "display_order": len(existing_qs) + 1,
                    }
                )
                .execute()
                .data[0]
            )
            existing_qs.append(target_q)
            q_by_id[target_q["id"]] = target_q
            q_by_num[str(target_q["question_number"])] = target_q

        if target_q["id"] in manual_qids:
            continue

        sol = _save_solution_and_rubric(sb, bank["id"], target_q, item, teacher_id, "teacher_upload")
        sb.table("answer_solutions").update({"source_file_path": storage_path}).eq("id", sol["id"]).execute()
        saved_count += 1

    return {
        "answer_bank": bank,
        "storage_path": storage_path,
        "file_name": file_name,
        "extracted_count": saved_count,
        "total_questions": len(existing_qs),
    }
