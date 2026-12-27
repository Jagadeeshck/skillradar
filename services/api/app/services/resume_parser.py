from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from html import escape

from pydantic import BaseModel, Field

from app.ai.base import LLMProvider
from app.ai.redact import redact_text
from app.core.apm import capture_span
from app.core.config import settings
from app.services.apm_observability import capture_observed_span
from app.services.classifier import SKILL_CATALOG, ExtractedSkill, match_skill, role_keyword_hit

logger = logging.getLogger("skillradar.ai")

SENIORITY_LEVELS = ["Graduate", "Junior", "Mid", "Senior", "Lead", "Principal", "Architect"]
ROLE_FAMILIES = [
    "Backend Engineering",
    "Platform Engineering",
    "DevOps/SRE",
    "Data Engineering",
    "MLOps/AI Platform",
    "Search/Elasticsearch/OpenSearch",
    "Security Engineering",
]

SENIORITY_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Architect", ("architect", "principal architect", "solution architect", "solutions architect")),
    ("Principal", ("principal", "staff engineer", "distinguished engineer")),
    ("Lead", ("lead engineer", "tech lead", "technical lead", "team lead", "engineering lead")),
    ("Senior", ("senior", "sr.", "sr ", "5+ years", "6+ years", "7+ years", "8+ years", "10+ years")),
    ("Mid", ("mid-level", "mid level", "software engineer ii", "engineer ii", "3+ years", "4+ years")),
    ("Junior", ("junior", "jr.", "jr ", "associate", "1+ years", "2+ years")),
    ("Graduate", ("graduate", "new grad", "entry level", "intern", "internship", "bootcamp")),
)

ROLE_RULES: dict[str, tuple[str, ...]] = {
    "Backend Engineering": ("backend", "back end", "api", "microservice", "distributed system", "fastapi", "django", "java", "golang", "go"),
    "Platform Engineering": ("platform", "kubernetes", "terraform", "infrastructure", "developer platform", "cloud platform"),
    "DevOps/SRE": ("devops", "sre", "site reliability", "observability", "incident", "ci/cd", "on-call", "on call"),
    "Data Engineering": ("data engineer", "data pipeline", "etl", "spark", "databricks", "airflow", "dbt", "warehouse"),
    "MLOps/AI Platform": ("mlops", "ai platform", "machine learning platform", "model serving", "llm", "rag", "model deployment"),
    "Search/Elasticsearch/OpenSearch": ("search", "elasticsearch", "opensearch", "relevance", "ranking", "lucene"),
    "Security Engineering": ("security", "appsec", "application security", "cloud security", "iam", "threat", "vulnerability"),
}

ROLE_SKILL_HINTS: dict[str, set[str]] = {
    "Backend Engineering": {"FastAPI", "Java", "Go", "Python", "SQL", "PostgreSQL"},
    "Platform Engineering": {"Kubernetes", "Docker", "Terraform", "AWS", "Azure", "GCP"},
    "DevOps/SRE": {"Kubernetes", "Docker", "Terraform", "AWS", "Azure", "GCP", "CI/CD"},
    "Data Engineering": {"SQL", "PostgreSQL", "Kafka", "Spark", "Databricks", "dbt", "Airflow"},
    "MLOps/AI Platform": {"Machine Learning", "LLM", "MLOps", "Python", "Kubernetes"},
    "Search/Elasticsearch/OpenSearch": {"Elasticsearch", "OpenSearch"},
    "Security Engineering": {"AWS", "Azure", "GCP", "Kubernetes"},
}


@dataclass(frozen=True)
class ResumeAnalysis:
    original_filename: str | None
    extracted_text: str
    summary: str
    seniority: str
    target_roles: list[str]
    extracted_skills: list[ExtractedSkill]
    titles: list[str] = field(default_factory=list)
    years_experience: float | None = None
    education: list[str] = field(default_factory=list)
    parser: str = "rules"
    confidence: float = 0.0


class ResumeTooLargeError(Exception):
    pass


async def _read_limited(upload) -> bytes:
    limit = settings.resume_max_bytes
    content = await upload.read(limit + 1)
    if len(content) > limit:
        raise ResumeTooLargeError(f"Resume file is larger than {limit // (1024 * 1024)} MB.")
    return content


def _check_magic(content: bytes, kind: str) -> None:
    if kind == "pdf" and b"%PDF-" not in content[:1024]:
        raise ValueError("File content is not a valid PDF.")
    if kind == "docx" and not content.startswith(b"PK"):
        raise ValueError("File content is not a valid DOCX.")


MAX_PDF_PAGES = 20
MAX_DOCX_ENTRIES = 1000
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
def detect_file_kind(filename: str | None, content_type: str | None) -> str:
    """Return pdf, docx or txt, or raise ValueError for an unsupported format."""
    name = filename or "resume"
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    ctype = (content_type or "").lower()
    if suffix == "pdf" or ctype == "application/pdf":
        return "pdf"
    if suffix == "docx" or ctype == DOCX_MIME:
        return "docx"
    if suffix in {"txt", "text"} or ctype.startswith("text/"):
        return "txt"
    raise ValueError("Unsupported resume format. Upload a PDF, DOCX, or TXT file.")
def check_docx_zip(content: bytes) -> None:
    """Reject zip bombs before python-docx opens the archive."""
    import zipfile
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_DOCX_ENTRIES:
            raise ValueError("DOCX file has too many parts.")
        if sum(entry.file_size for entry in entries) > MAX_DOCX_UNCOMPRESSED_BYTES:
            raise ValueError("DOCX file is too large when uncompressed.")
def extract_text_from_bytes(content: bytes, filename: str | None, content_type: str | None) -> str:
    kind = detect_file_kind(filename, content_type)
    _check_magic(content, kind)
    with capture_observed_span(f"resume.extract.{kind}", "skillradar.resume", {"skillradar.resume_file_type": kind, "skillradar.resume_size_bucket": _size_bucket(len(content))}):
        if kind == "pdf":
            return _extract_pdf_text(content)
        if kind == "docx":
            check_docx_zip(content)
            return _extract_docx_text(content)
        return _extract_txt_text(content)
async def extract_resume_text(upload) -> str:
    with capture_observed_span("resume.extract.file", "skillradar.resume", {"skillradar.resume_file_type": (getattr(upload, "content_type", None) or "unknown")[:80]}):
        content = await _read_limited(upload)
    return extract_text_from_bytes(content, upload.filename, upload.content_type)
class ResumeParser:
    def analyse(self, resume_text: str, original_filename: str | None = None) -> ResumeAnalysis:
        raise NotImplementedError


class BasicResumeParser(ResumeParser):
    """Local deterministic parser for the MVP using the shared classifier skill taxonomy."""

    def analyse(self, resume_text: str, original_filename: str | None = None) -> ResumeAnalysis:
        cleaned_text = _normalize_resume_text(resume_text)
        with capture_observed_span("resume.parser.detect_skills", "skillradar.resume", {}):
            extracted_skills = extract_resume_skills(cleaned_text)
        skill_names = [skill.name for skill in extracted_skills]
        with capture_observed_span("resume.parser.detect_seniority", "skillradar.resume", {"skillradar.skills_count": len(skill_names)}):
            seniority = detect_seniority(cleaned_text)
        with capture_observed_span("resume.parser.detect_target_roles", "skillradar.resume", {"skillradar.skills_count": len(skill_names), "skillradar.seniority": seniority}):
            target_roles = detect_target_roles(cleaned_text, skill_names)
        summary = _build_summary(cleaned_text, seniority, target_roles, skill_names)
        titles = extract_titles(cleaned_text)
        years = extract_years_experience(cleaned_text)
        education = extract_education(cleaned_text)
        return ResumeAnalysis(
            original_filename=original_filename,
            extracted_text=cleaned_text,
            summary=summary,
            seniority=seniority,
            target_roles=target_roles,
            extracted_skills=extracted_skills,
            titles=titles,
            years_experience=years,
            education=education,
            parser="rules",
            confidence=_completeness(len(extracted_skills), titles, years, education, target_roles),
        )


TITLE_PATTERN = re.compile(
    r"\b(?:(?:Senior|Junior|Lead|Staff|Principal|Associate|Sr\.?|Jr\.?)\s+)?(?:[A-Z][A-Za-z/+&-]*\s+){0,2}"
    r"(?:Engineer|Developer|Architect|Scientist|Analyst|Administrator|Consultant|Manager)\b"
)
EDUCATION_PATTERN = re.compile(
    r"\b(?:Bachelor|Master|Doctorate|Ph\.?D|MBA|B\.?Sc|M\.?Sc|B\.?Tech|M\.?Tech|Associate Degree)",
    re.IGNORECASE,
)
MONTH_NAMES = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
DATE_RANGE_PATTERN = re.compile(
    rf"(?:(?P<sm>{MONTH_NAMES})[a-z]*\.?\s+)?(?P<sy>(?:19|20)\d{{2}})\s*(?:-|–|—|to)\s*"
    rf"(?:(?:(?P<em>{MONTH_NAMES})[a-z]*\.?\s+)?(?P<ey>(?:19|20)\d{{2}})|(?P<now>Present|Current|Now))",
    re.IGNORECASE,
)
MONTHS = {m.lower(): i for i, m in enumerate(MONTH_NAMES.split("|"))}


def extract_titles(text: str, limit: int = 5) -> list[str]:
    titles: list[str] = []
    for match in TITLE_PATTERN.finditer(text):
        title = " ".join(match.group(0).split())
        if title.lower() not in {t.lower() for t in titles}:
            titles.append(title)
    return titles[:limit]


def extract_years_experience(text: str, today: date | None = None) -> float | None:
    today = today or date.today()
    spans: list[tuple[int, int]] = []
    for match in DATE_RANGE_PATTERN.finditer(text):
        start = int(match.group("sy")) * 12 + MONTHS.get((match.group("sm") or "jan")[:3].lower(), 0)
        if match.group("now"):
            end = today.year * 12 + today.month - 1
        else:
            end = int(match.group("ey")) * 12 + MONTHS.get((match.group("em") or "dec")[:3].lower(), 11)
        if end >= start:
            spans.append((start, end))
    if spans:
        spans.sort()
        total, (cur_start, cur_end) = 0, spans[0]
        for start, end in spans[1:]:
            if start <= cur_end:
                cur_end = max(cur_end, end)
            else:
                total += cur_end - cur_start
                cur_start, cur_end = start, end
        total += cur_end - cur_start
        years = round(total / 12, 1)
        if 0 < years <= 60:
            return years
    explicit = [int(m) for m in re.findall(r"\b(\d{1,2})\+?\s+years?\b", text.lower())]
    return float(max(explicit)) if explicit and max(explicit) <= 60 else None


def extract_education(text: str, limit: int = 4) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if line and len(line) <= 160 and EDUCATION_PATTERN.search(line) and line not in found:
            found.append(line)
    return found[:limit]


def _completeness(skill_count: int, titles: list[str], years: float | None, education: list[str], roles: list[str]) -> float:
    score = 0.3 if skill_count >= 3 else (0.15 if skill_count else 0.0)
    score += 0.2 if titles else 0.0
    score += 0.2 if years is not None else 0.0
    score += 0.15 if education else 0.0
    score += 0.15 if roles else 0.0
    return round(score, 2)


class LLMResumeOutput(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=100)
    titles: list[str] = Field(default_factory=list, max_length=20)
    years_experience: float | None = Field(default=None, ge=0, le=60)
    education: list[str] = Field(default_factory=list, max_length=10)
    seniority: str | None = None


MAX_LLM_TEXT_CHARS = 12000


def _build_prompt(redacted_text: str) -> str:
    return (
        "Extract structured data from the resume below. Respond with JSON only, matching the schema. "
        f"skills: technologies and tools named in the resume. seniority: one of {', '.join(SENIORITY_LEVELS)} or null. "
        "titles: job titles held. years_experience: total professional years or null. education: degrees. "
        "Do not invent facts.\n\nRESUME:\n" + redacted_text[:MAX_LLM_TEXT_CHARS]
    )


class StructuredResumeParser(ResumeParser):
    """Rules first, then a local LLM, then an optional cloud fallback when confidence stays low.

    Any provider failure keeps the best result so far. Logs carry only the provider name and
    exception class, never resume text.
    """

    def __init__(
        self,
        llm: LLMProvider | None = None,
        fallback: LLMProvider | None = None,
        rules: ResumeParser | None = None,
        threshold: float | None = None,
    ) -> None:
        self.llm = llm
        self.fallback = fallback
        self.rules = rules or BasicResumeParser()
        self.threshold = settings.ai_confidence_threshold if threshold is None else threshold

    def analyse(self, resume_text: str, original_filename: str | None = None) -> ResumeAnalysis:
        baseline = self.rules.analyse(resume_text, original_filename)
        result = baseline
        redacted = redact_text(baseline.extracted_text[:MAX_LLM_TEXT_CHARS])
        if self.llm is not None:
            result = self._try(self.llm, redacted, baseline, result)
        if self.fallback is not None and result.confidence < self.threshold:
            result = self._try(self.fallback, redacted, baseline, result)
        return result

    def _try(self, provider: LLMProvider, redacted: str, baseline: ResumeAnalysis, current: ResumeAnalysis) -> ResumeAnalysis:
        try:
            raw = provider.complete_json(_build_prompt(redacted), LLMResumeOutput.model_json_schema())
            output = LLMResumeOutput.model_validate(raw)
            return _merge(baseline, output, provider.name)
        except Exception as exc:  # timeouts, HTTP errors, invalid JSON or schema: keep the rules result
            logger.warning("ai parser degraded", extra={"parser": getattr(provider, "name", "unknown"), "error_class": type(exc).__name__})
            return current


def _merge(base: ResumeAnalysis, output: LLMResumeOutput, parser_name: str) -> ResumeAnalysis:
    canonical = {name.lower(): name for name in SKILL_CATALOG}
    llm_skills = {canonical[s.strip().lower()] for s in output.skills if s.strip().lower() in canonical}
    rule_skills = {skill.name for skill in base.extracted_skills}
    skills = list(base.extracted_skills)
    for name in sorted(llm_skills - rule_skills):
        skills.append(
            ExtractedSkill(
                name=name,
                category=SKILL_CATALOG[name][0],
                confidence=0.7,
                evidence_text=f"Identified by {parser_name}",
                is_required=False,
                is_core=SKILL_CATALOG[name][0] in {"Platform", "Cloud", "Data", "Search", "AI/ML", "Backend"},
            )
        )
    skills.sort(key=lambda skill: (skill.category, skill.name))
    skill_names = [skill.name for skill in skills]
    titles = list(base.titles)
    for title in (t.strip()[:120] for t in output.titles):
        if title and title.lower() not in {t.lower() for t in titles}:
            titles.append(title)
    education = list(base.education)
    for item in (e.strip()[:160] for e in output.education):
        if item and item.lower() not in {e.lower() for e in education}:
            education.append(item)
    years = output.years_experience if output.years_experience is not None else base.years_experience
    seniority = output.seniority if output.seniority in SENIORITY_LEVELS else base.seniority
    target_roles = detect_target_roles(base.extracted_text, skill_names)
    union = rule_skills | llm_skills
    agreement = len(rule_skills & llm_skills) / len(union) if union else 0.0
    confidence = round(0.5 * _completeness(len(skills), titles, years, education, target_roles) + 0.5 * agreement, 2)
    return ResumeAnalysis(
        original_filename=base.original_filename,
        extracted_text=base.extracted_text,
        summary=_build_summary(base.extracted_text, seniority, target_roles, skill_names),
        seniority=seniority,
        target_roles=target_roles,
        extracted_skills=skills,
        titles=titles[:8],
        years_experience=years,
        education=education[:6],
        parser=parser_name,
        confidence=confidence,
    )


def get_resume_parser() -> ResumeParser:
    from app.ai.factory import get_fallback_provider, get_llm_provider

    llm, fallback = get_llm_provider(), get_fallback_provider()
    if llm is None and fallback is None:
        return BasicResumeParser()
    return StructuredResumeParser(llm, fallback)


def extract_resume_skills(resume_text: str) -> list[ExtractedSkill]:
    extracted: list[ExtractedSkill] = []
    for name, (category, _aliases) in SKILL_CATALOG.items():
        evidence = match_skill(name, resume_text)
        if evidence is not None:
            extracted.append(
                ExtractedSkill(
                    name=name,
                    category=category,
                    confidence=0.9,
                    evidence_text=evidence,
                    is_required=False,
                    is_core=category in {"Platform", "Cloud", "Data", "Search", "AI/ML", "Backend"},
                )
            )
    return sorted(extracted, key=lambda skill: (skill.category, skill.name))

def detect_seniority(resume_text: str) -> str:
    normalized = f" {resume_text.lower()} "
    for level, patterns in SENIORITY_PATTERNS:
        if any(pattern in normalized for pattern in patterns):
            return level

    years = [int(match) for match in re.findall(r"\b(\d{1,2})\+?\s+years?\b", normalized)]
    max_years = max(years, default=0)
    if max_years >= 10:
        return "Principal"
    if max_years >= 7:
        return "Lead"
    if max_years >= 5:
        return "Senior"
    if max_years >= 3:
        return "Mid"
    if max_years >= 1:
        return "Junior"
    return "Graduate"


def detect_target_roles(resume_text: str, skill_names: list[str]) -> list[str]:
    skill_set = set(skill_names)
    scored: list[tuple[int, str]] = []
    for role, keywords in ROLE_RULES.items():
        score = sum(3 if role_keyword_hit(keyword, resume_text[:500]) else 1 for keyword in keywords if role_keyword_hit(keyword, resume_text))
        score += len(skill_set & ROLE_SKILL_HINTS.get(role, set()))
        if score > 0:
            scored.append((score, role))
    if not scored and skill_names:
        scored.append((1, "Backend Engineering"))
    return [role for _, role in sorted(scored, key=lambda item: (-item[0], item[1]))[:3]]


def _extract_pdf_text(content: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content), strict=False)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDF files are not supported. Remove the password and upload again.")
    return "\n".join(page.extract_text() or "" for page in reader.pages[:MAX_PDF_PAGES]).strip()


def _extract_docx_text(content: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(content))
    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    table_cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    return "\n".join([*paragraphs, *table_cells]).strip()


def _extract_txt_text(content: bytes) -> str:
    return content.decode("utf-8", errors="replace").strip()


def _normalize_resume_text(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text.replace("\x00", "")).strip()


def _build_summary(text: str, seniority: str, roles: list[str], skills: list[str]) -> str:
    role_text = ", ".join(roles) if roles else "general software engineering"
    skill_text = ", ".join(skills[:8]) if skills else "no taxonomy skills detected yet"
    intro = text.replace("\n", " ")[:180]
    return f"{seniority} candidate for {role_text}. Key detected skills: {skill_text}. {escape(intro)}"[:500]


def _evidence_snippet(text: str, alias: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    alias_pattern = re.compile(re.escape(alias), re.IGNORECASE)
    for sentence in sentences:
        if alias_pattern.search(sentence):
            return sentence.strip()[:300]
    return text.strip()[:300]


def _size_bucket(size: int) -> str:
    if size < 100_000:
        return "lt_100kb"
    if size < 500_000:
        return "100kb_500kb"
    if size < 1_000_000:
        return "500kb_1mb"
    if size < 5_000_000:
        return "1mb_5mb"
    return "gte_5mb"
