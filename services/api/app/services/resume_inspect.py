"""Stateless file-level facts for the ATS check. Pure functions on bytes; nothing is stored or logged."""
from __future__ import annotations
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from app.services.resume_parser import MAX_PDF_PAGES, _check_magic, check_docx_zip
STANDARD_FONTS = frozenset(
    {
        "arial", "arialmt", "calibri", "cambria", "timesnewroman", "timesnewromanps", "timesnewromanpsmt", "times", "helvetica", "georgia",
        "garamond", "verdana", "tahoma", "liberationsans", "liberationserif", "aptos", "trebuchetms", "couriernew", "courier", "segoeui",
        "centurygothic", "bookantiqua", "palatinolinotype", "opensans", "roboto", "lato", "carlito", "symbol", "zapfdingbats",
    }
)
CHARS_PER_DOCX_PAGE = 3000
MAX_FRAGMENTS = 20000
@dataclass
class FileFacts:
    kind: str
    pages: int = 1
    chars_per_page: list[int] = field(default_factory=list)
    tables: int = 0
    columns: int = 1
    images: int = 0
    text_boxes: int = 0
    header_footer_text: list[str] = field(default_factory=list)
    fonts: list[str] = field(default_factory=list)
    nonstandard_fonts: list[str] = field(default_factory=list)
def _font_key(name: str) -> str:
    name = re.sub(r"^[A-Z]{6}\+", "", name.lstrip("/"))
    name = re.sub(r"[-,](?:Bold|Italic|Oblique|Regular|BoldItalic|BoldOblique|Light|Medium|Semibold)$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"(?:Bold|Italic|Regular)+$", "", name) if name.lower().startswith("liberation") else name
    return re.sub(r"[^a-z0-9]", "", name.lower())
def _classify_fonts(names: set[str]) -> tuple[list[str], list[str]]:
    cleaned = sorted({re.sub(r"^[A-Z]{6}\+", "", n.lstrip("/")) for n in names if n})
    return cleaned, [n for n in cleaned if _font_key(n) not in STANDARD_FONTS]
def inspect_file(content: bytes, kind: str) -> FileFacts:
    """kind is pdf, docx or txt. Raises ValueError for unsafe or unsupported files."""
    if kind == "pdf":
        _check_magic(content, "pdf")
        return _inspect_pdf(content)
    if kind == "docx":
        _check_magic(content, "docx")
        check_docx_zip(content)
        return _inspect_docx(content)
    if kind == "txt":
        text = content.decode("utf-8", errors="replace")
        return FileFacts(kind="txt", pages=max(1, -(-len(text) // CHARS_PER_DOCX_PAGE)), chars_per_page=[len(text)])
    raise ValueError("Unsupported file kind.")
# ------------------------------------------------------------------ DOCX
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
def _inspect_docx(content: bytes) -> FileFacts:
    from docx import Document
    document = Document(io.BytesIO(content))
    body = document.element.body
    text_length = sum(len(p.text) for p in document.paragraphs) + sum(len(c.text) for t in document.tables for r in t.rows for c in r.cells)
    columns = 1
    for cols in body.iter(f"{_W_NS}cols"):
        try:
            columns = max(columns, int(cols.get(f"{_W_NS}num") or 1))
        except ValueError:
            continue
    images = len(document.inline_shapes) + sum(1 for _ in body.iter(f"{_W_NS}pict"))
    anchored = sum(1 for el in body.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}anchor"))
    text_boxes = len({id(el) for el in body.iter(f"{_W_NS}txbxContent")})
    header_footer: list[str] = []
    for section in document.sections:
        for part in (section.header, section.footer):
            text = " ".join(p.text.strip() for p in part.paragraphs if p.text.strip())
            if text and text not in header_footer:
                header_footer.append(text[:200])
    names: set[str] = set()
    for element in (body, document.styles.element):
        for fonts in element.iter(f"{_W_NS}rFonts"):
            name = fonts.get(f"{_W_NS}ascii") or fonts.get(f"{_W_NS}hAnsi")
            if name:
                names.add(name)
    fonts, nonstandard = _classify_fonts(names)
    return FileFacts(
        kind="docx",
        pages=max(1, -(-text_length // CHARS_PER_DOCX_PAGE)),
        chars_per_page=[text_length],
        tables=len(document.tables),
        columns=columns,
        images=images + anchored,
        text_boxes=text_boxes,
        header_footer_text=header_footer,
        fonts=fonts,
        nonstandard_fonts=nonstandard,
    )
# ------------------------------------------------------------------- PDF
def _inspect_pdf(content: bytes) -> FileFacts:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content), strict=False)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDF files are not supported. Remove the password and upload again.")
    total_pages = len(reader.pages)
    chars: list[int] = []
    images = 0
    columns = 1
    font_names: set[str] = set()
    edges: list[tuple[str, str]] = []
    for page in list(reader.pages)[:MAX_PDF_PAGES]:
        fragments: list[tuple[float, float, str]] = []
        def visitor(text, cm, tm, _font_dict, _font_size, fragments=fragments):  # type: ignore[no-untyped-def]
            if text and text.strip() and len(fragments) < MAX_FRAGMENTS:
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                fragments.append((x, y, text.strip()))
        try:
            page_text = page.extract_text(visitor_text=visitor) or ""
        except Exception:  # noqa: BLE001  (odd PDFs: facts stay partial)
            page_text = ""
        chars.append(len(page_text))
        try:
            images += len(page.images)
        except Exception:  # noqa: BLE001
            pass
        try:
            for font in ((page.get("/Resources") or {}).get("/Font") or {}).values():
                base = font.get_object().get("/BaseFont")
                if base:
                    font_names.add(str(base))
        except Exception:  # noqa: BLE001
            pass
        columns = max(columns, _pdf_columns(fragments, float(page.mediabox.width or 595)))
        ordered = sorted(fragments, key=lambda f: -f[1])
        if ordered:
            edges.append((ordered[0][2], ordered[-1][2]))
    header_footer: list[str] = []
    if len(edges) >= 2:
        for index in (0, 1):
            repeated = [text for text, n in Counter(e[index] for e in edges).items() if n >= 2 and len(text) <= 200]
            header_footer.extend(t for t in repeated if t not in header_footer)
    fonts, nonstandard = _classify_fonts(font_names)
    return FileFacts(
        kind="pdf",
        pages=total_pages,
        chars_per_page=chars,
        images=images,
        columns=columns,
        header_footer_text=header_footer,
        fonts=fonts,
        nonstandard_fonts=nonstandard,
    )
def _pdf_columns(fragments: list[tuple[float, float, str]], width: float) -> int:
    """Two columns when many fragments start at a second x position that sits beside left-hand fragments."""
    lines = [f for f in fragments if len(f[2]) > 3]
    if len(lines) < 12 or width <= 0:
        return 1
    min_x = min(f[0] for f in lines)
    left = [f for f in lines if f[0] <= min_x + 0.1 * width]
    bins = Counter(round((f[0] - min_x) / (0.03 * width)) for f in lines if min_x + 0.3 * width <= f[0] <= min_x + 0.7 * width)
    if not bins or len(left) < 6:
        return 1
    best_bin, count = bins.most_common(1)[0]
    if count < 6:
        return 1
    right = [f for f in lines if round((f[0] - min_x) / (0.03 * width)) == best_bin]
    beside = sum(1 for r in right if any(abs(r[1] - l[1]) <= 3 for l in left))
    return 2 if beside >= max(4, len(right) // 2) else 1
