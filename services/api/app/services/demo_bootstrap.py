"""Local demo accounts: Supabase users through the public GoTrue endpoints plus the matching API rows.

Pure logic with an injectable HTTP callable and Session. It is only reachable from the
`app.scripts.bootstrap_demo` CLI (no HTTP route), refuses to run outside a local environment,
and never returns or logs passwords or tokens.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentPreferences, ResumeProfile, User
from app.services.apm_observability import stable_hash
from app.services.resume_parser import BasicResumeParser

logger = logging.getLogger(__name__)

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
MIN_PASSWORD_LENGTH = 8
RESUME_PATH = Path(__file__).resolve().parent.parent / "data" / "demo_resume.txt"
RESUME_FILENAME = "synthetic-demo-resume.txt"
RESUME_PARSER_NAME = "demo-bootstrap"

CREATED, EXISTING, REPAIRED, PASSWORD_DIFFERS = "created", "existing", "repaired", "password_differs"

# (url, JSON body, headers) -> (HTTP status, parsed JSON body); status 0 means the server could not be reached.
HttpPost = Callable[[str, dict[str, Any], dict[str, str]], tuple[int, dict[str, Any]]]


class UnsafeEnvironment(RuntimeError):
    """The bootstrap was asked to run somewhere other than a local demo environment."""


class SupabaseError(RuntimeError):
    """A GoTrue call failed in a way the bootstrap cannot work around."""


class PasswordDiffers(SupabaseError):
    """The account exists with another password. It is left unchanged."""


@dataclass(frozen=True)
class DemoAccount:
    email: str
    role: str
    display_name: str


def demo_accounts(settings: Any) -> list[DemoAccount]:
    return [
        DemoAccount(settings.demo_admin_email, "admin", "Demo Admin"),
        DemoAccount(settings.demo_seeker_email, "job_seeker", "Demo Job Seeker"),
        DemoAccount(settings.demo_recruiter_email, "recruiter", "Demo Recruiter"),
    ]


def assert_safe(settings: Any) -> None:
    """Raise UnsafeEnvironment unless this is a local environment with a local Supabase."""
    if settings.app_env != "local":
        raise UnsafeEnvironment("APP_ENV is not 'local'")
    parsed = urlparse(settings.supabase_url or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in LOCAL_HOSTS:
        raise UnsafeEnvironment("SUPABASE_URL is not a local host")
    if len(settings.demo_user_password or "") < MIN_PASSWORD_LENGTH:
        raise UnsafeEnvironment("DEMO_USER_PASSWORD is missing or too short")
    if not settings.supabase_publishable_key:
        raise UnsafeEnvironment("the Supabase publishable key is not set")


def urllib_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "SkillRadar-bootstrap/1.0", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 (assert_safe limits this to local hosts)
            return response.status, _json(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _json(exc.read())
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, {}


def _json(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _error_text(body: dict[str, Any]) -> str:
    return str(body.get("error_code") or body.get("msg") or body.get("error_description") or body.get("message") or "").lower()


def ensure_supabase_user(base_url: str, publishable_key: str, email: str, password: str, post: HttpPost = urllib_post) -> tuple[str, str]:
    """Return (user_id, status). Never resets an existing user's password."""
    base = base_url.rstrip("/")
    headers = {"apikey": publishable_key}
    ref = stable_hash(email)
    status, body = post(f"{base}/auth/v1/signup", {"email": email, "password": password}, headers)
    if status == 0:
        raise SupabaseError("Supabase is not reachable (is `make supabase-up` running?)")
    if status in (200, 201):
        user = body.get("user") if isinstance(body.get("user"), dict) else body
        user_id = str(user.get("id") or "")
        if not user_id:
            raise SupabaseError("signup returned no user id")
        if not body.get("access_token") and not user.get("email_confirmed_at") and not user.get("confirmed_at"):
            raise SupabaseError("email confirmation is required; set enable_confirmations = false in supabase/config.jsonc")
        logger.info("demo supabase user created", extra={"ecs": {"skillradar.user_hash": ref}})
        return user_id, CREATED
    text = _error_text(body)
    if "signup" in text and "disabled" in text:
        raise SupabaseError("signups are disabled in Supabase (enable_signup = false)")
    if status in (400, 409, 422) and ("already" in text or "exists" in text or "registered" in text):
        status, body = post(f"{base}/auth/v1/token?grant_type=password", {"email": email, "password": password}, headers)
        if status in (200, 201) and isinstance(body.get("user"), dict) and body["user"].get("id"):
            logger.info("demo supabase user exists", extra={"ecs": {"skillradar.user_hash": ref}})
            return str(body["user"]["id"]), EXISTING
        if status in (400, 401, 422):
            raise PasswordDiffers("password differs, left unchanged")
        raise SupabaseError(f"sign-in failed with HTTP {status}")
    raise SupabaseError(f"signup failed with HTTP {status}")


def ensure_api_user(db: Session, user_id: str, email: str, role: str, display_name: str) -> str:
    """Upsert the users row. Returns created, existing or repaired."""
    user = db.get(User, user_id)
    if user is None:
        db.add(User(id=user_id, email=email, role=role, display_name=display_name))
        db.commit()
        return CREATED
    changed = False
    if user.role != role:
        user.role = role
        changed = True
    if user.email != email:
        user.email = email
        changed = True
    if not user.display_name:
        user.display_name = display_name
        changed = True
    if changed:
        db.commit()
        return REPAIRED
    return EXISTING


def ensure_demo_resume_and_prefs(db: Session, user_id: str) -> dict[str, str]:
    """Give the seeker a synthetic resume and agent preferences, only where none exist."""
    result = {"resume": EXISTING, "preferences": EXISTING}
    resume_count = db.scalar(select(func.count()).select_from(ResumeProfile).where(ResumeProfile.owner_user_id == user_id)) or 0
    if resume_count == 0:
        analysis = BasicResumeParser().analyse(RESUME_PATH.read_text(encoding="utf-8"), RESUME_FILENAME)
        db.add(
            ResumeProfile(
                owner_user_id=user_id,
                original_filename=RESUME_FILENAME,
                extracted_text=analysis.extracted_text,
                summary=analysis.summary,
                seniority=analysis.seniority,
                target_roles=analysis.target_roles,
                extracted_skills=[skill.name for skill in analysis.extracted_skills],
                years_experience=analysis.years_experience,
                education=analysis.education,
                titles=analysis.titles,
                parser=RESUME_PARSER_NAME,
            )
        )
        db.commit()
        result["resume"] = CREATED
    if db.scalar(select(AgentPreferences.id).where(AgentPreferences.user_id == user_id)) is None:
        db.add(
            AgentPreferences(
                user_id=user_id,
                role_families=["Platform Engineering", "Search/Elasticsearch/OpenSearch"],
                countries=["GB"],
                work_modes=["remote", "hybrid"],
                salary_floor=70000,
                currency="GBP",
            )
        )
        db.commit()
        result["preferences"] = CREATED
    return result


def run_bootstrap(settings: Any, db: Session, post: HttpPost = urllib_post) -> dict[str, Any]:
    """Create or repair the three demo accounts. The summary holds emails, roles and statuses only."""
    assert_safe(settings)
    accounts: list[dict[str, str]] = []
    failures = 0
    for account in demo_accounts(settings):
        entry = {"email": account.email, "role": account.role, "supabase": "", "api": "", "note": ""}
        try:
            user_id, entry["supabase"] = ensure_supabase_user(
                settings.supabase_url, settings.supabase_publishable_key, account.email, settings.demo_user_password, post
            )
        except PasswordDiffers as exc:
            entry["supabase"] = PASSWORD_DIFFERS
            entry["note"] = str(exc)
            accounts.append(entry)
            continue
        except SupabaseError as exc:
            entry["supabase"] = "failed"
            entry["note"] = str(exc)
            failures += 1
            accounts.append(entry)
            continue
        entry["api"] = ensure_api_user(db, user_id, account.email, account.role, account.display_name)
        if account.role == "job_seeker":
            seeded = ensure_demo_resume_and_prefs(db, user_id)
            entry["note"] = f"resume {seeded['resume']}, preferences {seeded['preferences']}"
        accounts.append(entry)
    logger.info(
        "demo bootstrap finished",
        extra={"ecs": {"skillradar.account_count": len(accounts), "skillradar.failure_count": failures}},
    )
    return {"accounts": accounts, "failures": failures}
