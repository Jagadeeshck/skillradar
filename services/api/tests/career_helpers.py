"""Synthetic resumes only. No real person's data."""
from __future__ import annotations
from app.models import ResumeProfile
ES_ENGINEER_TEXT = """Alex Example
Senior Elasticsearch Engineer, Northwind Search (2021 - present)
- Tuned relevance and BM25 scoring for a full-text search platform on Elasticsearch, cutting zero-result queries by 30%.
- Designed index mappings and analyzers, and wrote Query DSL for autocomplete across 40 million documents.
- Built Kibana dashboards for observability, with APM tracing and OpenTelemetry to monitor search latency, and set up alerting on SLOs.
- Ran Elasticsearch clusters on Kubernetes; shipped logs with Logstash and Filebeat into the Elastic Stack.
- Wrote SIEM detection rules in Elastic Security and ran threat hunting exercises with the SOC.
- Reviewed SIEM alerts and tuned detection rules against MITRE ATT&CK for security analytics.
- Streamed events through Kafka and Apache Spark jobs into Elasticsearch for analytics, with Airflow for ETL.
- Prototyped vector search with embeddings and hybrid search, and a reranking step for semantic search.
Elasticsearch Consultant, Contoso Data (2018 - 2021)
- Migrated Solr to OpenSearch and Elasticsearch, writing Lucene analyzers.
Education: BSc Computer Science
"""
ES_TITLES = ["Senior Elasticsearch Engineer", "Elasticsearch Consultant"]
FRONTEND_TEXT = """Sam Example
Frontend Developer, Fabrikam (2020 - present)
- Built React and TypeScript interfaces with Next.js, HTML and CSS, with accessibility fixes for WCAG.
- Wrote Jest tests and tuned Webpack builds with Tailwind CSS.
Education: BSc Design
"""
def make_text_resume(db, user, text, titles, skills=("Elasticsearch",), seniority="Senior"):  # type: ignore[no-untyped-def]
    resume = ResumeProfile(owner_user_id=user.id, original_filename="resume.txt", extracted_text=text, extracted_skills=list(skills), target_roles=[], titles=list(titles), seniority=seniority)
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return resume
