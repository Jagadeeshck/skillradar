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
    "Go": ("Language", ("golang",)),
    "Java": ("Language", ("java",)),
    "Rust": ("Language", ("rustlang",)),
    "Swift": ("Language", ("swiftui",)),
    "R": ("Language", ("rstudio", "tidyverse")),
    "C": ("Language", ()),
    "C++": ("Language", ("c++",)),
    "C#": ("Language", ("c#", "csharp")),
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
    "Spark": ("Data", ("pyspark", "apache spark")),
    "Databricks": ("Data", ("databricks",)),
    "dbt": ("Data", ("dbt",)),
    "Airflow": ("Data", ("airflow",)),
    "React": ("Frontend", ("reactjs", "react.js", "next.js", "nextjs")),
    "FastAPI": ("Backend", ("fastapi",)),
    "Machine Learning": ("AI/ML", ("machine learning", "model training")),
    "LLM": ("AI/ML", ("llm", "large language model", "generative ai")),
    "MLOps": ("AI/ML", ("mlops", "model deployment", "model serving")),
    "Kibana": ("Observability", ("kibana",)),
    "Logstash": ("Observability", ("logstash",)),
    "Splunk": ("Security", ("splunk",)),
    "SIEM": ("Security", ("siem", "security information and event management")),
    "OpenTelemetry": ("Observability", ("opentelemetry", "otel")),
    "Prometheus": ("Observability", ("prometheus",)),
    "Grafana": ("Observability", ("grafana",)),
    "Datadog": ("Observability", ("datadog",)),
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


# Ambiguous skills: the alias is also an ordinary English word or a common letter. They match only
# case-sensitively, with technical context, and without a known non-technical phrase.
AMBIGUOUS_ALIASES: dict[str, tuple[str, ...]] = {
    "Go": ("Go",),
    "R": ("R",),
    "C": ("C",),
    "Rust": ("Rust",),
    "Swift": ("Swift",),
    "Spark": ("Spark",),
    "React": ("React",),
    "Machine Learning": ("ML",),
    "LLM": ("RAG",),
}
_NEGATIVES: dict[str, tuple[str, str]] = {
    # skill: (regex on the 20 characters before, regex on the 30 characters after), both case-insensitive
    "Go": (r"\bto\s+$", r"^\s+(to|the|live|home)\b"),
    "R": (r"(?!)", r"^\s+(and|&)\s+d\b"),
    "C": (r"\bvitamin\s+$", r"^\s+(suite|level)\b"),
    "Rust": (r"(?!)", r"(?!)"),
    "Swift": (r"(?!)", r"^\s+(response|action|resolution|decision|turnaround|delivery)\b"),
    "Spark": (r"(?!)", r"^\s+(joy|interest|curiosity|ideas|creativity|innovation|change|growth|conversation)\b"),
    "React": (r"(?!)", r"^\s+(to|quickly|fast|rapidly|positively|calmly|well)\b"),
    "Machine Learning": (r"(?!)", r"(?!)"),
    "LLM": (r"(?!)", r"^\s+(status|rating|report|dashboard|traffic)\b"),
}
_CONTEXT_BEFORE = re.compile(
    r"(experience\s+(in|with|of|using)|proficien\w*\s+(in|with)|knowledge\s+of|skilled\s+in|expertise\s+(in|with)"
    r"|programming|languages?:?|written\s+in|fluen\w*\s+in|skills?:|stack:|golang\s*/|coding\s+in|using)\W*(?:\w+\W+){0,2}$",
    re.IGNORECASE,
)
_CONTEXT_AFTER = re.compile(
    r"^\s*(/\s*golang|\(\s*golang|(developers?|engineers?|programm\w*|language|code|codebase|jobs?|pipelines?"
    r"|applications?|frameworks?|librar\w+|stack|clusters?|streaming|sql|services?|systems?|microservices?|backend)\b)",
    re.IGNORECASE,
)
_NEGATIVE_CORROSION = re.compile(r"corros|oxid|\bsteel\b|\biron\b", re.IGNORECASE)
_BOUNDARY_BEFORE = r"(?<![A-Za-z0-9+#.&-])"
_BOUNDARY_AFTER = r"(?![A-Za-z0-9+#&-]|\.[A-Za-z0-9])"
_PLAIN_BEFORE = r"(?<![a-z0-9+#.])"
_PLAIN_AFTER = r"(?![a-z0-9+#])"
_CONTEXT_WINDOW = 60


def _unambiguous_terms(exclude: str) -> re.Pattern[str]:
    aliases = sorted(
        {alias.strip() for name, (_, names) in SKILL_CATALOG.items() if name != exclude for alias in names},
        key=len,
        reverse=True,
    )
    return re.compile(_PLAIN_BEFORE + "(?:" + "|".join(re.escape(alias) for alias in aliases) + ")" + _PLAIN_AFTER)


_TERM_PATTERNS: dict[str, re.Pattern[str]] = {}


def _has_tech_context(name: str, text: str, start: int, end: int, in_title: bool) -> bool:
    if in_title:
        return True
    if _CONTEXT_BEFORE.search(text[max(0, start - 40) : start]) or _CONTEXT_AFTER.match(text[end : end + 40]):
        return True
    pattern = _TERM_PATTERNS.get(name)
    if pattern is None:
        pattern = _TERM_PATTERNS[name] = _unambiguous_terms(name)
    window = (text[max(0, start - _CONTEXT_WINDOW) : start] + " | " + text[end : end + _CONTEXT_WINDOW]).lower()
    return pattern.search(window) is not None


def _is_negative(name: str, text: str, start: int, end: int) -> bool:
    before_re, after_re = _NEGATIVES.get(name, (r"(?!)", r"(?!)"))
    if re.search(before_re, text[max(0, start - 20) : start], re.IGNORECASE):
        return True
    if re.search(after_re, text[end : end + 30], re.IGNORECASE):
        return True
    if name == "Rust" and _NEGATIVE_CORROSION.search(text[max(0, start - 40) : end + 40]):
        return True
    return False


def _sentence_at(text: str, position: int) -> str:
    cursor = 0
    for splitter in re.finditer(r"(?<=[.!?])\s+|\n+", text):
        if splitter.start() >= position:
            break
        cursor = splitter.end()
    end = re.search(r"(?<=[.!?])\s+|\n+", text[position:])
    segment = text[cursor : position + end.start()] if end else text[cursor:]
    return segment.strip()[:300]


def match_skill(name: str, text: str, title: str = "") -> str | None:
    """Return the evidence sentence when `name` is really mentioned in `text`, else None.

    `text` must start with `title` when a title is given (job text is "title\\ndescription").
    Unambiguous aliases match anywhere, case-insensitively. Ambiguous ones follow the policy above.
    """
    lowered = text.lower()
    for alias in SKILL_CATALOG[name][1]:
        alias_text = alias.strip()
        found = re.search(_PLAIN_BEFORE + re.escape(alias_text) + _PLAIN_AFTER, lowered)
        if found:
            return _sentence_at(text, found.start())
    for alias in AMBIGUOUS_ALIASES.get(name, ()):
        pattern = re.compile(_BOUNDARY_BEFORE + re.escape(alias) + _BOUNDARY_AFTER)
        for found in pattern.finditer(text):
            start, end = found.span()
            if _is_negative(name, text, start, end):
                continue
            if _has_tech_context(name, text, start, end, in_title=bool(title) and start < len(title)):
                return _sentence_at(text, start)
    return None


def role_keyword_hit(keyword: str, text: str, title: str = "") -> bool:
    """Word-boundary match for a role keyword; 'go' goes through the ambiguity policy."""
    if keyword.strip().lower() == "go":
        return match_skill("Go", text, title) is not None
    pattern = r"(?<![a-z0-9])" + re.escape(keyword.strip().lower()) + r"s?(?![a-z0-9])"
    return re.search(pattern, text.lower()) is not None

CORE_CATEGORIES = {"Platform", "Cloud", "Data", "Search", "AI/ML", "Backend"}


def classify_job(title: str, description: str) -> JobClassification:
    with capture_span("job classification", "skillradar.classifier"):
        text = f"{title}\n{description}"
        skills = [_extract_skill(name, category, text, title) for name, (category, _aliases) in SKILL_CATALOG.items()]
        extracted = sorted((skill for skill in skills if skill is not None), key=lambda item: (-item.is_core, item.name))
        role_family = _classify_role_family(title, text, extracted)
        skillradar_score = _score_job(extracted, role_family)
        return JobClassification(skills=extracted, role_family=role_family, skillradar_score=skillradar_score)


def _extract_skill(name: str, category: str, text: str, title: str) -> ExtractedSkill | None:
    evidence = match_skill(name, text, title)
    if evidence is None:
        return None
    required = bool(re.search(r"\b(required|must have|need|proficiency|required skills)\b", evidence.lower()))
    return ExtractedSkill(
        name=name,
        category=category,
        confidence=0.95 if required else 0.82,
        evidence_text=evidence,
        is_required=required,
        is_core=category in CORE_CATEGORIES,
    )

def _evidence_snippet(text: str, alias: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    alias_pattern = re.compile(re.escape(alias), re.IGNORECASE)
    for sentence in sentences:
        if alias_pattern.search(sentence):
            return sentence.strip()[:300]
    return text.strip()[:300]


def _classify_role_family(title: str, text: str, extracted_skills: list[ExtractedSkill]) -> str:
    skill_categories = {skill.category for skill in extracted_skills}
    best_family = "Software Engineering"
    best_score = 0
    for family, keywords in ROLE_RULES:
        score = sum(3 if role_keyword_hit(keyword, title, title) else 1 for keyword in keywords if role_keyword_hit(keyword, text, title))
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
