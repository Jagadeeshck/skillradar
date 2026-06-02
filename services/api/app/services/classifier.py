from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.apm import capture_span


@dataclass(frozen=True)
class ExtractedSkill:
    name: str
    category: str
    confidence: float
    evidence_text: str
    is_required: bool
    is_core: bool


@dataclass(frozen=True)
class JobClassification:
    skills: list[ExtractedSkill]
    role_family: str
    skillradar_score: int


SKILL_CATALOG: dict[str, tuple[str, tuple[str, ...]]] = {
    "Python": ("Language", ("python",)),
    "TypeScript": ("Language", ("typescript", "type script")),
    "JavaScript": ("Language", ("javascript", "node.js", "nodejs")),
    "Go": ("Language", ("golang", " go ")),
    "Java": ("Language", ("java",)),
    "SQL": ("Data", ("sql", "postgresql", "postgres", "mysql")),
    "PostgreSQL": ("Data", ("postgresql", "postgres")),
    "Elasticsearch": ("Search", ("elasticsearch", "elastic search")),
    "OpenSearch": ("Search", ("opensearch", "open search")),
    "Kubernetes": ("Platform", ("kubernetes", "k8s")),
    "Docker": ("Platform", ("docker", "containers", "containerization")),
    "Terraform": ("Platform", ("terraform", "infrastructure as code", "iac")),
    "AWS": ("Cloud", ("aws", "amazon web services")),
    "Azure": ("Cloud", ("azure",)),
    "GCP": ("Cloud", ("gcp", "google cloud")),
    "Kafka": ("Data", ("kafka",)),
    "Spark": ("Data", ("spark", "pyspark")),
    "Databricks": ("Data", ("databricks",)),
    "dbt": ("Data", ("dbt",)),
    "Airflow": ("Data", ("airflow",)),
    "React": ("Frontend", ("react", "next.js", "nextjs")),
    "FastAPI": ("Backend", ("fastapi",)),
    "Machine Learning": ("AI/ML", ("machine learning", " ml ", "model training")),
    "LLM": ("AI/ML", ("llm", "large language model", "generative ai", "rag")),
    "MLOps": ("AI/ML", ("mlops", "model deployment", "model serving")),
    "CI/CD": ("Platform", ("ci/cd", "continuous integration", "github actions")),
}

ROLE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("AI/ML Engineering", ("machine learning", "ml engineer", "llm", "generative ai", "mlops", "model")),
    ("Data Engineering", ("data engineer", "data platform", "spark", "databricks", "airflow", "dbt", "etl")),
    ("Search Engineering", ("search", "elasticsearch", "opensearch", "relevance", "ranking")),
    ("Platform Engineering", ("platform", "kubernetes", "terraform", "infrastructure", "sre", "devops")),
    ("Backend Engineering", ("backend", "api", "microservice", "fastapi", "java", "go")),
    ("Frontend Engineering", ("frontend", "front-end", "react", "next.js", "typescript")),
)

CORE_CATEGORIES = {"Platform", "Cloud", "Data", "Search", "AI/ML", "Backend"}


def classify_job(title: str, description: str) -> JobClassification:
    with capture_span("job classification", "skillradar.classifier"):
        text = f"{title}\n{description}"
        normalized = f" {text.lower()} "
        skills = [_extract_skill(name, category, aliases, text, normalized) for name, (category, aliases) in SKILL_CATALOG.items()]
        extracted = sorted((skill for skill in skills if skill is not None), key=lambda item: (-item.is_core, item.name))
        role_family = _classify_role_family(title, description, normalized, extracted)
        skillradar_score = _score_job(extracted, role_family)
        return JobClassification(skills=extracted, role_family=role_family, skillradar_score=skillradar_score)


def _extract_skill(
    name: str, category: str, aliases: tuple[str, ...], original_text: str, normalized_text: str
) -> ExtractedSkill | None:
    for alias in aliases:
        if re.search(rf"(?<![a-z0-9+#.]){re.escape(alias.strip())}(?![a-z0-9+#.])", normalized_text):
            evidence = _evidence_snippet(original_text, alias.strip())
            required = bool(re.search(r"\b(required|must have|need|proficiency|required skills)\b", evidence.lower()))
            is_core = category in CORE_CATEGORIES
            return ExtractedSkill(
                name=name,
                category=category,
                confidence=0.95 if required else 0.82,
                evidence_text=evidence,
                is_required=required,
                is_core=is_core,
            )
    return None


def _evidence_snippet(text: str, alias: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    alias_pattern = re.compile(re.escape(alias), re.IGNORECASE)
    for sentence in sentences:
        if alias_pattern.search(sentence):
            return sentence.strip()[:300]
    return text.strip()[:300]


def _classify_role_family(
    title: str, description: str, normalized_text: str, extracted_skills: list[ExtractedSkill]
) -> str:
    title_text = f" {title.lower()} "
    skill_categories = {skill.category for skill in extracted_skills}
    best_family = "Software Engineering"
    best_score = 0
    for family, keywords in ROLE_RULES:
        score = sum(3 if keyword in title_text else 1 for keyword in keywords if keyword in normalized_text)
        if family == "AI/ML Engineering" and "AI/ML" in skill_categories:
            score += 2
        if family == "Data Engineering" and "Data" in skill_categories:
            score += 2
        if family == "Search Engineering" and "Search" in skill_categories:
            score += 2
        if family == "Platform Engineering" and ("Platform" in skill_categories or "Cloud" in skill_categories):
            score += 2
        if score > best_score:
            best_family = family
            best_score = score
    return best_family


def _score_job(skills: list[ExtractedSkill], role_family: str) -> int:
    core_count = sum(1 for skill in skills if skill.is_core)
    category_count = len({skill.category for skill in skills})
    required_count = sum(1 for skill in skills if skill.is_required)
    role_bonus = 10 if role_family != "Software Engineering" else 4
    score = 30 + min(core_count * 8, 40) + min(category_count * 5, 20) + min(required_count * 4, 10) + role_bonus
    return max(0, min(100, score))
