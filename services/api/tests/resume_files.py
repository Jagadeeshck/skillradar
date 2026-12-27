"""Synthetic CV files built in memory for resume tool tests."""
from __future__ import annotations
import io
import zipfile
from docx import Document
from docx.oxml import parse_xml
from docx.shared import Inches
from fpdf import FPDF
from PIL import Image
GOOD_CV = """Alex Example
alex.example@example.test | 07700 900123 | Leeds, UK
Personal profile
Backend engineer with experience of Python, FastAPI, PostgreSQL and Kubernetes on AWS.
Key skills
Python, FastAPI, PostgreSQL, Kubernetes, Docker, AWS
Work experience
Senior Backend Engineer, Acme Synthetic Ltd, Leeds
Mar 2021 – Present
- Built FastAPI services handling 2 million requests a day
- Reduced deployment time by 40% with Terraform and CI/CD
- Mentored 4 engineers
Backend Engineer, Example Labs, London
Jan 2018 – Feb 2021
- Migrated 12 services to Kubernetes
- Cut cloud costs by £30,000 a year
- Wrote Python tooling for release checks
Education
BSc Computer Science, Example University, 2017
"""
def pdf_bytes(text: str = GOOD_CV, pages: int = 1, header: str | None = None) -> bytes:
    class Doc(FPDF):
        def header(self) -> None:  # noqa: D401
            if header:
                self.set_font("Helvetica", size=9)
                self.cell(0, 6, header, new_x="LMARGIN", new_y="NEXT")
    pdf = Doc()
    for _ in range(pages):
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        for line in text.replace("–", "-").splitlines():
            pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
def two_column_pdf_bytes() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for i in range(16):
        pdf.set_xy(15, 20 + i * 8)
        pdf.cell(70, 6, f"Left column line number {i}")
        pdf.set_xy(115, 20 + i * 8)
        pdf.cell(70, 6, f"Right column line number {i}")
    return bytes(pdf.output())
def docx_bytes(text: str = GOOD_CV, *, table: bool = False, columns: int = 1, image: bool = False, header: str | None = None, textbox: bool = False, font: str | None = None) -> bytes:
    document = Document()
    if font:
        document.styles["Normal"].font.name = font
    for line in text.splitlines():
        document.add_paragraph(line)
    if table:
        cells = document.add_table(rows=1, cols=2).rows[0].cells
        cells[0].text, cells[1].text = "Skills", "Python"
    if columns > 1:
        sect = document.sections[0]._sectPr
        sect.append(parse_xml(f'<w:cols xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:num="{columns}"/>'))
    if image:
        buffer = io.BytesIO()
        Image.new("RGB", (20, 20), "white").save(buffer, "PNG")
        buffer.seek(0)
        document.add_picture(buffer, width=Inches(0.5))
    if header:
        document.sections[0].header.paragraphs[0].text = header
    if textbox:
        document.element.body.append(
            parse_xml(
                '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:r><w:pict><w:txbxContent>'
                "<w:p><w:r><w:t>Boxed</w:t></w:r></w:p></w:txbxContent></w:pict></w:r></w:p>"
            )
        )
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()
def zip_with_entries(count: int) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        for i in range(count):
            archive.writestr(f"part{i}.xml", "x")
    return out.getvalue()
def zip_with_size(size: int) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"\0" * size)
    return out.getvalue()
