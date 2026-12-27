"""Render structured CV content as DOCX or PDF using the ATS-safe template 'ats-classic'.

A4, single column, 2 cm margins, no tables, text boxes, images, headers or footers. Section headings are real
Heading styles in DOCX and uppercase text in PDF. Output is built in memory and never stored.
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from fpdf import FPDF

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
TEMPLATE = "ats-classic"
DOCX_FONT = "Arial"
BODY_PT = 10.5
NAME_PT = 18
HEADING_PT = 11
EN_DASH = "\u2013"
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_DATE = re.compile(r"(?:(?P<name>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+|(?P<num>0?[1-9]|1[0-2])[/.-])?(?P<year>(?:19|20)\d{2})", re.IGNORECASE)


def normalise_date(value: str | None) -> str:
    """'March 2021', '03/2021' and 'Mar 2021' become 'Mar 2021'. 'Present' stays. Unknown text is returned as typed."""
    if not value:
        return ""
    text = value.strip()
    if text.lower() in {"present", "current", "now", "ongoing"}:
        return "Present"
    found = _DATE.fullmatch(text)
    if not found:
        return text
    if found.group("name"):
        return f"{_MONTHS[[m.lower() for m in _MONTHS].index(found.group('name')[:3].lower())]} {found.group('year')}"
    if found.group("num"):
        return f"{_MONTHS[int(found.group('num')) - 1]} {found.group('year')}"
    return found.group("year")


def date_range(entry: dict[str, Any]) -> str:
    start = normalise_date(entry.get("start"))
    end = "Present" if entry.get("current") else normalise_date(entry.get("end"))
    if start and end:
        return f"{start} {EN_DASH} {end}"
    return start or end


def _contact_line(contact: dict[str, Any]) -> str:
    parts = [contact.get("email"), contact.get("phone"), contact.get("location"), *(contact.get("links") or [])]
    return " | ".join(str(p) for p in parts if p)


def _entry_header(entry: dict[str, Any]) -> str:
    return ", ".join(str(entry[k]) for k in ("title", "employer", "location") if entry.get(k))


def _blocks(content: dict[str, Any]) -> list[tuple[str, list[tuple[str, Any]]]]:
    """Sections in template order as (heading, [(kind, payload)]). Kinds: text, entry, bullet."""
    sections: list[tuple[str, list[tuple[str, Any]]]] = []
    if (content.get("summary") or "").strip():
        sections.append(("Personal profile", [("text", content["summary"].strip())]))
    skills = [s for s in content.get("skills") or [] if s]
    if skills:
        sections.append(("Key skills", [("text", ", ".join(skills))]))
    if content.get("experience"):
        items: list[tuple[str, Any]] = []
        for entry in content["experience"]:
            items.append(("entry", {"header": _entry_header(entry), "dates": date_range(entry)}))
            items.extend(("bullet", b) for b in entry.get("bullets") or [] if str(b).strip())
        sections.append(("Work experience", items))
    education = [e.get("text") for e in content.get("education") or [] if e.get("text")]
    if education:
        sections.append(("Education", [("text", t) for t in education]))
    certifications = [c for c in content.get("certifications") or [] if c]
    if certifications:
        sections.append(("Certifications", [("bullet", c) for c in certifications]))
    projects = [p for p in content.get("projects") or [] if p]
    if projects:
        sections.append(("Projects", [("bullet", p) for p in projects]))
    return sections


def _plain_fonts(style) -> None:  # type: ignore[no-untyped-def]
    style.font.name = DOCX_FONT
    rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(attribute)) is not None:
            del rfonts.attrib[qn(attribute)]
    rfonts.set(qn("w:eastAsia"), DOCX_FONT)
    rfonts.set(qn("w:cs"), DOCX_FONT)


def render_docx(content: dict[str, Any], variant: str = "en-GB") -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2)
    normal = document.styles["Normal"]
    _plain_fonts(normal)
    normal.font.size = Pt(BODY_PT)
    normal.paragraph_format.space_after = Pt(3)
    heading = document.styles["Heading 1"]
    _plain_fonts(heading)
    heading.font.size = Pt(HEADING_PT)
    heading.font.bold = True
    heading.font.all_caps = True
    heading.font.color.rgb = RGBColor(0, 0, 0)
    heading.paragraph_format.space_before = Pt(10)
    heading.paragraph_format.space_after = Pt(3)
    bullet_style = document.styles["List Bullet"]
    _plain_fonts(bullet_style)
    bullet_style.font.size = Pt(BODY_PT)

    contact = content.get("contact") or {}
    name = (contact.get("name") or "").strip()
    props = document.core_properties
    props.title = f"{name} - CV" if name else "CV"
    props.author = name
    props.last_modified_by = ""
    props.comments = ""
    props.language = variant
    if name:
        run = document.add_paragraph().add_run(name)
        run.bold = True
        run.font.size = Pt(NAME_PT)
    line = _contact_line(contact)
    if line:
        document.add_paragraph(line)
    for title, items in _blocks(content):
        document.add_heading(title, level=1)
        for kind, payload in items:
            if kind == "text":
                document.add_paragraph(payload)
            elif kind == "entry":
                if payload["header"]:
                    document.add_paragraph().add_run(payload["header"]).bold = True
                if payload["dates"]:
                    document.add_paragraph(payload["dates"])
            else:
                document.add_paragraph(str(payload), style="List Bullet")
    for paragraph in document.paragraphs:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def render_pdf(content: dict[str, Any], variant: str = "en-GB") -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(20, 20, 20)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_font("LiberationSans", "", str(FONT_DIR / "LiberationSans-Regular.ttf"))
    pdf.add_font("LiberationSans", "B", str(FONT_DIR / "LiberationSans-Bold.ttf"))
    contact = content.get("contact") or {}
    name = (contact.get("name") or "").strip()
    pdf.set_title(f"{name} - CV" if name else "CV")
    pdf.set_author(name)
    pdf.set_creator("SkillRadar")
    pdf.set_lang(variant)
    pdf.add_page()

    def write(text: str, size: float = BODY_PT, bold: bool = False, gap: float = 1.5, indent: float = 0.0) -> None:
        pdf.set_font("LiberationSans", "B" if bold else "", size)
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(0, size * 0.5, text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    if name:
        write(name, NAME_PT, True, 1)
    line = _contact_line(contact)
    if line:
        write(line)
    for title, items in _blocks(content):
        pdf.ln(3)
        write(title.upper(), HEADING_PT, True, 1.5)
        for kind, payload in items:
            if kind == "text":
                write(payload)
            elif kind == "entry":
                if payload["header"]:
                    write(payload["header"], bold=True, gap=0.5)
                if payload["dates"]:
                    write(payload["dates"])
            else:
                write("\u2022 " + str(payload), indent=2, gap=1)
    return bytes(pdf.output())
def _letter_paragraphs(body: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
def render_letter_docx(body: str, name: str = "", variant: str = "en-GB") -> bytes:
    """Cover letter as plain A4 paragraphs: no tables, images, headers or footers."""
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2.5)
    normal = document.styles["Normal"]
    _plain_fonts(normal)
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(10)
    props = document.core_properties
    props.title = f"{name} - cover letter" if name else "Cover letter"
    props.author = name
    props.last_modified_by = ""
    props.comments = ""
    props.language = variant
    for paragraph in _letter_paragraphs(body):
        lines = paragraph.split("\n")
        target = document.add_paragraph(lines[0])
        for line in lines[1:]:
            target.add_run().add_break()
            target.add_run(line)
        target.alignment = WD_ALIGN_PARAGRAPH.LEFT
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
def render_letter_pdf(body: str, name: str = "", variant: str = "en-GB") -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(25, 25, 25)
    pdf.set_auto_page_break(True, margin=25)
    pdf.add_font("LiberationSans", "", str(FONT_DIR / "LiberationSans-Regular.ttf"))
    pdf.add_font("LiberationSans", "B", str(FONT_DIR / "LiberationSans-Bold.ttf"))
    pdf.set_title(f"{name} - cover letter" if name else "Cover letter")
    pdf.set_author(name)
    pdf.set_creator("SkillRadar")
    pdf.set_lang(variant)
    pdf.add_page()
    pdf.set_font("LiberationSans", "", 11)
    for paragraph in _letter_paragraphs(body):
        pdf.multi_cell(0, 5.5, paragraph, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
    return bytes(pdf.output())
