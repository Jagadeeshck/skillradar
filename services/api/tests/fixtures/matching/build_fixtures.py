"""Regenerates jobs.json and labels.json from the tables below. Run from services/api: PYTHONPATH=. python tests/fixtures/matching/build_fixtures.py

Every company, person and job is synthetic. The output is committed, so the tests never depend on this script.
Grading rule (see docs/matching-quality.md): a job is graded against a resume's expected role family and level.
  grade 2: family is a primary family for the resume and the job level is within one step of the resume level
  grade 1: family is primary and the level is two steps away, or the family is an adjacent one within one step
  grade 0: everything else, and every deliberate distractor listed for that resume
"""
from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEVEL_NAME = {1: "Graduate", 2: "Junior", 3: "Mid", 4: "Senior", 5: "Lead", 6: "Principal"}
LEVEL_PREFIX = {1: "Graduate ", 2: "Junior ", 3: "", 4: "Senior ", 5: "Lead ", 6: "Principal "}
YEARS = {1: 0, 2: 1, 3: 3, 4: 5, 5: 7, 6: 10}
COMPANIES = [
    "Aldermoor Systems", "Bluefern Labs", "Cinder Analytics", "Driftwood Cloud", "Emberly Retail", "Fathom Data", "Gannet Software",
    "Harrowgate Bank", "Ironbridge Health", "Juniper Mobility", "Kestrel Energy", "Larkspur Games", "Marlowe Media", "Nettlefield Travel",
    "Oakhaven Insurance", "Pinewick Logistics", "Quarrystone Security", "Rookery Payments", "Saltmarsh Education", "Thistledown Foods",
    "Umberfield Telecom", "Vantage Row", "Wexcombe Robotics", "Yarrowbrook Energy", "Zephyrine Apps", "Ashgrove Cloud", "Brackenridge AI", "Copperleaf Data",
]
PLACES = [("GB", "London"), ("GB", "Manchester"), ("GB", "Bristol"), ("GB", "Edinburgh"), ("IE", "Dublin"), ("DE", "Berlin"), ("NL", "Amsterdam"), ("FR", "Paris")]
MODES = [("remote", "Remote"), ("hybrid", "Hybrid"), ("onsite", "On-site")]

# family -> (blurb, [(title noun, core, required, nice, levels)])
FAMILIES: dict[str, tuple[str, list[tuple[str, list[str], list[str], list[str], list[int]]]]] = {
    "search-engineer": ("own the search stack behind our product: indexing, queries and relevance", [
        ("Search Engineer", ["Elasticsearch", "OpenSearch"], ["Python"], ["Kibana", "Logstash"], [2, 3, 4, 5]),
        ("Elasticsearch Engineer", ["Elasticsearch"], ["Python", "Kafka"], ["Kibana", "Docker"], [3, 4, 4, 6]),
        ("Search Relevance Engineer", ["Elasticsearch"], ["Python"], ["Machine Learning", "OpenSearch"], [3, 4, 5]),
    ]),
    "ai-search-engineer": ("build semantic and hybrid retrieval for AI features", [
        ("AI Search Engineer", ["Elasticsearch", "LLM"], ["Python", "Machine Learning"], ["OpenSearch", "MLOps"], [3, 4, 5]),
        ("Retrieval Engineer", ["Elasticsearch", "Machine Learning"], ["Python"], ["LLM", "Kafka"], [3, 4, 4, 6]),
        ("Relevance Engineer", ["Elasticsearch"], ["Python", "Machine Learning"], ["LLM"], [4, 5]),
    ]),
    "observability-engineer": ("build the monitoring, logging and tracing that teams rely on", [
        ("Observability Engineer", ["OpenTelemetry", "Prometheus"], ["Kubernetes"], ["Grafana", "Datadog"], [2, 3, 4, 5]),
        ("Monitoring Engineer", ["Prometheus", "Grafana"], ["Docker"], ["Elasticsearch", "Kibana"], [2, 3, 4]),
        ("APM Engineer", ["Elasticsearch", "OpenTelemetry"], ["Kibana"], ["Logstash", "Datadog"], [3, 4, 4, 6]),
    ]),
    "siem-engineer": ("build detections and log pipelines for the security operations team", [
        ("SIEM Engineer", ["SIEM", "Splunk"], ["Python"], ["Elasticsearch", "Kibana"], [2, 3, 4, 5]),
        ("Detection Engineer", ["SIEM", "Elasticsearch"], ["Python"], ["Splunk", "Logstash"], [3, 4, 4]),
        ("Security Analytics Engineer", ["Splunk", "Elasticsearch"], ["SQL"], ["Kibana", "Kafka"], [3, 4, 5]),
    ]),
    "data-engineer": ("build the pipelines and platforms that move and store our data", [
        ("Data Engineer", ["Kafka", "Spark", "Airflow"], ["SQL", "Python"], ["dbt", "Databricks"], [2, 3, 3, 4, 5]),
        ("Big Data Engineer", ["Spark", "Kafka"], ["Python"], ["Elasticsearch", "AWS"], [3, 4, 4, 6]),
        ("Data Platform Engineer", ["Airflow", "dbt"], ["SQL"], ["Kubernetes", "Databricks"], [3, 4, 5]),
    ]),
    "ml-engineer": ("train, evaluate and ship machine learning models", [
        ("Machine Learning Engineer", ["Machine Learning", "Python"], ["MLOps"], ["Kubernetes", "Docker"], [2, 3, 4, 5]),
        ("MLOps Engineer", ["MLOps", "Kubernetes"], ["Python", "Docker"], ["Machine Learning", "AWS"], [3, 4, 4]),
        ("Applied AI Engineer", ["LLM", "Python"], ["Machine Learning"], ["MLOps", "FastAPI"], [3, 4, 6]),
    ]),
    "backend-engineer": ("build the services and APIs behind our product", [
        ("Backend Engineer", ["Python", "PostgreSQL"], ["FastAPI", "SQL"], ["Docker", "AWS"], [1, 2, 2, 3, 3, 4, 5]),
        ("Java Developer", ["Java"], ["SQL", "PostgreSQL"], ["Kafka", "Docker"], [2, 3, 3, 4, 4, 5]),
        ("Software Engineer", ["Python", "Go"], ["PostgreSQL"], ["Kubernetes", "CI/CD"], [2, 3, 3, 4, 5, 6]),
        ("API Developer", ["C#", "SQL"], ["Azure"], ["Docker", "CI/CD"], [2, 3, 4]),
    ]),
    "platform-sre": ("run the infrastructure and delivery pipelines other engineers build on", [
        ("Site Reliability Engineer", ["Kubernetes", "Terraform"], ["AWS", "CI/CD"], ["Prometheus", "Grafana"], [3, 4, 4, 5]),
        ("DevOps Engineer", ["Docker", "CI/CD"], ["Terraform", "AWS"], ["Kubernetes", "Python"], [2, 3, 4]),
        ("Platform Engineer", ["Kubernetes", "Terraform", "Docker"], ["CI/CD"], ["Prometheus", "Go"], [3, 4, 5, 6]),
    ]),
    "cloud-engineer": ("design and run our systems on a public cloud", [
        ("Cloud Engineer", ["AWS", "Terraform"], ["Kubernetes"], ["Docker", "Python"], [2, 3, 4]),
        ("Azure Cloud Engineer", ["Azure", "Terraform"], ["Kubernetes"], ["CI/CD", "Docker"], [3, 4, 5]),
        ("GCP Cloud Architect", ["GCP", "Terraform"], ["Kubernetes"], ["Docker", "Python"], [4, 5, 6]),
    ]),
    "frontend-engineer": ("build the parts of our web product that customers see and use", [
        ("Frontend Engineer", ["React", "TypeScript", "JavaScript"], [], ["Docker"], [1, 2, 2, 3, 3, 4, 5]),
        ("Frontend Developer", ["React", "JavaScript"], ["TypeScript"], [], [2, 3, 3, 4, 4]),
        ("UI Engineer", ["React", "TypeScript"], ["JavaScript"], ["CI/CD"], [2, 3, 4, 5]),
    ]),
    "analyst-engineer": ("turn data into reports, dashboards and decisions", [
        ("Data Analyst", ["SQL"], ["Python"], ["Kibana", "dbt"], [1, 2, 3, 3, 4]),
        ("Analytics Engineer", ["SQL", "dbt"], ["Python"], ["Airflow", "Databricks"], [3, 4, 5]),
        ("BI Developer", ["SQL"], ["Python"], ["Databricks"], [2, 3, 4]),
    ]),
    "solutions-engineer": ("help customers adopt and run our product, from onboarding to escalations", [
        ("Technical Support Engineer", ["SQL"], ["Docker"], ["Elasticsearch", "Kibana"], [2, 2, 3, 3, 4]),
        ("Support Engineer", ["Python", "SQL"], ["Docker"], ["Kubernetes", "Elasticsearch"], [2, 3, 3, 4]),
        ("Customer Engineer", ["AWS", "SQL"], ["Python"], ["Docker", "Kibana"], [3, 4, 4]),
        ("Implementation Engineer", ["SQL"], ["Python"], ["AWS"], [2, 3, 4]),
    ]),
    "qa-test": ("test our releases and keep defects out of production", [
        ("QA Engineer", ["Python"], ["SQL"], ["CI/CD"], [2, 3, 3, 4]),
        ("Test Analyst", ["SQL"], ["JavaScript"], ["Python"], [2, 2, 3, 4]),
        ("QA Automation Engineer", ["Python", "JavaScript"], ["CI/CD"], ["Docker", "Kubernetes"], [3, 3, 4, 4]),
    ]),
}

FAMILY_ROLE_TEXT = {
    "search-engineer": "Tune analyzers, mappings and ranking for the search that customers use daily.",
    "ai-search-engineer": "Combine embeddings, vector search and reranking with keyword retrieval.",
    "observability-engineer": "Roll out tracing, metrics and alerting and set service level objectives.",
    "siem-engineer": "Write detection rules, onboard log sources and reduce alert noise.",
    "data-engineer": "Design pipelines, own data quality and keep the warehouse reliable.",
    "ml-engineer": "Train, evaluate and deploy models and monitor them in production.",
    "backend-engineer": "Design APIs and services, write tests and review code with the team.",
    "platform-sre": "Operate clusters, automate delivery and be part of the on-call rotation.",
    "cloud-engineer": "Design landing zones, networking and infrastructure as code.",
    "frontend-engineer": "Build accessible interfaces, share components and test them.",
    "analyst-engineer": "Build dashboards and answer business questions with data.",
    "solutions-engineer": "Troubleshoot customer issues, write documentation and escalate defects.",
    "qa-test": "Plan and run tests, report defects and verify fixes before release.",
}

# Manager and director roles that belong to the backend family (the engineering manager resume targets these).
MANAGER_JOBS = [
    ("Engineering Manager, Payments Platform", 5, ["Java", "Kafka"], ["AWS", "CI/CD"], ["PostgreSQL"]),
    ("Engineering Manager, Core Services", 5, ["Python", "PostgreSQL"], ["AWS"], ["Kubernetes", "Kafka"]),
    ("Engineering Manager, Backend", 5, ["Java", "SQL"], ["Kafka"], ["Docker"]),
    ("Engineering Manager, Data Products", 5, ["Python", "Kafka"], ["SQL", "AWS"], ["Airflow"]),
    ("Senior Engineering Manager, Platform", 6, ["Java", "AWS"], ["Kubernetes"], ["Kafka", "CI/CD"]),
    ("Director of Engineering, Payments", 6, ["Java", "Kafka"], ["AWS"], ["PostgreSQL"]),
]

RESUMES = {
    # id: (expected family, level, family grades 2 (primary), family grades 1 (adjacent))
    "elasticsearch-search-engineer": ("search-engineer", 4, ["search-engineer", "ai-search-engineer", "observability-engineer"], ["siem-engineer", "data-engineer", "backend-engineer"]),
    "observability-sre": ("observability-engineer", 4, ["observability-engineer", "platform-sre"], ["cloud-engineer", "search-engineer", "siem-engineer"]),
    "data-engineer": ("data-engineer", 3, ["data-engineer"], ["analyst-engineer", "ml-engineer", "search-engineer", "backend-engineer"]),
    "frontend-developer": ("frontend-engineer", 3, ["frontend-engineer"], ["backend-engineer"]),
    "junior-career-changer": ("backend-engineer", 2, ["backend-engineer"], ["frontend-engineer", "analyst-engineer", "solutions-engineer", "qa-test"]),
    "senior-engineering-manager": ("backend-engineer", 5, ["backend-engineer"], ["platform-sre", "data-engineer", "search-engineer"]),
    "elasticsearch-engineer-old-frontend": ("search-engineer", 4, ["search-engineer", "ai-search-engineer", "observability-engineer"], ["siem-engineer", "data-engineer", "backend-engineer"]),
    "tool-lister-support-qa": ("solutions-engineer", 3, ["solutions-engineer", "qa-test"], ["analyst-engineer", "observability-engineer", "search-engineer"]),
}
ES = ["elasticsearch-search-engineer", "elasticsearch-engineer-old-frontend", "observability-sre"]
SENIORS = ["elasticsearch-search-engineer", "elasticsearch-engineer-old-frontend", "observability-sre", "data-engineer", "senior-engineering-manager", "tool-lister-support-qa"]
EVERYONE = list(RESUMES)


def job_text(title: str, company: str, blurb: str, role_text: str, level: int, core: list[str], required: list[str], nice: list[str]) -> str:
    must = [f"{YEARS[level]}+ years in a similar role" if YEARS[level] else "A degree or equivalent practical experience"]
    must += [f"Hands-on experience with {name}" for name in [*core, *required]]
    bonus = [f"Experience with {name}" for name in nice] or ["Experience in a regulated industry"]
    return (
        f"{company} is hiring a {title} to {blurb}.\n\nAbout the role\n{role_text}\n\n"
        "Requirements / Must have:\n" + "\n".join(f"- {line}" for line in must) + "\n\n"
        "Nice to have / Bonus:\n" + "\n".join(f"- {line}" for line in bonus) + "\n"
    )


def main() -> None:
    from app.services.classifier import classify_job

    rng = random.Random(20260214)
    jobs: list[dict] = []

    def add(title: str, family: str, level: int, core: list[str], required: list[str], nice: list[str], description: str | None = None,
            kind: str = "role", distractor_for: list[str] | None = None, seniority: str | None = None, level_for_grading: int | None = None) -> None:
        company = COMPANIES[len(jobs) % len(COMPANIES)]
        country, city = rng.choice(PLACES)
        mode, policy = rng.choice(MODES)
        blurb, _ = FAMILIES.get(family, ("support the business", []))
        text = description or job_text(title, company, blurb, FAMILY_ROLE_TEXT.get(family, "Work with the team."), level, core, required, nice)
        skills = (
            [{"name": n, "is_core": True, "is_required": True} for n in core]
            + [{"name": n, "is_core": False, "is_required": True} for n in required if n not in core]
            + [{"name": n, "is_core": False, "is_required": False} for n in nice if n not in core and n not in required]
        )
        jobs.append({
            "id": len(jobs) + 1, "title": title, "company": company, "description": text, "skills": skills,
            "role_family": classify_job(title, text).role_family, "seniority": seniority or LEVEL_NAME.get(level, "Mid"),
            "country_code": country, "city": city, "work_mode": mode, "remote_policy": policy,
            "meta": {"family": family, "level": level_for_grading or level, "kind": kind, "distractor_for": distractor_for or []},
        })

    for family, (_, variants) in FAMILIES.items():
        for noun, core, required, nice, levels in variants:
            for level in levels:
                add(f"{LEVEL_PREFIX[level]}{noun}", family, level, core, required, nice)
    for title, level, core, required, nice in MANAGER_JOBS:
        add(title, "backend-engineer", level, core, required, nice,
            description=f"{{c}} needs a {title} to lead a team of engineers.\n\nAbout the role\nHire and develop engineers, own delivery and partner with product.\n\nRequirements / Must have:\n- 7+ years in software engineering and 3+ years managing engineers\n"
            + "".join(f"- Hands-on background with {n}\n" for n in [*core, *required]) + "\nNice to have / Bonus:\n" + "".join(f"- Experience with {n}\n" for n in nice))
        jobs[-1]["description"] = jobs[-1]["description"].replace("{c}", jobs[-1]["company"])

    # Deliberate keyword-only distractors: the skills overlap with a resume, the work does not.
    add("Sales Engineer, Search Platform", "solutions-engineer", 4, ["Elasticsearch"], ["SQL"], ["Kibana"], kind="distractor",
        distractor_for=[*ES, "tool-lister-support-qa"],
        description="Run product demos of our Elasticsearch based search product for prospects and support the account executive through the sales cycle.\n\nRequirements / Must have:\n- 5+ years in pre-sales or sales engineering\n- Can explain Elasticsearch to buyers\n- Quota carrying experience\n\nNice to have / Bonus:\n- Kibana demo experience\n")
    add("Pre-sales Consultant, Elastic Stack", "solutions-engineer", 4, ["Elasticsearch", "Kibana"], ["SQL"], ["Logstash"], kind="distractor",
        distractor_for=[*ES, "tool-lister-support-qa"],
        description="Work with the sales team to scope customer proofs of concept for the Elastic Stack and write proposals.\n\nRequirements / Must have:\n- 5+ years in pre-sales\n- Elasticsearch and Kibana knowledge for demos\n- Strong presentation skills\n\nNice to have / Bonus:\n- Logstash\n")
    add("Solutions Engineer, Observability Sales", "solutions-engineer", 3, ["Prometheus", "Grafana"], ["Kubernetes"], ["Datadog"], kind="distractor",
        distractor_for=[*ES, "tool-lister-support-qa"],
        description="Support the sales team with demos of our observability product, answer security questionnaires and run trials.\n\nRequirements / Must have:\n- 3+ years in a customer facing technical role\n- Familiar with Prometheus, Grafana and Kubernetes at demo level\n\nNice to have / Bonus:\n- Datadog\n")
    add("Junior QA Analyst", "qa-test", 2, ["Kibana", "Elasticsearch"], ["SQL"], ["Python"], kind="distractor", distractor_for=ES,
        description="Run manual test cases and use Kibana to read log entries when a test fails.\n\nRequirements / Must have:\n- 1+ years in QA\n- Can read Kibana and Elasticsearch logs\n- SQL basics\n\nNice to have / Bonus:\n- Python scripting\n")
    add("QA Test Engineer, Logging Product", "qa-test", 3, ["Kibana", "Logstash"], ["Python"], ["Docker"], kind="distractor", distractor_for=ES,
        description="Test releases of our logging product and check dashboards in Kibana after each build.\n\nRequirements / Must have:\n- 3+ years in testing\n- Kibana and Logstash for test verification\n- Python test scripts\n\nNice to have / Bonus:\n- Docker\n")
    add("Marketing Analyst", "marketing", 3, ["SQL", "Python"], [], ["Kibana"], kind="distractor", distractor_for=EVERYONE,
        description="Measure campaign performance and report on conversion for the marketing team.\n\nRequirements / Must have:\n- 3+ years in marketing analytics\n- SQL and Python for reporting\n\nNice to have / Bonus:\n- Kibana dashboards\n")
    add("Marketing Data Analyst", "marketing", 2, ["SQL"], ["Python"], ["Databricks"], kind="distractor", distractor_for=EVERYONE,
        description="Analyse email and paid media data and present weekly results to the marketing lead.\n\nRequirements / Must have:\n- 1+ years in analytics\n- SQL and Python\n\nNice to have / Bonus:\n- Databricks\n")
    add("VP Engineering", "executive", 6, ["Elasticsearch", "AWS"], ["Kubernetes"], ["Kafka"], kind="distractor", distractor_for=EVERYONE, seniority="VP", level_for_grading=7,
        description="Lead the engineering organisation of 120 people, set technology strategy and own the engineering budget. Our search product runs on Elasticsearch on AWS.\n\nRequirements / Must have:\n- 15+ years in engineering, 8+ years leading managers\n- Board level communication\n\nNice to have / Bonus:\n- Experience with Elasticsearch, Kubernetes and Kafka platforms\n")
    add("Director of Engineering, Search Platform", "search-engineer", 6, ["Elasticsearch", "OpenSearch"], ["Python"], ["Kibana"], kind="distractor",
        distractor_for=[r for r in EVERYONE if r != "senior-engineering-manager"], seniority="Director", level_for_grading=7,
        description="Lead three teams that run our Elasticsearch and OpenSearch platform and own the budget and headcount plan.\n\nRequirements / Must have:\n- 12+ years in engineering and 5+ years managing managers\n- Elasticsearch platform background\n\nNice to have / Bonus:\n- Python\n- Kibana\n")
    for title, family, core, required in [
        ("Software Engineering Intern", "backend-engineer", ["Python"], ["SQL"]),
        ("Search Engineering Intern", "search-engineer", ["Elasticsearch"], ["Python"]),
        ("Data Engineering Intern", "data-engineer", ["Spark", "Kafka"], ["SQL"]),
        ("SRE Intern", "platform-sre", ["Kubernetes", "Docker"], ["CI/CD"]),
        ("Machine Learning Intern", "ml-engineer", ["Machine Learning", "Python"], ["MLOps"]),
        ("Frontend Engineering Intern", "frontend-engineer", ["React", "JavaScript"], ["TypeScript"]),
    ]:
        add(title, family, 1, core, required, [], kind="intern", distractor_for=[r for r in EVERYONE if r != "junior-career-changer"], seniority="Graduate")
    add("Data Analyst (Python reporting)", "analyst-engineer", 3, ["SQL", "Python"], [], ["Elasticsearch"], kind="distractor",
        distractor_for=["elasticsearch-search-engineer", "elasticsearch-engineer-old-frontend", "observability-sre", "senior-engineering-manager"],
        description="Build weekly reports for finance with Python and SQL and pull some counts from Elasticsearch.\n\nRequirements / Must have:\n- 3+ years in analytics\n- SQL and Python\n\nNice to have / Bonus:\n- Elasticsearch\n")
    for noun, level in [("Frontend Engineer, Cluster Console", 3), ("Senior Frontend Engineer, Deploy Dashboard", 4), ("Frontend Developer, Platform Portal", 3)]:
        add(noun, "frontend-engineer", level, ["React", "TypeScript"], ["Kubernetes"], ["Docker"], kind="distractor",
            distractor_for=[r for r in EVERYONE if r not in ("frontend-developer", "junior-career-changer")],
            description=f"Build the web console for our Kubernetes platform in React and TypeScript. You will call cluster APIs but you will not operate clusters.\n\nRequirements / Must have:\n- {YEARS[level]}+ years in frontend development\n- React and TypeScript\n- Familiarity with Kubernetes concepts\n\nNice to have / Bonus:\n- Docker\n")

    labels: dict[str, dict[str, int]] = {}
    for rid, (family, level, primary, adjacent, *_) in RESUMES.items():
        grades: dict[str, int] = {}
        for job in jobs:
            meta = job["meta"]
            d = abs(meta["level"] - level)
            grade = 0
            if rid not in meta["distractor_for"]:
                if meta["family"] in primary:
                    grade = 2 if d <= 1 else 1 if d == 2 else 0
                elif meta["family"] in adjacent and d <= 1:
                    grade = 1
            if rid == "elasticsearch-engineer-old-frontend" and meta["family"] == "frontend-engineer":
                grade = 0
            grades[str(job["id"])] = grade
        labels[rid] = grades
    resumes_meta = {rid: {"family": f, "level": lvl} for rid, (f, lvl, *_rest) in RESUMES.items()}
    (HERE / "jobs.json").write_text(json.dumps(jobs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "labels.json").write_text(json.dumps({"resumes": resumes_meta, "grades": labels}, indent=1) + "\n", encoding="utf-8")
    for rid, grades in labels.items():
        counts = {g: sum(1 for v in grades.values() if v == g) for g in (2, 1, 0)}
        print(f"{rid:40} grade2={counts[2]:3} grade1={counts[1]:3} grade0={counts[0]:3}")
    print(len(jobs), "jobs")


if __name__ == "__main__":
    main()
