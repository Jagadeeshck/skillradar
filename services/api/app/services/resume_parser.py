from app.schemas import ResumeAnalyseResponse

KNOWN_SKILLS = [
    "Java",
    "Go",
    "Python",
    "Kubernetes",
    "Docker",
    "Terraform",
    "Ansible",
    "AWS",
    "Azure",
    "GCP",
    "Elasticsearch",
    "OpenSearch",
    "Kafka",
    "Snowflake",
    "Databricks",
    "MLOps",
    "SRE",
    "DevOps",
    "Observability",
    "Security",
]


class ResumeParser:
    def analyse(self, resume_text: str) -> ResumeAnalyseResponse:
        raise NotImplementedError


class BasicResumeParser(ResumeParser):
    """Temporary local parser until document extraction and LLM enrichment are added."""

    def analyse(self, resume_text: str) -> ResumeAnalyseResponse:
        lower_text = resume_text.lower()
        extracted = [skill for skill in KNOWN_SKILLS if skill.lower() in lower_text]
        summary = resume_text.strip().replace("\n", " ")[:240]
        return ResumeAnalyseResponse(summary=summary or "Resume text received.", extracted_skills=extracted)
