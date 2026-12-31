from __future__ import annotations
import sys
from conftest import _db_engine_and_sessionmaker
from seeker_helpers import make_job, make_resume
from app.scripts import fit_report
SECRET_TEXT = "ZZ-RESUME-BODY-MARKER led the Initech migration"
SECRET_EMAIL = "owner.marker@example.test"
def _setup(db, make_user):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker", email=SECRET_EMAIL)
    resume = make_resume(db, user, skills=("Python", "Kafka", "SQL"), target_roles=("Data Engineering",), seniority="Senior")
    resume.extracted_text = SECRET_TEXT + "\nExperience\nSenior Data Engineer\nInitech\nJan 2019 - Present\n- Built Python and Kafka pipelines.\n"
    resume.titles = ["Senior Data Engineer"]
    db.commit()
    for index in range(12):
        make_job(db, f"Data Engineer {index}", skills=[("Python", True, True), ("Kafka", True, False)], role_family="Data Engineering", company=f"Acme {index}")
    return user
def test_report_rows_have_integer_percent_and_reason_codes(db_session, make_user):
    _setup(db_session, make_user)
    rows = fit_report.build_rows(db_session, SECRET_EMAIL, 20)
    assert len(rows) == 12
    for row in rows:
        assert isinstance(row["fit"], int) and 0 <= row["fit"] <= 100
        assert set(row) == {"job_id", "title", "company", "fit", "role_family", "seniority", "reasons"}
        assert {"role_family", "must_haves"} <= set(row["reasons"]) and any(code.startswith("retrieved_by_") for code in row["reasons"])
def test_main_prints_no_resume_text_email_or_skill_list(db_session, make_user, monkeypatch, capsys, tmp_path):
    _setup(db_session, make_user)
    _, session_factory = _db_engine_and_sessionmaker()
    monkeypatch.setattr("app.db.session.SessionLocal", session_factory)
    out_csv = tmp_path / "labels.csv"
    monkeypatch.setattr(sys, "argv", ["fit_report", "--email", SECRET_EMAIL, "--labels-out", str(out_csv)])
    fit_report.main()
    printed = capsys.readouterr().out + out_csv.read_text(encoding="utf-8")
    assert "Data Engineer 0" in printed and "Acme" in printed and "job_id,title,label" in printed
    for forbidden in ("ZZ-RESUME-BODY-MARKER", "Initech", SECRET_EMAIL, "owner.marker", "Test User"):
        assert forbidden not in printed
def test_unknown_email_and_missing_resume_exit_without_echoing_the_email(db_session, make_user, monkeypatch):
    make_user("job_seeker", email="no.resume@example.test")
    _, session_factory = _db_engine_and_sessionmaker()
    monkeypatch.setattr("app.db.session.SessionLocal", session_factory)
    for email in ("nobody.marker@example.test", "no.resume@example.test"):
        monkeypatch.setattr(sys, "argv", ["fit_report", "--email", email])
        try:
            fit_report.main()
        except SystemExit as exc:
            assert email not in str(exc) and "marker" not in str(exc)
        else:  # pragma: no cover
            raise AssertionError("expected SystemExit")
def test_labels_in_scores_precision_ndcg_and_bad_rate(tmp_path):
    rows = [{"job_id": i, "title": f"t{i}"} for i in range(1, 6)]
    path = tmp_path / "labels.csv"
    path.write_text("job_id,title,label\n1,t1,2\n2,t2,0\n3,t3,1\n4,t4,\n5,t5,0\n", encoding="utf-8")
    metrics = fit_report.score_labels(rows, fit_report.read_labels(path))
    assert metrics["labelled"] == 4 and metrics["unlabelled"] == 1
    assert metrics["precision"] == 0.5 and metrics["strict_precision"] == 0.25 and metrics["bad_rate"] == 0.5
    assert 0 < metrics["ndcg"] < 1
