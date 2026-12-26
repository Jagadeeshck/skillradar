from __future__ import annotations

from fastapi.testclient import TestClient


def test_post_jobs_creates_a_job(admin_client: TestClient) -> None:
    response = admin_client.post(
        "/jobs",
        json={
            "company_name": "Acme Cloud",
            "title": "Backend Engineer",
            "description": "Build APIs with Go, PostgreSQL and Kubernetes.",
            "city": "Austin",
            "country": "US",
            "remote_policy": "hybrid",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["title"] == "Backend Engineer"
    assert body["company"]["name"] == "Acme Cloud"


def test_classify_job_extracts_skills_and_role_family(admin_client: TestClient) -> None:
    created = admin_client.post(
        "/jobs",
        json={
            "company_name": "Acme Search",
            "title": "Senior Search Platform Engineer",
            "description": "Required experience with Java, Kubernetes and Elasticsearch for search infrastructure.",
        },
    ).json()

    response = admin_client.post(f"/jobs/{created['id']}/classify")

    assert response.status_code == 200
    job = response.json()["job"]
    skill_names = {row["skill"]["name"] for row in job["skills"]}
    assert {"Java", "Kubernetes", "Elasticsearch"}.issubset(skill_names)
    assert job["role_family"] in {"Search Engineering", "Platform Engineering"}
    assert job["skillradar_score"] >= 70


def test_get_jobs_filters_by_skill(client: TestClient, classified_job) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/jobs", params={"skill": "Kubernetes"})

    assert response.status_code == 200
    jobs = response.json()
    assert len(jobs) == 1
    assert jobs[0]["id"] == classified_job.id


def test_get_jobs_filters_by_min_skillradar_score(client: TestClient, classified_job) -> None:  # type: ignore[no-untyped-def]
    passing = client.get("/jobs", params={"min_skillradar_score": classified_job.skillradar_score})
    failing = client.get("/jobs", params={"min_skillradar_score": min(classified_job.skillradar_score + 1, 100)})

    assert passing.status_code == 200
    assert [job["id"] for job in passing.json()] == [classified_job.id]
    assert failing.status_code == 200
    assert failing.json() == []


def test_dashboard_stats_returns_expected_structure(client: TestClient, classified_job) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/dashboard/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["total_jobs"] == 1
    assert body["open_jobs"] == 1
    assert body["core_tech_roles"] == 1
    assert body["remote_jobs"] == 1
    assert body["top_hiring_companies"] == [{"company": "TestCo", "job_count": 1}]
    assert body["jobs_by_role_family"][0]["job_count"] == 1


def test_get_jobs_count_returns_total_and_open_jobs(client: TestClient, classified_job) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/jobs/count")

    assert response.status_code == 200
    assert response.json() == {"total_jobs": 1, "open_jobs": 1}


def test_resume_analyse_accepts_txt_file(client: TestClient) -> None:
    response = client.post(
        "/resume/analyse",
        files={
            "file": (
                "resume.txt",
                b"Senior Platform Engineer with 8+ years using Kubernetes, Terraform, AWS and Python.",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["profile"]["id"] > 0
    assert body["seniority"] == "Senior"
    assert {"Kubernetes", "Terraform", "AWS", "Python"}.issubset(set(body["extracted_skills"]))


def test_resume_analyse_rejects_unsupported_file_type(client: TestClient) -> None:
    response = client.post(
        "/resume/analyse",
        files={"file": ("resume.exe", b"not a resume", "application/octet-stream")},
    )

    assert response.status_code == 415


def test_recommendations_returns_ranked_jobs_after_resume_profile_exists(client: TestClient, classified_job) -> None:  # type: ignore[no-untyped-def]
    resume = client.post(
        "/resume/analyse",
        files={
            "file": (
                "resume.txt",
                b"Senior Platform Engineer. Kubernetes Terraform AWS Python Elasticsearch incident response.",
                "text/plain",
            )
        },
    ).json()

    response = client.post("/recommendations/jobs", json={"resume_profile_id": resume["profile"]["id"], "limit": 5})

    assert response.status_code == 200
    recommendations = response.json()["recommendations"]
    assert len(recommendations) == 1
    assert recommendations[0]["job_id"] == classified_job.id
    assert recommendations[0]["match_score"] > 0


def test_recommendations_returns_empty_message_when_no_open_jobs(client: TestClient) -> None:
    resume = client.post(
        "/resume/analyse",
        files={
            "file": (
                "resume.txt",
                b"Senior Platform Engineer. Kubernetes Terraform AWS Python Elasticsearch incident response.",
                "text/plain",
            )
        },
    ).json()

    response = client.post("/recommendations/jobs", json={"resume_profile_id": resume["profile"]["id"], "limit": 5})

    assert response.status_code == 200
    body = response.json()
    assert body["recommendations"] == []
    assert body["message"] == "No open jobs are available yet. Seed or ingest jobs to generate recommendations."


def test_seed_endpoint_creates_open_sample_jobs(admin_client: TestClient) -> None:
    response = admin_client.post("/seed")

    assert response.status_code == 201
    jobs = response.json()
    assert len(jobs) == 10
    assert {job["status"] for job in jobs} == {"open"}

    listed = admin_client.get("/jobs")
    assert listed.status_code == 200
    assert len(listed.json()) == 10


def test_seed_endpoint_is_idempotent_by_company_and_title(admin_client: TestClient) -> None:
    first = admin_client.post("/seed")
    second = admin_client.post("/seed")

    assert first.status_code == 201
    assert second.status_code == 201
    first_jobs = first.json()
    second_jobs = second.json()
    assert len(first_jobs) == 10
    assert len(second_jobs) == 10
    assert {job["id"] for job in first_jobs} == {job["id"] for job in second_jobs}

    listed = admin_client.get("/jobs")
    assert listed.status_code == 200
    listed_jobs = listed.json()
    assert len(listed_jobs) == 10
    assert len({(job["company"]["name"], job["title"]) for job in listed_jobs}) == 10


def test_recommendations_return_matches_after_seeding_sample_jobs(admin_client: TestClient) -> None:
    seed = admin_client.post("/seed")
    assert seed.status_code == 201

    resume = admin_client.post(
        "/resume/analyse",
        files={
            "file": (
                "resume.txt",
                b"Senior Platform Engineer with Kubernetes Terraform AWS Docker Python Elasticsearch and CI/CD experience.",
                "text/plain",
            )
        },
    ).json()

    response = admin_client.post("/recommendations/jobs", json={"resume_profile_id": resume["profile"]["id"], "limit": 5})

    assert response.status_code == 200
    body = response.json()
    assert body["recommendations"]
    assert body["recommendations"][0]["match_score"] > 0
    assert body["recommendations"][0]["job"]["status"] == "open"
