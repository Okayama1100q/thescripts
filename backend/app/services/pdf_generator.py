from __future__ import annotations

from typing import Any, Dict, List
import fitz  # PyMuPDF


def generate_evaluated_pdf(
    page_images: List[bytes],
    annotations: List[Dict[str, Any]],
    question_evaluations: List[Dict[str, Any]],
    exam_title: str,
    student_name: str,
    total_marks: float,
    maximum_marks: float,
) -> bytes:
    """
    Generate a downloadable evaluated PDF from the original answer sheet pages,
    overlaying teacher/AI correction ticks, crosses, comments, and a summary header.
    """
    doc = fitz.open()

    for idx, img_bytes in enumerate(page_images, start=1):
        img_doc = fitz.open(stream=img_bytes, filetype="png")
        rect = img_doc[0].rect
        page = doc.new_page(width=rect.width, height=rect.height)
        page.insert_image(rect, stream=img_bytes)

        # Header stamp on page 1
        if idx == 1:
            banner = fitz.Rect(24, 18, rect.width - 24, 58)
            page.draw_rect(banner, color=(0.19, 0.36, 0.96), fill=(0.97, 0.97, 0.96), width=1.2)
            page.insert_text(
                (36, 42),
                f"Scripts Evaluated Booklet  |  {exam_title}  |  {student_name}  |  Score: {total_marks}/{maximum_marks}",
                fontsize=11,
                color=(0.09, 0.09, 0.09),
            )

        # Overlay page annotations
        for ann in annotations:
            if ann.get("page_number") != idx:
                continue
            coords = ann.get("coordinates") or {}
            x = float(coords.get("x", 0.5)) * rect.width
            y = float(coords.get("y", 0.5)) * rect.height
            atype = ann.get("annotation_type")

            if atype == "tick":
                page.draw_polyline(
                    [(x - 8, y), (x - 2, y + 7), (x + 12, y - 10)],
                    color=(0.09, 0.53, 0.36),
                    width=2.5,
                )
            elif atype == "cross":
                page.draw_line((x - 8, y - 8), (x + 8, y + 8), color=(0.86, 0.27, 0.27), width=2.5)
                page.draw_line((x - 8, y + 8), (x + 8, y - 8), color=(0.86, 0.27, 0.27), width=2.5)
            elif atype in ("comment", "mark_badge") and ann.get("text_content"):
                box = fitz.Rect(x, y, min(x + 220, rect.width - 20), min(y + 28, rect.height - 20))
                page.draw_rect(box, color=(0.19, 0.36, 0.96), fill=(1, 1, 1), width=1)
                page.insert_text((x + 6, y + 17), str(ann["text_content"])[:60], fontsize=9, color=(0.09, 0.09, 0.09))

        img_doc.close()

    # Append a clean final marks summary page
    summary = doc.new_page(width=595, height=842)
    summary.insert_text((48, 56), "Scripts — Step-wise Evaluation Summary", fontsize=16, color=(0.09, 0.09, 0.09))
    summary.insert_text((48, 80), f"Examination: {exam_title}", fontsize=11, color=(0.45, 0.45, 0.45))
    summary.insert_text((48, 98), f"Student: {student_name}   |   Final Score: {total_marks} / {maximum_marks}", fontsize=11, color=(0.09, 0.09, 0.09))

    y_pos = 135
    for qe in question_evaluations:
        if y_pos > 780:
            summary = doc.new_page(width=595, height=842)
            y_pos = 56
        q_num = qe.get("question_number", "?")
        awarded = qe.get("final_awarded_marks", 0)
        qmax = qe.get("maximum_marks", 0)
        feedback = (qe.get("teacher_comments") or qe.get("ai_feedback") or "")[:95]
        summary.insert_text((48, y_pos), f"Q{q_num}: {awarded} / {qmax} marks", fontsize=11, color=(0.09, 0.09, 0.09))
        y_pos += 16
        if feedback:
            summary.insert_text((60, y_pos), feedback, fontsize=9, color=(0.45, 0.45, 0.45))
            y_pos += 18
        else:
            y_pos += 8

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
