from __future__ import annotations

import io
import re
from dataclasses import dataclass
from html import escape

from app.core.apm import capture_span
from app.services.apm_observability import capture_observed_span
from app.services.classifier import SKILL_CATALOG, ExtractedSkill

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
    "Backend Engineering": ("backend", "back end", "api", "microservice", "distributed system", "fastapi", "django", "java", "golang", "go "),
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


async def extract_resume_text(upload) -> str:
    with capture_observed_span("resume.extract.file", "skillradar.resume", {"skillradar.resume_file_type": (getattr(upload, "content_type", None) or "unknown")[:80]}):
        content = await upload.read()
    filename = upload.filename or "resume"
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content_type = (upload.content_type or "").lower()

    if suffix == "pdf" or content_type == "application/pdf":
        with capture_observed_span("resume.extract.pdf", "skillradar.resume", {"skillradar.resume_file_type": "pdf", "skillradar.resume_size_bucket": _size_bucket(len(content))}):
            return _extract_pdf_text(content)
    if suffix == "docx" or content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        with capture_observed_span("resume.extract.docx", "skillradar.resume", {"skillradar.resume_file_type": "docx", "skillradar.resume_size_bucket": _size_bucket(len(content))}):
            return _extract_docx_text(content)
    if suffix in {"txt", "text"} or content_type.startswith("text/"):
        with capture_observed_span("resume.extract.txt", "skillradar.resume", {"skillradar.resume_file_type": "txt", "skillradar.resume_size_bucket": _size_bucket(len(content))}):
            return _extract_txt_text(content)
    raise ValueError("Unsupported resume format. Upload a PDF, DOCX, or TXT file.")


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
        return ResumeAnalysis(
            original_filename=original_filename,
            extracted_text=cleaned_text,
            summary=summary,
            seniority=seniority,
            target_roles=target_roles,
            extracted_skills=extracted_skills,
        )


def extract_resume_skills(resume_text: str) -> list[ExtractedSkill]:
    normalized = f" {resume_text.lower()} "
    extracted: list[ExtractedSkill] = []
    for name, (category, aliases) in SKILL_CATALOG.items():
        for alias in aliases:
            alias_text = alias.strip()
            if re.search(rf"(?<![a-z0-9+#.]){re.escape(alias_text)}(?![a-z0-9+#])", normalized):
                extracted.append(
                    ExtractedSkill(
                        name=name,
                        category=category,
                        confidence=0.9,
                        evidence_text=_evidence_snippet(resume_text, alias_text),
                        is_required=False,
                        is_core=category in {"Platform", "Cloud", "Data", "Search", "AI/ML", "Backend"},
                    )
                )
                break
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
    normalized = f" {resume_text.lower()} "
    skill_set = set(skill_names)
    scored: list[tuple[int, str]] = []
    for role, keywords in ROLE_RULES.items():
        score = sum(3 if keyword.strip() in normalized[:500].lower() else 1 for keyword in keywords if keyword in normalized)
        score += len(skill_set & ROLE_SKILL_HINTS.get(role, set()))
        if score > 0:
            scored.append((score, role))
    if not scored and skill_names:
        scored.append((1, "Backend Engineering"))
    return [role for _, role in sorted(scored, key=lambda item: (-item[0], item[1]))[:3]]


def _extract_pdf_text(content: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content), strict=False)
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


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
