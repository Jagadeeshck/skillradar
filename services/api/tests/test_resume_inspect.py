from __future__ import annotations
import pytest
from resume_files import GOOD_CV, docx_bytes, pdf_bytes, two_column_pdf_bytes, zip_with_entries, zip_with_size
from app.services.resume_inspect import inspect_file
from app.services.resume_parser import MAX_PDF_PAGES, extract_text_from_bytes
def test_single_column_pdf_is_clean() -> None:
    facts = inspect_file(pdf_bytes(), "pdf")
    assert facts.kind == "pdf" and facts.pages == 1 and facts.columns == 1
    assert facts.tables == 0 and facts.images == 0 and facts.text_boxes == 0 and facts.header_footer_text == []
    assert facts.chars_per_page[0] > 500
    assert facts.nonstandard_fonts == [] and any("Helvetica" in f for f in facts.fonts)
def test_two_column_pdf_detected() -> None:
    assert inspect_file(two_column_pdf_bytes(), "pdf").columns == 2
def test_pdf_repeated_header_detected_and_page_count() -> None:
    facts = inspect_file(pdf_bytes(pages=2, header="Alex Example | alex@example.test"), "pdf")
    assert facts.pages == 2 and any("alex@example.test" in t for t in facts.header_footer_text)
def test_pdf_page_cap_applies_to_text_and_facts() -> None:
    content = pdf_bytes("Line of text for the page", pages=MAX_PDF_PAGES + 3)
    assert len(inspect_file(content, "pdf").chars_per_page) == MAX_PDF_PAGES
    assert extract_text_from_bytes(content, "cv.pdf", "application/pdf").count("Line of text") == MAX_PDF_PAGES
def test_clean_docx() -> None:
    facts = inspect_file(docx_bytes(), "docx")
    assert (facts.tables, facts.columns, facts.images, facts.text_boxes, facts.header_footer_text) == (0, 1, 0, 0, [])
def test_docx_with_table_image_header_textbox_and_columns() -> None:
    facts = inspect_file(docx_bytes(table=True, image=True, header="Alex Example contact", textbox=True, columns=2), "docx")
    assert facts.tables == 1 and facts.images >= 1 and facts.text_boxes >= 1 and facts.columns == 2
    assert facts.header_footer_text == ["Alex Example contact"]
def test_docx_nonstandard_font_flagged() -> None:
    facts = inspect_file(docx_bytes(font="Zapfino Script"), "docx")
    assert "Zapfino Script" in facts.nonstandard_fonts
    assert inspect_file(docx_bytes(font="Calibri"), "docx").nonstandard_fonts == []
def test_zip_bombs_rejected() -> None:
    with pytest.raises(ValueError, match="too many parts"):
        inspect_file(zip_with_entries(1001), "docx")
    with pytest.raises(ValueError, match="too large"):
        inspect_file(zip_with_size(51 * 1024 * 1024), "docx")
    with pytest.raises(ValueError):
        extract_text_from_bytes(zip_with_entries(1001), "cv.docx", None)
def test_bad_magic_rejected() -> None:
    with pytest.raises(ValueError):
        inspect_file(b"not a pdf", "pdf")
    with pytest.raises(ValueError):
        inspect_file(b"not a zip", "docx")
def test_encrypted_pdf_rejected() -> None:
    from io import BytesIO
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf_bytes())))
    writer.encrypt("secret")
    out = BytesIO()
    writer.write(out)
    with pytest.raises(ValueError, match="Encrypted"):
        inspect_file(out.getvalue(), "pdf")
    with pytest.raises(ValueError, match="Encrypted"):
        extract_text_from_bytes(out.getvalue(), "cv.pdf", None)
def test_txt_and_extract_text_from_bytes() -> None:
    assert inspect_file(b"hello", "txt").kind == "txt"
    assert "Alex Example" in extract_text_from_bytes(GOOD_CV.encode(), "cv.txt", "text/plain")
    assert "Alex Example" in extract_text_from_bytes(docx_bytes(), "cv.docx", None)
    with pytest.raises(ValueError, match="Unsupported"):
        extract_text_from_bytes(b"x", "cv.png", "image/png")
