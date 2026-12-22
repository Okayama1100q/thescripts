"""Generate synthetic CBSE Class 12 Mathematics question paper PDF and sample handwritten-style answer booklet."""
from pathlib import Path
import fitz
from PIL import Image, ImageDraw

OUT_DIR = Path(__file__).parent


def generate():
    # 1. Sample Question Paper PDF
    qp = fitz.open()
    page = qp.new_page(width=595, height=842)
    page.insert_text((48, 56), "CBSE CLASS XII — MATHEMATICS (041) — SAMPLE EXAMINATION", fontsize=14)
    page.insert_text((48, 80), "Time: 90 Minutes   |   Maximum Marks: 40   |   Pass Marks: 14", fontsize=10)
    page.insert_text((48, 120), "Section A — Integral Calculus", fontsize=12)
    page.insert_text((48, 146), "Q1. Evaluate: Integral of x * e^x dx.  [5 Marks]", fontsize=11)
    page.insert_text((48, 172), "Q2. Find the derivative of sin(x^2 + 1) with respect to x.  [3 Marks]", fontsize=11)
    qp.save(OUT_DIR / "sample_cbse_math_question_paper.pdf")
    qp.close()

    # 2. Sample Handwritten-style Answer Booklet Page (PNG)
    img = Image.new("RGB", (800, 1100), (249, 248, 244))
    draw = ImageDraw.Draw(img)
    lines = [
        "Student: Aarav Verma   |   Roll No: 12A-07",
        "--------------------------------------------------",
        "Ans 1.",
        "Let I = integral x * e^x dx",
        "Using integration by parts: u = x, dv = e^x dx",
        "Then du = dx, v = e^x",
        "I = x * e^x - integral(e^x dx)",
        "I = x * e^x - e^x + C",
        "",
        "Ans 2.",
        "Let y = sin(x^2 + 1)",
        "dy/dx = cos(x^2 + 1) * 2x = 2x cos(x^2 + 1)",
    ]
    y = 60
    for line in lines:
        draw.text((55, y), line, fill=(28, 42, 92))
        y += 38
    img.save(OUT_DIR / "sample_handwritten_answer_page1.png")
    print("Generated synthetic samples in", OUT_DIR)


if __name__ == "__main__":
    generate()
