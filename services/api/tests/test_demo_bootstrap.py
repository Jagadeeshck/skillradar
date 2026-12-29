from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import AgentPreferences, ResumeProfile, User
from app.services import demo_bootstrap as db_mod
from app.services.demo_bootstrap import (
    CREATED,
    EXISTING,
    PASSWORD_DIFFERS,
    REPAIRED,
    SupabaseError,
    UnsafeEnvironment,
    assert_safe,
    ensure_api_user,
    ensure_demo_resume_and_prefs,
    ensure_supabase_user,
    run_bootstrap,
)
from auth_helpers import mint_token
from demo_double import SENTINEL_PASSWORD, TOKEN_PREFIX, DemoDouble

KEY = "sb_publishable_test_key"


def make_settings(url: str = "http://127.0.0.1:54321", **overrides):  # type: ignore[no-untyped-def]
    values = dict(
        app_env="local",
        supabase_url=url,
        supabase_publishable_key=KEY,
        demo_user_password=SENTINEL_PASSWORD,
        demo_admin_email="demo.admin@example.com",
        demo_seeker_email="demo.seeker@example.com",
        demo_recruiter_email="demo.recruiter@example.com",
    )
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.fixture
def double():  # type: ignore[no-untyped-def]
    with DemoDouble() as d:
        yield d


def count(db, model) -> int:  # type: ignore[no-untyped-def]
    return db.scalar(select(func.count()).select_from(model)) or 0


# --- assert_safe -----------------------------------------------------------------

def test_assert_safe_accepts_local_hosts() -> None:
    for url in ("http://localhost:54321", "http://127.0.0.1:54321", "http://[::1]:54321", "http://host.docker.internal:54321"):
        assert_safe(make_settings(url))


@pytest.mark.parametrize(
    "overrides",
    [
        {"app_env": "production"},
        {"supabase_url": "https://abc.supabase.co"},
        {"supabase_url": "https://localhost.evil.example"},
        {"supabase_url": ""},
        {"demo_user_password": ""},
        {"demo_user_password": "short"},
        {"supabase_publishable_key": ""},
    ],
)
def test_assert_safe_refuses(overrides: dict) -> None:
    with pytest.raises(UnsafeEnvironment):
        assert_safe(make_settings(**overrides))


def test_run_bootstrap_refuses_before_any_write(db_session, double) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(UnsafeEnvironment):
        run_bootstrap(make_settings(double.url, app_env="production"), db_session)
    assert double.requests == []
    assert count(db_session, User) == 0


def test_cli_exits_2_when_unsafe(monkeypatch, capsys, db_session) -> None:  # type: ignore[no-untyped-def]
    from app.scripts import bootstrap_demo

    monkeypatch.setattr(bootstrap_demo, "settings", make_settings("https://abc.supabase.co"))
    monkeypatch.setattr(bootstrap_demo, "SessionLocal", lambda: db_session)
    assert bootstrap_demo.main() == 2
    captured = capsys.readouterr()
    assert "refused" in captured.err
    assert SENTINEL_PASSWORD not in captured.out + captured.err
    assert count(db_session, User) == 0


# --- Supabase user ---------------------------------------------------------------

def test_supabase_user_created_then_existing(double) -> None:  # type: ignore[no-untyped-def]
    first_id, first = ensure_supabase_user(double.url, KEY, "a@example.com", SENTINEL_PASSWORD)
    second_id, second = ensure_supabase_user(double.url, KEY, "a@example.com", SENTINEL_PASSWORD)
    assert (first, second) == (CREATED, EXISTING)
    assert first_id == second_id
    assert len(double.users) == 1


def test_supabase_password_differs_is_reported_not_reset(double) -> None:  # type: ignore[no-untyped-def]
    double.users["a@example.com"] = {"id": "u-1", "password": "another-password-1"}
    with pytest.raises(db_mod.PasswordDiffers):
        ensure_supabase_user(double.url, KEY, "a@example.com", SENTINEL_PASSWORD)
    assert double.users["a@example.com"]["password"] == "another-password-1"
    assert not any("update" in r or "recover" in r for r in double.requests)


def test_supabase_confirmation_required(double) -> None:  # type: ignore[no-untyped-def]
    double.confirmations = True
    with pytest.raises(SupabaseError, match="confirmation"):
        ensure_supabase_user(double.url, KEY, "a@example.com", SENTINEL_PASSWORD)


def test_supabase_signups_disabled(double) -> None:  # type: ignore[no-untyped-def]
    double.signups_disabled = True
    with pytest.raises(SupabaseError, match="disabled"):
        ensure_supabase_user(double.url, KEY, "a@example.com", SENTINEL_PASSWORD)


def test_supabase_unreachable() -> None:
    with pytest.raises(SupabaseError, match="not reachable"):
        ensure_supabase_user("http://127.0.0.1:9", KEY, "a@example.com", SENTINEL_PASSWORD)


# --- API users row, resume, preferences --------------------------------------------

def test_ensure_api_user_creates_is_idempotent_and_repairs(db_session) -> None:  # type: ignore[no-untyped-def]
    assert ensure_api_user(db_session, "u-1", "a@example.com", "admin", "Demo Admin") == CREATED
    assert ensure_api_user(db_session, "u-1", "a@example.com", "admin", "Demo Admin") == EXISTING
    assert count(db_session, User) == 1
    db_session.get(User, "u-1").role = "job_seeker"
    db_session.commit()
    assert ensure_api_user(db_session, "u-1", "a@example.com", "admin", "Demo Admin") == REPAIRED
    assert db_session.get(User, "u-1").role == "admin"
    assert count(db_session, User) == 1


def test_resume_and_prefs_created_once(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    assert ensure_demo_resume_and_prefs(db_session, user.id) == {"resume": CREATED, "preferences": CREATED}
    assert ensure_demo_resume_and_prefs(db_session, user.id) == {"resume": EXISTING, "preferences": EXISTING}
    assert count(db_session, ResumeProfile) == 1 and count(db_session, AgentPreferences) == 1
    resume = db_session.scalar(select(ResumeProfile))
    assert resume.parser == "demo-bootstrap" and resume.original_filename == "synthetic-demo-resume.txt"
    assert "synthetic" in resume.extracted_text.lower() and "example.com" in resume.extracted_text
    assert {"Python", "Elasticsearch", "Kubernetes"} <= set(resume.extracted_skills)
    prefs = db_session.scalar(select(AgentPreferences))
    assert prefs.countries == ["GB"] and prefs.salary_floor and prefs.currency == "GBP"


def test_existing_resume_and_prefs_are_never_overwritten(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    db_session.add(ResumeProfile(owner_user_id=user.id, original_filename="mine.pdf", extracted_text="my own", extracted_skills=["Go"], parser="rules"))
    db_session.add(AgentPreferences(user_id=user.id, countries=["DE"], salary_floor=1, currency="EUR"))
    db_session.commit()
    assert ensure_demo_resume_and_prefs(db_session, user.id) == {"resume": EXISTING, "preferences": EXISTING}
    resume = db_session.scalar(select(ResumeProfile))
    assert (resume.original_filename, resume.extracted_text) == ("mine.pdf", "my own")
    prefs = db_session.scalar(select(AgentPreferences))
    assert (prefs.countries, prefs.salary_floor, prefs.currency) == (["DE"], 1, "EUR")


# --- whole run -----------------------------------------------------------------------

def test_run_twice_same_rows_and_statuses(db_session, double) -> None:  # type: ignore[no-untyped-def]
    settings = make_settings(double.url)
    first = run_bootstrap(settings, db_session)
    second = run_bootstrap(settings, db_session)
    assert [a["supabase"] for a in first["accounts"]] == [CREATED] * 3
    assert [a["supabase"] for a in second["accounts"]] == [EXISTING] * 3
    assert [a["api"] for a in first["accounts"]] == [CREATED] * 3
    assert [a["api"] for a in second["accounts"]] == [EXISTING] * 3
    assert count(db_session, User) == 3 and count(db_session, ResumeProfile) == 1 and count(db_session, AgentPreferences) == 1
    assert {u.role for u in db_session.scalars(select(User))} == {"admin", "job_seeker", "recruiter"}
    assert first["failures"] == 0


def test_run_repairs_missing_row_and_wrong_role(db_session, double) -> None:  # type: ignore[no-untyped-def]
    settings = make_settings(double.url)
    run_bootstrap(settings, db_session)
    admin = db_session.scalar(select(User).where(User.email == settings.demo_admin_email))
    recruiter = db_session.scalar(select(User).where(User.email == settings.demo_recruiter_email))
    admin.role = "job_seeker"
    db_session.delete(recruiter)
    db_session.commit()
    again = run_bootstrap(settings, db_session)
    assert {a["email"]: a["api"] for a in again["accounts"]}[settings.demo_admin_email] == REPAIRED
    assert {a["email"]: a["api"] for a in again["accounts"]}[settings.demo_recruiter_email] == CREATED
    assert count(db_session, User) == 3


def test_run_reports_changed_password_and_skips_that_account(db_session, double) -> None:  # type: ignore[no-untyped-def]
    double.users["demo.admin@example.com"] = {"id": "u-admin", "password": "changed-password-1"}
    result = run_bootstrap(make_settings(double.url), db_session)
    admin = next(a for a in result["accounts"] if a["role"] == "admin")
    assert admin["supabase"] == PASSWORD_DIFFERS and admin["api"] == ""
    assert double.users["demo.admin@example.com"]["password"] == "changed-password-1"
    assert result["failures"] == 0


def test_no_password_or_token_in_output_or_logs(db_session, double, capsys, caplog, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.scripts import bootstrap_demo

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(bootstrap_demo, "settings", make_settings(double.url))
    monkeypatch.setattr(bootstrap_demo, "SessionLocal", lambda: db_session)
    assert bootstrap_demo.main() == 0
    assert bootstrap_demo.main() == 0
    captured = capsys.readouterr()
    everything = captured.out + captured.err + caplog.text
    assert "demo.seeker@example.com" in captured.out
    assert SENTINEL_PASSWORD not in everything
    assert TOKEN_PREFIX not in everything
    assert KEY not in everything


def test_recruiter_self_signup_setting_untouched(db_session, double, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.core.config import settings as real_settings

    before = real_settings.allow_recruiter_self_signup
    run_bootstrap(make_settings(double.url), db_session)
    assert real_settings.allow_recruiter_self_signup is before is False
    assert "allow_recruiter_self_signup" not in Path(db_mod.__file__).read_text()


# --- the three roles over HTTP (real auth dependencies) ---------------------------------

def test_me_returns_expected_roles_and_no_escalation(raw_client, make_user) -> None:  # type: ignore[no-untyped-def]
    users = {role: make_user(role, email=f"{role}@example.com") for role in ("admin", "job_seeker", "recruiter")}
    headers = {role: {"Authorization": f"Bearer {mint_token(u.id, u.email)}"} for role, u in users.items()}
    for role in users:
        response = raw_client.get("/me", headers=headers[role])
        assert response.status_code == 200 and response.json()["role"] == role
    seeker = headers["job_seeker"]
    assert raw_client.get("/admin/company-boards", headers=seeker).status_code == 403
    assert raw_client.post(f"/admin/users/{users['job_seeker'].id}/role", headers=seeker, json={"role": "admin"}).status_code == 403
    assert raw_client.get("/people-search/capabilities", headers=seeker).status_code == 403
    assert raw_client.post("/people-search/query", headers=seeker, json={"query": "x"}).status_code == 403
    assert raw_client.get("/people-search/capabilities", headers=headers["recruiter"]).status_code == 200
    assert raw_client.get("/admin/company-boards", headers=headers["admin"]).status_code == 200


# --- scripts/smoke_demo_users.py -----------------------------------------------------------

def _load_smoke():  # type: ignore[no-untyped-def]
    path = Path(__file__).resolve().parents[3] / "scripts" / "smoke_demo_users.py"
    spec = importlib.util.spec_from_file_location("smoke_demo_users", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["smoke_demo_users"] = module
    spec.loader.exec_module(module)
    return module


def _smoke_config(double: DemoDouble) -> dict[str, str]:
    return {
        "API_URL": double.url,
        "SUPABASE_URL_HOST": double.url,
        "NEXT_PUBLIC_SUPABASE_ANON_KEY": KEY,
        "DEMO_USER_PASSWORD": SENTINEL_PASSWORD,
    }


def test_smoke_script_passes_against_double_without_leaking(double, capsys) -> None:  # type: ignore[no-untyped-def]
    smoke = _load_smoke()
    for email, role in (("demo.admin@example.com", "admin"), ("demo.seeker@example.com", "job_seeker"), ("demo.recruiter@example.com", "recruiter")):
        ensure_supabase_user(double.url, KEY, email, SENTINEL_PASSWORD)
        double.roles[email] = role
    assert smoke.run(_smoke_config(double)) == 0
    out = capsys.readouterr()
    assert "FAIL" not in out.out and "passed" in out.out
    assert SENTINEL_PASSWORD not in out.out + out.err and TOKEN_PREFIX not in out.out + out.err


def test_smoke_script_fails_on_wrong_role_and_missing_user(double, capsys) -> None:  # type: ignore[no-untyped-def]
    smoke = _load_smoke()
    ensure_supabase_user(double.url, KEY, "demo.admin@example.com", SENTINEL_PASSWORD)
    double.roles["demo.admin@example.com"] = "job_seeker"  # wrong role
    assert smoke.run(_smoke_config(double)) == 1
    out = capsys.readouterr().out
    assert "FAIL admin: GET /me" in out and "FAIL job_seeker: sign in" in out
