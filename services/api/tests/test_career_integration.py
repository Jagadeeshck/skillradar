"""Seams between the role assessment, the career graph and the letters, on one synthetic resume."""
from __future__ import annotations
from career_helpers import ES_ENGINEER_TEXT, ES_TITLES, make_text_resume
from seeker_helpers import make_job
from app.services import job_role_index
from app.services.letters import generate_letter, letter_context
from app.services.tailoring import base_document_for


def test_letter_for_a_graph_job_uses_only_held_skills_and_the_latest_employer(db_session, make_user):
    job_role_index.clear()
    user = make_user("job_seeker")
    make_text_resume(db_session, user, ES_ENGINEER_TEXT, ES_TITLES, skills=("Elasticsearch", "Kibana"))
    job = make_job(db_session, title="Search Engineer", company="Acme", skills=[("Elasticsearch", True, True), ("Splunk", False, True), ("Kibana", False, False)])
    db_session.commit()
    content = base_document_for(db_session, user).content
    context = letter_context(content, job)
    assert "Splunk" not in context["skills"]
    _, body, mode, guardrail = generate_letter("cover_letter", content, job)
    assert mode == "rules" and guardrail["ok"] and "Splunk" not in body
