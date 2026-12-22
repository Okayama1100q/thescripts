from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

logger = logging.getLogger(__name__)

_OCR_INSTANCE: Optional[RapidOCR] = None


def get_local_ocr() -> RapidOCR:
    global _OCR_INSTANCE
    if _OCR_INSTANCE is None:
        _OCR_INSTANCE = RapidOCR()
    return _OCR_INSTANCE


HEADER_FOOTER_PATTERNS = [
    r"global\s*schools?\s*group",
    r"global\s*indian\s*international",
    r"examination\s*question\s*paper",
    r"dept\.?\s*of\s*academics",
    r"giis\s*document",
    r"effective\s*date",
    r"confidential\s*\|",
    r"copyright\s*©?",
    r"\[end\s*of\s*question\s*paper\]",
]


def _is_header_or_footer_text(text: str) -> bool:
    low = text.lower().strip()
    if not low:
        return True
    return any(re.search(pat, low) for pat in HEADER_FOOTER_PATTERNS)


def _deskew_image(img: np.ndarray) -> np.ndarray:
    """Deskew scanned page using dominant near-horizontal line angles."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=140, minLineLength=img.shape[1] // 5, maxLineGap=25)
    if lines is None:
        return img
    angles = []
    for line in lines:
        x1, y1, x2, y2 = line[0]
        if abs(x2 - x1) > abs(y2 - y1):
            angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            if -8.0 <= angle <= 8.0:
                angles.append(angle)
    if not angles:
        return img
    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.15:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), median_angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def _enhance_for_ocr(img: np.ndarray) -> np.ndarray:
    """Reduce shadows and enhance contrast for crisp local OCR."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    cl = clahe.apply(l_ch)
    merged = cv2.merge((cl, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _cluster_positions(positions: List[int], tol: int = 20) -> List[int]:
    if not positions:
        return []
    positions = sorted(positions)
    clusters: List[List[int]] = [[positions[0]]]
    for p in positions[1:]:
        if p - clusters[-1][-1] <= tol:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    return [int(np.mean(c)) for c in clusters]


def _detect_table_grid(img: np.ndarray) -> Tuple[List[int], List[int]]:
    """
    Detect 3-column bordered table structure (x_bounds, y_rows) using OpenCV morphology.
    Handles slightly curved/tilted TurboScan lines by dilating line masks before projection.
    """
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    thresh = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 17, -3)

    # Vertical lines (dilate horizontally by 5px so slightly tilted vertical dividers align)
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(18, h // 22)))
    v_lines = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, v_kernel)
    v_lines_dil = cv2.dilate(v_lines, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 1)))
    v_proj = np.sum(v_lines_dil > 0, axis=0)
    v_candidates = np.where(v_proj > h * 0.18)[0].tolist()
    v_xs = _cluster_positions(v_candidates, tol=int(w * 0.025))

    x_left = next((x for x in v_xs if 0.02 * w <= x <= 0.12 * w), int(0.06 * w))
    x_col1 = next((x for x in v_xs if 0.09 * w <= x <= 0.22 * w and x > x_left + 25), int(0.14 * w))
    x_right = next((x for x in reversed(v_xs) if 0.84 * w <= x <= 0.98 * w), int(0.94 * w))
    x_col2 = next((x for x in reversed(v_xs) if 0.78 * w <= x <= 0.92 * w and x < x_right - 25), int(0.87 * w))

    # Horizontal lines (dilate vertically by 7px so slightly curved/tilted row lines project strongly)
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, w // 16), 1))
    h_lines = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, h_kernel)
    h_lines_dil = cv2.dilate(h_lines, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 9)))
    table_h_slice = h_lines_dil[:, x_left:x_right]
    h_proj = np.sum(table_h_slice > 0, axis=1)
    table_w = max(1, x_right - x_left)
    h_candidates = np.where(h_proj > table_w * 0.38)[0].tolist()
    y_rows = _cluster_positions(h_candidates, tol=22)

    y_rows = [y for y in y_rows if 0.05 * h <= y <= 0.92 * h]
    return [x_left, x_col1, x_col2, x_right], y_rows


def _pad_white(crop: np.ndarray, pad: int = 18) -> np.ndarray:
    """Add white border around small crops so RapidOCR DBNet detects edge characters reliably."""
    return cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))


def _run_ocr_on_crop(ocr: RapidOCR, crop: np.ndarray, upscale_small: bool = False) -> Tuple[str, List[Dict[str, Any]], float]:
    """Run RapidOCR on a padded image crop and return sorted text, boxes, and mean confidence."""
    if crop.size == 0 or crop.shape[0] < 8 or crop.shape[1] < 8:
        return "", [], 1.0

    work = crop
    scale = 1.0
    if upscale_small and crop.shape[1] < 220:
        scale = 2.0
        work = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    pad = 18
    padded = _pad_white(work, pad=pad)
    result, _ = ocr(padded)
    if not result:
        return "", [], 1.0

    items = []
    for box, text, conf in result:
        xs = [max(0, (pt[0] - pad) / scale) for pt in box]
        ys = [max(0, (pt[1] - pad) / scale) for pt in box]
        items.append(
            {
                "x1": int(min(xs)),
                "y1": int(min(ys)),
                "x2": int(max(xs)),
                "y2": int(max(ys)),
                "text": str(text).strip(),
                "conf": float(conf),
            }
        )
    items.sort(key=lambda it: (it["y1"] // 16, it["x1"]))
    lines: List[str] = []
    current_band: Optional[int] = None
    band_texts: List[str] = []
    for it in items:
        band = it["y1"] // 16
        if current_band is None or abs(band - current_band) <= 1:
            band_texts.append(it["text"])
            current_band = band if current_band is None else current_band
        else:
            lines.append(" ".join(band_texts))
            band_texts = [it["text"]]
            current_band = band
    if band_texts:
        lines.append(" ".join(band_texts))

    joined = "\n".join(lines).strip()
    avg_conf = float(np.mean([it["conf"] for it in items])) if items else 1.0
    return joined, items, round(avg_conf, 3)


def _parse_question_number(text: str, expected_next: Optional[int] = None) -> Optional[str]:
    cleaned = text.strip().replace(" ", "")
    m = re.search(r"[\[\(]?(\d{1,2})[\]\)\.]?", cleaned)
    if not m:
        return None
    num = int(m.group(1))
    # Handle common OCR truncation on 2-digit numbers like [14] -> 4 when expected_next is 14
    if expected_next is not None and expected_next >= 10 and num == expected_next % 10 and str(expected_next).startswith("1"):
        return str(expected_next)
    if 1 <= num <= 60:
        return str(num)
    return None


def _parse_marks(text: str) -> Optional[float]:
    cleaned = text.strip().replace(" ", "")
    m = re.search(r"[\[\(]?(\d+(?:\.\d+)?)[\]\)]?", cleaned)
    if m:
        val = float(m.group(1))
        if 0.5 <= val <= 20.0:
            return val
    return None


def _detect_diagrams_in_cell(
    cell_img: np.ndarray,
    ocr_boxes: List[Dict[str, Any]],
) -> List[bytes]:
    """
    Detect embedded diagrams/graphs inside the centre question column by masking out
    OCR text boxes and finding large non-text connected graphical regions.
    """
    h, w = cell_img.shape[:2]
    if h < 60 or w < 60:
        return []

    gray = cv2.cvtColor(cell_img, cv2.COLOR_BGR2GRAY)
    binary = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -5)
    binary[:4, :] = 0
    binary[-4:, :] = 0
    binary[:, :4] = 0
    binary[:, -4:] = 0

    for b in ocr_boxes:
        x1 = max(0, b["x1"] - 6)
        y1 = max(0, b["y1"] - 6)
        x2 = min(w, b["x2"] + 6)
        y2 = min(h, b["y2"] + 6)
        binary[y1:y2, x1:x2] = 0

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (22, 18))
    grouped = cv2.dilate(binary, kernel, iterations=2)
    contours, _ = cv2.findContours(grouped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    diagrams: List[bytes] = []
    boxes: List[Tuple[int, int, int, int]] = []
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        if cw >= 100 and ch >= 80 and (cw * ch) >= 12000:
            ink = np.sum(binary[y : y + ch, x : x + cw] > 0)
            if ink > 1200:
                pad = 12
                boxes.append((max(0, x - pad), max(0, y - pad), min(w, x + cw + pad), min(h, y + ch + pad)))

    boxes.sort(key=lambda b: b[1])
    for x1, y1, x2, y2 in boxes:
        crop = cell_img[y1:y2, x1:x2]
        ok, enc = cv2.imencode(".png", crop)
        if ok:
            diagrams.append(enc.tobytes())
    return diagrams


def _classify_question(text: str, has_diagrams: bool, has_or: bool, marks: float) -> str:
    low = text.lower()
    if has_or:
        return "internal_choice"
    if "assertion" in low and "reason" in low:
        return "assertion_reasoning"
    if "attempt either" in low or ("[a]" in low and "[b]" in low and "[c]" in low and marks >= 4):
        return "case_study"
    if re.search(r"\[a\].*\[b\].*\[c\].*\[d\]", low, re.DOTALL) and marks <= 1.5:
        return "mcq"
    if "graph" in low:
        return "graph_based"
    if has_diagrams or "figure" in low or "diagram" in low:
        return "diagram_based"
    if "derive" in low or "obtain an expression" in low or "prove" in low:
        return "derivation"
    if marks >= 5:
        return "long_answer"
    if any(k in low for k in ("calculate", "determine", "find the", "speed", "ratio", "velocity", "heat")):
        return "numerical"
    return "short_answer"


def _split_internal_choice(text: str) -> Tuple[bool, List[str]]:
    parts = re.split(r"\n\s*\[?OR\]?\s*\n|\s+\[OR\]\s+", text, flags=re.IGNORECASE)
    if len(parts) >= 2:
        return True, [p.strip() for p in parts if p.strip()]
    return False, []


def _encode_png(img: np.ndarray) -> bytes:
    ok, enc = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("Failed to encode PNG.")
    return enc.tobytes()


def _stitch_vertical_images(img1_bytes: bytes, img2_bytes: bytes) -> bytes:
    im1 = Image.open(io.BytesIO(img1_bytes)).convert("RGB")
    im2 = Image.open(io.BytesIO(img2_bytes)).convert("RGB")
    w = max(im1.width, im2.width)
    out = Image.new("RGB", (w, im1.height + im2.height), (255, 255, 255))
    out.paste(im1, (0, 0))
    out.paste(im2, (0, im1.height))
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


@dataclass
class ExtractedQuestionItem:
    question_number: str
    section_code: str
    question_text: str
    question_type: str
    maximum_marks: float
    source_pages: List[int] = field(default_factory=list)
    has_internal_choice: bool = False
    alternatives: List[str] = field(default_factory=list)
    question_image_bytes: Optional[bytes] = None
    diagram_images_bytes: List[bytes] = field(default_factory=list)
    ocr_confidence: float = 1.0
    needs_review: bool = False
    bounding_box: Dict[str, Any] = field(default_factory=dict)


def extract_scanned_question_paper(
    pdf_bytes: bytes,
    dpi: int = 200,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """
    Layout-aware local OCR extraction engine for scanned & digital question papers.
    Uses PyMuPDF + OpenCV table detection + RapidOCR + diagram region cropping.
    Works 100% offline without Gemini or external paid APIs.
    """
    ocr = get_local_ocr()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    extracted_questions: List[ExtractedQuestionItem] = []
    sections_found: List[Dict[str, str]] = []
    general_instructions: List[str] = []
    page_images_bytes: List[bytes] = []

    current_section = "A"
    total_diagrams = 0
    section_default_marks: Dict[str, float] = {}

    for page_idx in range(total_pages):
        page_num = page_idx + 1
        page = doc[page_idx]

        zoom = dpi / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        raw_np = cv2.imdecode(np.frombuffer(pix.tobytes("png"), np.uint8), cv2.IMREAD_COLOR)
        deskewed = _deskew_image(raw_np)
        enhanced = _enhance_for_ocr(deskewed)
        page_images_bytes.append(_encode_png(deskewed))

        [x_left, x_col1, x_col2, x_right], y_rows = _detect_table_grid(enhanced)

        if len(y_rows) >= 2:
            for r_idx in range(len(y_rows) - 1):
                y1, y2 = y_rows[r_idx], y_rows[r_idx + 1]
                if y2 - y1 < 14:
                    continue

                left_crop = enhanced[y1:y2, max(0, x_left - 4) : min(enhanced.shape[1], x_col1 + 12)]
                center_crop = enhanced[y1:y2, max(0, x_col1 - 2) : min(enhanced.shape[1], x_col2 + 2)]
                right_crop = enhanced[y1:y2, max(0, x_col2 - 8) : min(enhanced.shape[1], x_right + 4)]
                full_row_crop = deskewed[y1:y2, x_left:x_right]

                q_raw, _, q_conf = _run_ocr_on_crop(ocr, left_crop, upscale_small=True)
                m_raw, _, _ = _run_ocr_on_crop(ocr, right_crop, upscale_small=True)
                c_text, c_boxes, c_conf = _run_ocr_on_crop(ocr, center_crop, upscale_small=False)

                if not c_text or _is_header_or_footer_text(c_text):
                    continue

                # 1. Section header row (check BEFORE question parsing)
                sec_match = re.match(r"^\s*SECTION\s+([A-E])\b", c_text.strip(), re.IGNORECASE)
                if sec_match:
                    current_section = sec_match.group(1).upper()
                    if not any(s["section_code"] == current_section for s in sections_found):
                        sections_found.append({"section_code": current_section, "title": f"Section {current_section}"})
                    continue

                expected_next = int(extracted_questions[-1].question_number) + 1 if extracted_questions else 1
                q_num = _parse_question_number(q_raw, expected_next=expected_next)
                marks = _parse_marks(m_raw)

                # If left column missed q_num, check if center text starts with e.g. "20] ..."
                if q_num is None:
                    cm = re.match(r"^\s*\[?(\d{1,2})\]\s+", c_text)
                    if cm and 1 <= int(cm.group(1)) <= 60:
                        q_num = cm.group(1)
                        c_text = c_text[cm.end() :].strip()

                # A row with explicit marks in the right column is a new question even if left OCR missed the number
                if q_num is None and marks is not None:
                    q_num = str(expected_next)

                # Enforce monotonic sequence if OCR misread e.g. 7->2 or 9->6 or 20->12
                if q_num is not None and extracted_questions:
                    prev_int = int(extracted_questions[-1].question_number)
                    if int(q_num) <= prev_int and marks is not None:
                        q_num = str(prev_int + 1)

                # 2. Assertion-Reason instruction banner
                if q_num is None and marks is None:
                    low_c = c_text.lower()
                    is_ar_banner = (
                        ("following questions" in low_c and "assertion" in low_c)
                        or ("[c] a is true" in low_c and "[d] a is false" in low_c)
                    )
                    if is_ar_banner:
                        general_instructions.append(c_text)
                        continue

                diag_imgs = _detect_diagrams_in_cell(deskewed[y1:y2, x_col1:x_col2], c_boxes)
                total_diagrams += len(diag_imgs)
                row_png = _encode_png(full_row_crop)

                if q_num is not None:
                    if extracted_questions and extracted_questions[-1].question_number == q_num:
                        extracted_questions[-1].question_text += "\n" + c_text
                        if page_num not in extracted_questions[-1].source_pages:
                            extracted_questions[-1].source_pages.append(page_num)
                        extracted_questions[-1].diagram_images_bytes.extend(diag_imgs)
                        if extracted_questions[-1].question_image_bytes:
                            extracted_questions[-1].question_image_bytes = _stitch_vertical_images(
                                extracted_questions[-1].question_image_bytes, row_png
                            )
                        continue

                    if not any(s["section_code"] == current_section for s in sections_found):
                        sections_found.append({"section_code": current_section, "title": f"Section {current_section}"})

                    if marks is not None:
                        section_default_marks[current_section] = marks
                    q_marks = marks if marks is not None else section_default_marks.get(current_section, 1.0)
                    has_or, alts = _split_internal_choice(c_text)
                    q_type = _classify_question(c_text, bool(diag_imgs), has_or, q_marks)
                    mean_conf = round(min(q_conf, c_conf), 3)

                    extracted_questions.append(
                        ExtractedQuestionItem(
                            question_number=q_num,
                            section_code=current_section,
                            question_text=c_text,
                            question_type=q_type,
                            maximum_marks=q_marks,
                            source_pages=[page_num],
                            has_internal_choice=has_or,
                            alternatives=alts,
                            question_image_bytes=row_png,
                            diagram_images_bytes=diag_imgs,
                            ocr_confidence=mean_conf,
                            needs_review=(marks is None or mean_conf < 0.72),
                            bounding_box={"page": page_num, "y1": y1, "y2": y2, "x1": x_left, "x2": x_right},
                        )
                    )
                else:
                    if extracted_questions:
                        prev = extracted_questions[-1]
                        prev.question_text += "\n" + c_text
                        if page_num not in prev.source_pages:
                            prev.source_pages.append(page_num)
                        prev.diagram_images_bytes.extend(diag_imgs)
                        if prev.question_image_bytes:
                            prev.question_image_bytes = _stitch_vertical_images(prev.question_image_bytes, row_png)
                        has_or, alts = _split_internal_choice(prev.question_text)
                        if has_or:
                            prev.has_internal_choice = True
                            prev.alternatives = alts
                            prev.question_type = "internal_choice"

        if progress_callback:
            progress_callback(
                {
                    "current_page": page_num,
                    "total_pages": total_pages,
                    "questions_detected": len(extracted_questions),
                    "diagrams_extracted": total_diagrams,
                    "stage": f"Processing page {page_num} of {total_pages}",
                }
            )

    doc.close()

    section_totals: Dict[str, float] = {}
    for q in extracted_questions:
        section_totals[q.section_code] = round(section_totals.get(q.section_code, 0.0) + q.maximum_marks, 2)

    calculated_marks = round(sum(q.maximum_marks for q in extracted_questions), 2)

    return {
        "total_pages": total_pages,
        "sections": sections_found,
        "section_totals": section_totals,
        "calculated_marks": calculated_marks,
        "total_diagrams": total_diagrams,
        "general_instructions": "\n\n".join(general_instructions),
        "questions": extracted_questions,
        "page_images_bytes": page_images_bytes,
    }
