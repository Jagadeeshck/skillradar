from __future__ import annotations
from resume_files import GOOD_CV, docx_bytes, pdf_bytes
from seeker_helpers import make_job
from app.services.ats import FILE_LEVEL, WEIGHTS, band_for, run_ats_check, status_for, target_from_job, target_from_role
from app.services.resume_inspect import FileFacts, inspect_file
from app.services.resume_structure import parse_resume_structure
from app.services.spellcheck import check_text
def _run(text=GOOD_CV, facts=None, target=None, variant="en-GB"):
    structure = parse_resume_structure(text)
    return run_ats_check(text, structure, facts, target, check_text(text, variant, structure=structure), variant)
def _by_id(result):
    return {c["id"]: c for c in result["checks"]}
def test_weights_sum_to_100_and_match_plan() -> None:
    assert sum(WEIGHTS.values()) == 100
    assert list(WEIGHTS.values()) == [10, 5, 10, 10, 8, 7, 25, 10, 5, 10]
def test_status_and_band_thresholds() -> None:
    assert (status_for(0.9), status_for(0.89), status_for(0.5), status_for(0.49)) == ("pass", "warn", "warn", "fail")
    assert (band_for(80), band_for(79), band_for(60), band_for(59)) == ("good", "needs_work", "needs_work", "at_risk")
def test_no_file_no_target_renormalises() -> None:
    result = _run()
    checks = _by_id(result)
    skipped = {*FILE_LEVEL, "keyword_coverage"}
    assert {c for c, v in checks.items() if v["status"] == "not_assessed"} == skipped
    assert result["score_basis"] == {"assessed_weight": 100 - 10 - 5 - 10 - 25, "total_weight": 100, "not_assessed": sorted(skipped, key=list(WEIGHTS).index), "renormalised": True}
    expected = round(sum(c["credit"] * c["weight"] for c in result["checks"] if c["credit"] is not None) / 50 * 100)
    assert result["score"] == expected and 0 <= result["score"] <= 100
def test_good_pdf_with_job_target_scores_high_and_lists_missing_keywords(db_session) -> None:
    job = make_job(db_session, skills=[("Python", True, True), ("Kubernetes", True, True), ("Terraform", False, True), ("Kafka", False, False)])
    job = target_from_job(__import__("app.api.routes", fromlist=["_get_job_or_404"])._get_job_or_404(db_session, job.id))
    facts = inspect_file(pdf_bytes(), "pdf")
    result = _run(facts=facts, target=job)
    checks = _by_id(result)
    assert not result["score_basis"]["renormalised"] and result["score"] >= 80
    assert result["matched_keywords"] == ["Kubernetes", "Python", "Terraform"]
    assert [k["name"] for k in result["missing_keywords"]] == ["Kafka"]
    assert result["keyword_warning"] and "really have" in result["keyword_warning"]
    assert checks["keyword_coverage"]["credit"] == round(8 / 9, 2)
    assert any("Kafka" in fix for fix in checks["keyword_coverage"]["fixes"])
def test_bad_layout_gives_specific_fixes() -> None:
    facts = FileFacts(kind="docx", pages=4, chars_per_page=[3000], tables=2, columns=2, images=1, text_boxes=1, header_footer_text=["Alex"], nonstandard_fonts=["Zapfino"])
    check = _by_id(_run(facts=facts))["formatting_risks"]
    assert check["status"] == "fail"
    joined = " ".join(check["fixes"])
    for word in ("tables", "single column", "photos", "Text boxes", "header", "Arial"):
        assert word in joined
    assert _by_id(_run(facts=facts))["length"]["status"] in {"warn", "fail"}
def test_scanned_pdf_text_not_extractable() -> None:
    facts = FileFacts(kind="pdf", pages=1, chars_per_page=[10])
    assert _by_id(_run("Alex", facts=facts))["text_extractable"]["status"] == "fail"
def test_missing_sections_contact_and_dates_fixes() -> None:
    result = _run("Some text without structure.\nBuilt things.\n")
    checks = _by_id(result)
    assert checks["section_headings"]["status"] == "fail" and any("'Work experience' heading" in f for f in checks["section_headings"]["fixes"])
    assert checks["contact_details"]["status"] == "fail" and any("email" in f for f in checks["contact_details"]["fixes"])
    assert checks["date_consistency"]["credit"] == 0.0
    assert checks["quantified_achievements"]["credit"] == 0.0
def test_quantified_and_date_order() -> None:
    result = _run(GOOD_CV)
    assert _by_id(result)["quantified_achievements"]["credit"] == 1.0
    assert _by_id(result)["date_consistency"]["status"] == "pass"
    reversed_cv = GOOD_CV.replace("Mar 2021 – Present", "Mar 2016 – Present")
    assert any("reverse chronological" in f for f in _by_id(_run(reversed_cv))["date_consistency"]["fixes"])
def test_spelling_check_lowers_score_and_variant_matters() -> None:
    bad = GOOD_CV + "\nI recieve teh colour feedback.\n"
    assert _by_id(_run(bad))["spelling_grammar"]["credit"] < _by_id(_run(GOOD_CV))["spelling_grammar"]["credit"]
    gb, us = _by_id(_run(GOOD_CV + "\nOrganised colour.\n", variant="en-GB")), _by_id(_run(GOOD_CV + "\nOrganised colour.\n", variant="en-US"))
    assert gb["spelling_grammar"]["credit"] > us["spelling_grammar"]["credit"]
def test_docx_file_facts_flow_through() -> None:
    facts = inspect_file(docx_bytes(table=True), "docx")
    assert _by_id(_run(facts=facts))["formatting_risks"]["status"] == "warn"
def test_role_target_uses_top_15_live_jobs_only(db_session) -> None:
    for name in ("Python", "AWS"):
        make_job(db_session, source="greenhouse", skills=[(name, True, True)])
    make_job(db_session, source="greenhouse", skills=[("Python", True, True)])
    make_job(db_session, source="mock_linkedin", skills=[("Kafka", True, True)])
    make_job(db_session, source="greenhouse", role_family="Data Engineering", skills=[("Spark", True, True)])
    target = target_from_role(db_session, "Backend Engineering")
    assert target["kind"] == "role" and [k["name"] for k in target["keywords"]] == ["Python", "AWS"]
    assert target["keywords"][0]["weight"] == 6
