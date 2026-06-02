from __future__ import annotations

from datetime import date, timedelta

SAMPLE_JOBS: list[dict[str, object]] = [
    {
        "company_name": "Northstar Cloud",
        "title": "Senior Platform Engineer",
        "description": "Build Kubernetes platforms with Terraform, AWS, Docker, and CI/CD. Required experience operating production infrastructure and developer tooling.",
        "city": "Austin",
        "country": "US",
        "remote_policy": "Remote",
        "role_family": None,
        "apply_url": "https://careers.example.com/northstar-platform",
    },
    {
        "company_name": "Atlas Search",
        "title": "Search Relevance Engineer",
        "description": "Improve ranking and retrieval systems using Elasticsearch, OpenSearch, Python, and LLM-assisted relevance evaluation.",
        "city": "New York",
        "country": "US",
        "remote_policy": "Hybrid",
        "apply_url": "https://careers.example.com/atlas-search-relevance",
    },
    {
        "company_name": "Lakehouse Labs",
        "title": "Data Platform Engineer",
        "description": "Own Spark, Databricks, Airflow, dbt, Kafka, and PostgreSQL pipelines for analytics and product data teams.",
        "city": "San Francisco",
        "country": "US",
        "remote_policy": "Hybrid",
        "apply_url": "https://careers.example.com/lakehouse-data-platform",
    },
    {
        "company_name": "Helio AI",
        "title": "MLOps Engineer",
        "description": "Deploy machine learning models with Python, Kubernetes, AWS, Docker, and model serving workflows for generative AI products.",
        "city": "Seattle",
        "country": "US",
        "remote_policy": "Remote",
        "apply_url": "https://careers.example.com/helio-mlops",
    },
    {
        "company_name": "FinGrid",
        "title": "Backend Engineer, Payments",
        "description": "Design APIs and microservices in Go and Java with PostgreSQL, Kafka, Docker, and AWS for high-volume payment systems.",
        "city": "Chicago",
        "country": "US",
        "remote_policy": "On-site",
        "apply_url": "https://careers.example.com/fingrid-backend",
    },
    {
        "company_name": "Frontier Health",
        "title": "Full Stack TypeScript Engineer",
        "description": "Build patient-facing features with TypeScript, React, Next.js, FastAPI, SQL, and secure cloud deployment practices.",
        "city": "Boston",
        "country": "US",
        "remote_policy": "Hybrid",
        "apply_url": "https://careers.example.com/frontier-full-stack",
    },
    {
        "company_name": "Nimbus Retail",
        "title": "Cloud Data Engineer",
        "description": "Create ELT pipelines using Python, SQL, dbt, Airflow, Spark, and GCP. Must have strong analytics engineering fundamentals.",
        "city": "Denver",
        "country": "US",
        "remote_policy": "Remote",
        "apply_url": "https://careers.example.com/nimbus-data",
    },
    {
        "company_name": "SignalWorks",
        "title": "Site Reliability Engineer",
        "description": "Operate Kubernetes and Terraform infrastructure across Azure and AWS with CI/CD, Docker, observability, and incident response.",
        "city": "Toronto",
        "country": "CA",
        "remote_policy": "Remote",
        "apply_url": "https://careers.example.com/signalworks-sre",
    },
    {
        "company_name": "Civic Analytics",
        "title": "Analytics Engineer",
        "description": "Partner with data teams using SQL, PostgreSQL, dbt, Python, and Airflow to deliver trusted civic data products.",
        "city": "London",
        "country": "UK",
        "remote_policy": "Hybrid",
        "apply_url": "https://careers.example.com/civic-analytics-engineer",
    },
    {
        "company_name": "Vector Robotics",
        "title": "Machine Learning Infrastructure Engineer",
        "description": "Scale model training and deployment with Python, Kubernetes, Spark, MLOps, AWS, and CI/CD for robotics perception systems.",
        "city": "Pittsburgh",
        "country": "US",
        "remote_policy": "On-site",
        "apply_url": "https://careers.example.com/vector-ml-infra",
    },
]


def sample_jobs() -> list[dict[str, object]]:
    today = date.today()
    jobs: list[dict[str, object]] = []
    for index, job in enumerate(SAMPLE_JOBS):
        jobs.append({**job, "posted_date": today - timedelta(days=index + 1), "employment_type": "Full-time", "status": "open"})
    return jobs
