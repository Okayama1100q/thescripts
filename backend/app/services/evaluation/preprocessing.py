from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image


@dataclass
class ProcessedPage:
    page_number: int
    image_bytes: bytes
    mime_type: str
    sha256_hash: str
    blur_score: float
    brightness: float
    is_blurry: bool
    is_unreadable: bool
    width: int
    height: int
    quality_metrics: Dict[str, Any]


def extract_pdf_pages_as_images(pdf_bytes: bytes, dpi: int = 200) -> List[bytes]:
    """Extract individual pages from a PDF as PNG bytes without modifying the original PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages: List[bytes] = []
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    for page in doc:
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        pages.append(pix.tobytes("png"))
    doc.close()
    return pages


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _perspective_correct_page(image: np.ndarray) -> Tuple[np.ndarray, bool]:
    """Attempt automatic document boundary detection & perspective warp."""
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 50, 150)

    contours, _ = cv2.findContours(edged, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for c in contours:
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4 and cv2.contourArea(approx) > 0.35 * (w * h):
            pts = _order_quad_points(approx.reshape(4, 2).astype("float32"))
            (tl, tr, br, bl) = pts
            max_w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
            max_h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
            if max_w > 200 and max_h > 200:
                dst = np.array([[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]], dtype="float32")
                M = cv2.getPerspectiveTransform(pts, dst)
                warped = cv2.warpPerspective(image, M, (max_w, max_h))
                return warped, True
    return image, False


def _reduce_shadows_and_enhance(image: np.ndarray) -> np.ndarray:
    """Reduce uneven lighting/shadows and enhance ink contrast while preserving readability."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)

    # Estimate background illumination via morphological closing / median blur
    bg = cv2.medianBlur(l_channel, 51)
    diff = 255 - cv2.absdiff(l_channel, bg)
    norm = cv2.normalize(diff, None, alpha=0, beta=255, norm_type=cv2.NORM_MINMAX)

    # Blend normalized lightness with CLAHE for natural paper look
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced_l = clahe.apply(l_channel)
    blended_l = cv2.addWeighted(enhanced_l, 0.65, norm, 0.35, 0)

    merged = cv2.merge((blended_l, a_channel, b_channel))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def preprocess_page_image(raw_bytes: bytes, page_number: int, rotation_degrees: int = 0) -> ProcessedPage:
    """Preprocess an answer page image: rotate, perspective-correct, reduce shadows, and compute quality metrics."""
    arr = np.frombuffer(raw_bytes, np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        # Fallback via PIL
        pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        image = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    if rotation_degrees % 360 == 90:
        image = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    elif rotation_degrees % 360 == 180:
        image = cv2.rotate(image, cv2.ROTATE_180)
    elif rotation_degrees % 360 == 270:
        image = cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)

    corrected, perspective_applied = _perspective_correct_page(image)
    enhanced = _reduce_shadows_and_enhance(corrected)

    gray = cv2.cvtColor(enhanced, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    is_blurry = blur_score < 45.0
    is_unreadable = blur_score < 15.0 or brightness < 25.0 or brightness > 252.0

    success, encoded = cv2.imencode(".png", enhanced)
    if not success:
        raise RuntimeError(f"Failed to encode preprocessed page {page_number}.")

    out_bytes = encoded.tobytes()
    sha256_hash = hashlib.sha256(out_bytes).hexdigest()
    h, w = enhanced.shape[:2]

    return ProcessedPage(
        page_number=page_number,
        image_bytes=out_bytes,
        mime_type="image/png",
        sha256_hash=sha256_hash,
        blur_score=round(blur_score, 2),
        brightness=round(brightness, 2),
        is_blurry=is_blurry,
        is_unreadable=is_unreadable,
        width=w,
        height=h,
        quality_metrics={
            "blur_score": round(blur_score, 2),
            "brightness": round(brightness, 2),
            "perspective_corrected": perspective_applied,
            "is_blurry": is_blurry,
            "is_unreadable": is_unreadable,
        },
    )


def detect_duplicate_pages(pages: List[ProcessedPage]) -> List[int]:
    """Return 1-indexed page numbers that appear to be exact or near-exact duplicates of an earlier page."""
    seen_hashes: set[str] = set()
    duplicates: List[int] = []
    for p in pages:
        if p.sha256_hash in seen_hashes:
            duplicates.append(p.page_number)
        else:
            seen_hashes.add(p.sha256_hash)
    return duplicates
