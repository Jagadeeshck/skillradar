#!/usr/bin/env python3
"""Sign in as each demo user and check role-guarded API routes. Standard library only.

Reads SUPABASE publishable key and DEMO_USER_PASSWORD from the environment, then .env, then .env.example.
Env overrides: API_URL (default http://localhost:8000), SUPABASE_URL (default http://127.0.0.1:54321),
SMOKE_SKIP_PEOPLE_SEARCH=1 (skip the recruiter query when no candidates are loaded).
Never prints tokens or the password. Exit code 1 when any check fails.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "SkillRadar-probe/1.0"
PEOPLE_QUERY = {
    "query": "elasticsearch",
    "skills": {"include": ["Elasticsearch"], "operator": "and", "match_mode": "exact"},
    "page_size": 10,
}


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def load_config(root: Path = ROOT, environ: dict[str, str] | None = None) -> dict[str, str]:
    environ = dict(os.environ) if environ is None else environ
    merged = {**read_env_file(root / ".env.example"), **read_env_file(root / ".env"), **{k: v for k, v in environ.items() if v}}
    return merged


def http(method: str, url: str, headers: dict[str, str] | None = None, body: dict | None = None) -> tuple[int, dict | list | None]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read(), exc.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, None


def sign_in(supabase_url: str, key: str, email: str, password: str) -> str | None:
    status, body = http("POST", f"{supabase_url.rstrip('/')}/auth/v1/token?grant_type=password", {"apikey": key}, {"email": email, "password": password})
    if status == 200 and isinstance(body, dict) and body.get("access_token"):
        return str(body["access_token"])
    return None


def run(config: dict[str, str]) -> int:
    api = config.get("API_URL", "http://localhost:8000").rstrip("/")
    supabase_url = config.get("SUPABASE_URL_HOST") or "http://127.0.0.1:54321"
    key = config.get("SUPABASE_PUBLISHABLE_KEY") or config.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")
    password = config.get("DEMO_USER_PASSWORD", "DemoPass123!")
    users = [
        ("admin", config.get("DEMO_ADMIN_EMAIL", "demo.admin@example.com")),
        ("job_seeker", config.get("DEMO_SEEKER_EMAIL", "demo.seeker@example.com")),
        ("recruiter", config.get("DEMO_RECRUITER_EMAIL", "demo.recruiter@example.com")),
    ]
    failures = 0

    def check(label: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        print(f"{'PASS' if ok else 'FAIL'} {label}{(' (' + detail + ')') if detail and not ok else ''}")
        if not ok:
            failures += 1

    if not key:
        print("FAIL no Supabase publishable key (NEXT_PUBLIC_SUPABASE_ANON_KEY) in the environment, .env or .env.example")
        return 1
    tokens: dict[str, str] = {}
    for role, email in users:
        token = sign_in(supabase_url, key, email, password)
        check(f"{role}: sign in as {email}", token is not None, "sign-in failed")
        if token:
            tokens[role] = token

    def get(role: str, path: str) -> int:
        return http("GET", f"{api}{path}", {"Authorization": f"Bearer {tokens[role]}"})[0]

    for role, _ in users:
        if role not in tokens:
            continue
        status, body = http("GET", f"{api}/me", {"Authorization": f"Bearer {tokens[role]}"})
        check(f"{role}: GET /me returns role {role}", status == 200 and isinstance(body, dict) and body.get("role") == role, f"HTTP {status}")
    if "admin" in tokens:
        check("admin: GET /admin/company-boards is allowed", get("admin", "/admin/company-boards") == 200)
    if "job_seeker" in tokens:
        check("job_seeker: GET /admin/company-boards is forbidden", get("job_seeker", "/admin/company-boards") == 403)
        check("job_seeker: GET /profile/overview is allowed", get("job_seeker", "/profile/overview") == 200)
        check("job_seeker: GET /jobs/fit is allowed", get("job_seeker", "/jobs/fit") == 200)
        check("job_seeker: GET /people-search/capabilities is forbidden", get("job_seeker", "/people-search/capabilities") == 403)
    if "recruiter" in tokens:
        check("recruiter: GET /people-search/capabilities is allowed", get("recruiter", "/people-search/capabilities") == 200)
        check("recruiter: GET /profile/overview is forbidden", get("recruiter", "/profile/overview") == 403)
        if config.get("SMOKE_SKIP_PEOPLE_SEARCH") == "1":
            print("SKIP recruiter: POST /people-search/query (SMOKE_SKIP_PEOPLE_SEARCH=1)")
        else:
            status, body = http("POST", f"{api}/people-search/query", {"Authorization": f"Bearer {tokens['recruiter']}"}, PEOPLE_QUERY)
            hits = body.get("hits") if isinstance(body, dict) else None
            check("recruiter: POST /people-search/query returns hits", status == 200 and bool(hits), f"HTTP {status}")
    if "admin" in tokens:
        check("admin: GET /people-search/capabilities is forbidden", get("admin", "/people-search/capabilities") == 403)
    print("demo user smoke test " + ("FAILED" if failures else "passed"))
    return 1 if failures else 0


def main() -> int:
    config = load_config()
    config["SUPABASE_URL_HOST"] = os.environ.get("SUPABASE_URL") or "http://127.0.0.1:54321"
    return run(config)


if __name__ == "__main__":
    sys.exit(main())
