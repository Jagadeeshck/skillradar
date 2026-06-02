from __future__ import annotations

import re
from dataclasses import dataclass

SKILL_KEYWORDS: dict[str, list[str]] = {
    "Java": ["java", "spring", "jvm"],
    "Go": ["golang", " go "],
    "Python": ["python", "django", "fastapi"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Docker": ["docker", "container"],
    "Terraform": ["terraform", "iac"],
    "Ansible": ["ansible"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure"],
    "GCP": ["gcp", "google cloud"],
    "Elasticsearch": ["elasticsearch", "elastic search"],
    "OpenSearch": ["opensearch", "open search"],
    "Kibana": ["kibana"],
    "Logstash": ["logstash"],
    "Kafka": ["kafka"],
    "Spark": ["spark", "pyspark"],
    "Snowflake": ["snowflake"],
    "Databricks": ["databricks"],
    "MLOps": ["mlops", "model deployment", "feature store"],
    "SRE": ["sre", "site reliability"],
    "DevOps": ["devops", "ci/cd", "platform automation"],
    "Observability": ["observability", "monitoring", "tracing", "metrics"],
    "Security": ["security", "appsec", "devsecops", "threat"],
}

ROLE_FAMILY_KEYWORDS: dict[str, list[str]] = {
    "Search/Elasticsearch/OpenSearch": ["elasticsearch", "opensearch", "search platform", "kibana", "logstash"],
    "MLOps/AI Platform": ["mlops", "ai platform", "model serving", "llmops", "feature store"],
    "Data Engineering": ["data engineering", "spark", "snowflake", "databricks", "etl", "pipeline"],
    "DevOps/SRE": ["sre", "devops", "incident", "reliability", "on-call"],
    "Platform Engineering": ["platform engineering", "developer platform", "internal developer platform", "kubernetes"],
    "Security Engineering": ["security engineering", "devsecops", "appsec", "cloud security"],
    "Backend Engineering": ["backend", "api", "microservices", "distributed systems"],
}

CORE_CONTEXT = ["own", "lead", "design", "build", "architect", "major", "core", "primary"]
IMPORTANT_CONTEXT = ["required", "must have", "strong", "production", "hands-on"]
SUPPORTING_CONTEXT = ["nice to have", "plus", "bonus", "familiarity"]


@dataclass(frozen=True)
class SkillSignal:
    name: str
    relevance: int
    confidence: float
    evidence_text: str
    is_required: bool
    is_core: bool


@dataclass(frozen=True)
class ClassificationResult:
    role_family: str
    skillradar_score: int
    skills: list[SkillSignal]


class RuleBasedClassifier:
    """Simple deterministic classifier for the first MVP iteration.

    Relevance scale: 0 no signal, 1 mentioned only, 2 supporting tool,
    3 important part of stack, 4 major responsibility, 5 core role.
    """

    def classify(self, title: str, description: str) -> ClassificationResult:
        text = f"{title}\n{description}"
        text_lower = f" {text.lower()} "
        skills = [signal for skill in SKILL_KEYWORDS if (signal := self._detect_skill(skill, text_lower))]
        role_family = self._role_family(text_lower)
        score = min(100, sum(signal.relevance * 7 for signal in skills))
        return ClassificationResult(role_family=role_family, skillradar_score=score, skills=skills)

    def _detect_skill(self, skill: str, text_lower: str) -> SkillSignal | None:
        for keyword in SKILL_KEYWORDS[skill]:
            match = re.search(re.escape(keyword), text_lower)
            if not match:
                continue
            evidence = self._evidence(text_lower, match.start(), match.end())
            relevance = self._relevance(evidence)
            return SkillSignal(
                name=skill,
                relevance=relevance,
                confidence=min(1.0, 0.45 + (relevance * 0.1)),
                evidence_text=evidence.strip(),
                is_required=relevance >= 3,
                is_core=relevance >= 5,
            )
        return None

    def _role_family(self, text_lower: str) -> str:
        for role_family, keywords in ROLE_FAMILY_KEYWORDS.items():
            if any(keyword in text_lower for keyword in keywords):
                return role_family
        return "General Software Engineering"

    def _relevance(self, evidence: str) -> int:
        if any(token in evidence for token in CORE_CONTEXT):
            return 5
        if any(token in evidence for token in IMPORTANT_CONTEXT):
            return 4
        if any(token in evidence for token in SUPPORTING_CONTEXT):
            return 2
        return 1

    def _evidence(self, text_lower: str, start: int, end: int) -> str:
        return text_lower[max(0, start - 90) : min(len(text_lower), end + 90)]
