"""Professional DOCX/PDF export helpers for KampusKit resume drafts."""
from __future__ import annotations

import re
import unicodedata
from io import BytesIO
from typing import List, Tuple


def _plain_inline(text: str) -> str:
    value = str(text or "").strip()
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", value)
    value = value.replace(r"\*", "*")
    value = re.sub(r"\*\*(.*?)\*\*", r"\1", value)
    value = re.sub(r"(?<!\*)\*(?!\*)", "", value)
    value = value.replace("`", "")
    return re.sub(r"\s+", " ", value).strip()


def _parse_resume(markdown: str) -> List[Tuple[str, str]]:
    """Convert common resume Markdown into typed blocks and remove duplicate lines."""
    blocks: List[Tuple[str, str]] = []
    seen = set()
    for raw_line in str(markdown or "").replace("\r", "").split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("```") or line in {"---", "***", "___"}:
            continue
        if re.match(r"^\*{1,2}\s*#{1,3}\s*.+?\s*\*{1,2}$", line):
            line = re.sub(r"^\*{1,2}\s*(#{1,3})\s*(.+?)\s*\*{1,2}$", r"\1 \2", line)
        line = line.replace(r"\*", "*")
        line = re.sub(r"^\*{4}(.+?)\*{4}$", r"**\1**", line)
        if re.match(r"^(?:[-*]\s*)?(?:n/?a|none|not provided|no records(?: available)?)(?:\s*[-:].*)?$", line, re.I):
            continue

        match = re.match(r"^(#{1,3})\s+(.+?)\s*$", line)
        if match:
            level = len(match.group(1))
            kind = "title" if level == 1 and not any(k == "title" for k, _ in blocks) else "heading"
            content = _plain_inline(match.group(2))
        elif re.match(r"^(?:[-*]|\d+[.)])\s+", line):
            kind = "bullet"
            content = _plain_inline(re.sub(r"^(?:[-*]|\d+[.)])\s+", "", line))
        else:
            kind = "paragraph"
            content = _plain_inline(line)

        if not content:
            continue
        norm = re.sub(r"[^a-z0-9]+", "", content.casefold())
        if norm in seen:
            continue
        seen.add(norm)
        blocks.append((kind, content))

    # Drop empty section headings after removing N/A and duplicate details.
    cleaned: List[Tuple[str, str]] = []
    for i, block in enumerate(blocks):
        kind, content = block
        if kind == "heading":
            j = i + 1
            while j < len(blocks) and blocks[j][0] == "paragraph" and not blocks[j][1].strip():
                j += 1
            if j >= len(blocks) or blocks[j][0] == "heading":
                continue
        cleaned.append(block)
    return cleaned


def build_resume_docx(markdown: str) -> bytes:
    """Create a real Word .docx file from a resume Markdown draft."""
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Inches, Pt, RGBColor
    except ImportError as exc:  # pragma: no cover - environment-specific
        raise RuntimeError("Word export requires python-docx. Run: pip install python-docx") from exc

    blocks = _parse_resume(markdown)
    if not blocks:
        raise ValueError("The resume is empty. Generate a resume before downloading it.")

    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.68)
    section.right_margin = Inches(0.68)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor(40, 48, 58)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.05

    first_heading_seen = False
    before_first_section = True
    for kind, content in blocks:
        if kind == "title":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(3)
            run = p.add_run(content)
            run.bold = True
            run.font.name = "Calibri"
            run.font.size = Pt(21)
            run.font.color.rgb = RGBColor(24, 57, 92)
            first_heading_seen = True
            continue
        if kind == "heading":
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_before = Pt(9)
            p.paragraph_format.space_after = Pt(3)
            run = p.add_run(content.upper())
            run.bold = True
            run.font.name = "Calibri"
            run.font.size = Pt(10.5)
            run.font.color.rgb = RGBColor(24, 57, 92)
            before_first_section = False
            continue
        if kind == "bullet":
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.left_indent = Inches(0.22)
            p.paragraph_format.first_line_indent = Inches(-0.12)
            p.paragraph_format.space_after = Pt(2)
        else:
            p = doc.add_paragraph()
            if before_first_section and first_heading_seen:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(5)
                for run in p.runs:
                    run.font.size = Pt(8.5)

        # Preserve bold Markdown spans in Word runs without putting literal asterisks in the file.
        segments = re.split(r"(\*\*.+?\*\*)", content)
        for segment in segments:
            if not segment:
                continue
            bold = segment.startswith("**") and segment.endswith("**") and len(segment) >= 4
            run_text = segment[2:-2] if bold else segment
            run = p.add_run(run_text)
            run.bold = bold
            run.font.name = "Calibri"
            if before_first_section and first_heading_seen and kind == "paragraph":
                run.font.size = Pt(8.5)

    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def _pdf_inline(text: str) -> str:
    from xml.sax.saxutils import escape

    value = str(text or "")
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", value)
    # Support minimal bold markup accepted by ReportLab Paragraph.
    parts = re.split(r"(\*\*.+?\*\*)", value)
    rendered = []
    for part in parts:
        if part.startswith("**") and part.endswith("**") and len(part) >= 4:
            rendered.append("<b>" + escape(part[2:-2]) + "</b>")
        else:
            rendered.append(escape(part.replace(r"\*", "*").replace("`", "")))
    return "".join(rendered)


def build_resume_pdf(markdown: str) -> bytes:
    """Create a PDF resume using ReportLab with sensible page breaks and typography."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
    except ImportError as exc:  # pragma: no cover - environment-specific
        raise RuntimeError("PDF export requires reportlab. Run: pip install reportlab") from exc

    blocks = _parse_resume(markdown)
    if not blocks:
        raise ValueError("The resume is empty. Generate a resume before downloading it.")

    # Helvetica is portable across PDF viewers; normalize unsupported glyphs safely.
    normalized_blocks = []
    for kind, text in blocks:
        text = unicodedata.normalize("NFKD", text).encode("latin-1", "ignore").decode("latin-1")
        normalized_blocks.append((kind, text))

    navy = colors.HexColor("#18395C")
    body = ParagraphStyle(
        "ResumeBody", fontName="Helvetica", fontSize=9, leading=12,
        textColor=colors.HexColor("#28303A"), spaceAfter=3, alignment=TA_LEFT,
        splitLongWords=1,
    )
    bullet_style = ParagraphStyle("ResumeBullet", parent=body, leftIndent=13, firstLineIndent=-8, spaceAfter=2)
    title_style = ParagraphStyle(
        "ResumeTitle", fontName="Helvetica-Bold", fontSize=20, leading=23,
        textColor=navy, alignment=TA_CENTER, spaceAfter=3,
    )
    contact_style = ParagraphStyle(
        "ResumeContact", fontName="Helvetica", fontSize=8, leading=10,
        textColor=colors.HexColor("#465365"), alignment=TA_CENTER, spaceAfter=7,
    )
    heading_style = ParagraphStyle(
        "ResumeSection", fontName="Helvetica-Bold", fontSize=10.5, leading=13,
        textColor=navy, alignment=TA_LEFT, spaceBefore=8, spaceAfter=3,
        keepWithNext=True,
    )

    story = []
    first_title_done = False
    before_first_section = True
    for kind, text in normalized_blocks:
        escaped = _pdf_inline(text)
        if kind == "title":
            story.append(Paragraph(escaped, title_style))
            first_title_done = True
        elif kind == "heading":
            story.append(Spacer(1, 2))
            story.append(Paragraph(escaped.upper(), heading_style))
            before_first_section = False
        elif kind == "bullet":
            story.append(Paragraph("&#8226;&nbsp;&nbsp;" + escaped, bullet_style))
        elif before_first_section and first_title_done:
            story.append(Paragraph(escaped, contact_style))
        else:
            story.append(Paragraph(escaped, body))

    output = BytesIO()

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#6B7280"))
        canvas.drawCentredString(A4[0] / 2, 9 * mm, str(document.page))
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=17 * mm, leftMargin=17 * mm,
        topMargin=14 * mm, bottomMargin=16 * mm,
        title="Student Resume", author="KampusKit Resume Builder",
    )
    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
