#!/usr/bin/env bash
# Phase 7.1 post-wipe verification. Run it after `make up` on a fresh stack (see docs/phase-7-1-owner-steps.md).
# Checks: 3 demo logins, idempotent bootstrap_demo (all "existing"), the Berlin Kubernetes search ranking,
# /jobs/fit plus /jobs/{id}/match on 3 live-source jobs, and API cold-start time (set MEASURE_COLD_START=yes to restart only the api service).
# Read-only against the API except for the optional api restart. Never prints passwords or tokens.
# Env: API_URL, SUPABASE_URL, DEMO_USER_PASSWORD, DEMO_SEEKER_EMAIL (read from .env.example/.env like smoke_demo_users.py).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
API_URL="${API_URL:-http://localhost:8000}"
SUPABASE_URL="${SUPABASE_URL:-http://127.0.0.1:54321}"
MEASURE_COLD_START="${MEASURE_COLD_START:-}"
FAILURES=0
pass() { printf 'PASS %s\n' "$1"; }
warn() { printf 'WARN %s\n' "$1" >&2; }
fail() { printf 'FAIL %s\n' "$1" >&2; FAILURES=$((FAILURES + 1)); }
step() { printf '\n== %s\n' "$1"; }
export API_URL SUPABASE_URL

step "1. Demo logins"
if SUPABASE_URL="$SUPABASE_URL" API_URL="$API_URL" python3 scripts/smoke_demo_users.py; then
  pass "three demo logins and role guards"
else
  fail "demo user smoke test (is Supabase running and bootstrap_demo done?)"
fi

step "2. Idempotent bootstrap_demo"
if output="$(docker compose exec -T api python -m app.scripts.bootstrap_demo 2>&1)"; then
  existing="$(printf '%s\n' "$output" | grep -c 'supabase=existing' || true)"
  api_existing="$(printf '%s\n' "$output" | grep -c 'api=existing' || true)"
  if [[ "$existing" == "3" && "$api_existing" == "3" ]]; then
    pass "second bootstrap reported existing for all 3 accounts (supabase and api)"
  else
    fail "second bootstrap: supabase existing=$existing, api existing=$api_existing (expected 3 and 3)"
  fi
else
  fail "bootstrap_demo exited non-zero"
fi

step "3-5. Search, fit and match as demo.seeker"
python3 - <<'PY' || FAILURES=$((FAILURES + 1))
import sys
sys.path.insert(0, "scripts")
import smoke_demo_users as s
from urllib.parse import quote

cfg = s.load_config()
api = cfg.get("API_URL", "http://localhost:8000").rstrip("/")
key = cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")
email = cfg.get("DEMO_SEEKER_EMAIL", "demo.seeker@example.com")
token = s.sign_in(cfg.get("SUPABASE_URL") or "http://127.0.0.1:54321", key, email, cfg.get("DEMO_USER_PASSWORD", "DemoPass123!")) if key else None
bad = 0
def report(ok, label, detail=""):
    global bad
    print(("PASS " if ok else "FAIL ") + label + (f" ({detail})" if detail and not ok else ""))
    bad += 0 if ok else 1
if not token:
    print("FAIL seeker sign-in failed; cannot run authenticated checks")
    sys.exit(1)
auth = {"Authorization": f"Bearer {token}"}

# Berlin Kubernetes query (GET /jobs/search?q=...; live-source jobs only unless include_demo=true)
q = "remote Kubernetes roles in Berlin paying over 70k"
status, body = s.http("GET", f"{api}/jobs/search?q={quote(q)}&limit=20", auth)
items = body.get("items", []) if isinstance(body, dict) else []
report(status == 200, "GET /jobs/search returns 200", f"HTTP {status}")
if status == 200 and not items:
    print("WARN search returned no live jobs; ingestion has probably not produced matching jobs yet, ranking not asserted")
elif items:
    def relevant(item):
        job = item["job"]
        text = " ".join(str(job.get(k) or "") for k in ("title", "city", "description")).lower()
        skills = " ".join(str(sk.get("skill", {}).get("name", "")) if isinstance(sk, dict) else "" for sk in job.get("skills", [])).lower()
        return "kubernetes" in text + skills or "berlin" in text
    def off_topic(item):
        title = str(item["job"].get("title") or "").lower()
        return any(w in title for w in ("event", "catering", "hospitality", "wedding"))
    ranks = [(i, relevant(it), off_topic(it)) for i, it in enumerate(items)]
    first_rel = next((i for i, rel, _ in ranks if rel), None)
    first_off = next((i for i, _, off in ranks if off), None)
    report(first_rel is not None, "a Berlin or Kubernetes job is in the results", "none relevant")
    if first_rel is not None and first_off is not None:
        report(first_rel < first_off, "Berlin/Kubernetes jobs rank above events jobs", f"relevant at {first_rel}, events at {first_off}")
    print(f"INFO search mode={body.get('mode')} hits={len(items)} parsed_text={body.get('semantic_text')!r}")

# /jobs/fit needs a resume
status, fit = s.http("GET", f"{api}/jobs/fit?limit=30", auth)
report(status == 200, "GET /jobs/fit returns 200", f"HTTP {status}")
if status == 200 and fit.get("needs_resume"):
    print("WARN demo.seeker has no resume; upload a synthetic one in the web app (Resume page) and re-run to exercise fit")
elif status == 200:
    fit_items = fit.get("items", [])
    report(bool(fit_items), "fit returns ranked live jobs", "empty list")
    scored = [it for it in fit_items if isinstance(it.get("fit"), (int, float))]
    report(len(scored) == len(fit_items), "every fit item has a numeric score", "missing score")
    print(f"INFO fit mode={fit.get('mode')} items={len(fit_items)}")

# 3 non-sample jobs: /jobs/{id}/match
status, jobs = s.http("GET", f"{api}/jobs", auth)
live = [j for j in (jobs or []) if isinstance(j, dict) and j.get("data_origin") == "live"] if status == 200 else []
if len(live) < 3:
    print(f"WARN only {len(live)} live-source jobs found; ingestion is still running or finished empty")
for job in live[:3]:
    st, match = s.http("GET", f"{api}/jobs/{job['id']}/match", auth)
    report(st == 200, f"GET /jobs/{job['id']}/match returns 200", f"HTTP {st}")
sys.exit(1 if bad else 0)
PY

step "6. API cold start"
if [[ "$MEASURE_COLD_START" == "yes" ]]; then
  docker compose restart api >/dev/null
  start="$(python3 -c 'import time; print(time.time())')"
  ready=""
  for _ in $(seq 1 120); do
    code="$(curl -sS -o /dev/null -w '%{http_code}' -A 'SkillRadar-probe/1.0' "$API_URL/health" 2>/dev/null || true)"
    if [[ "$code" == "200" ]]; then ready=1; break; fi
    sleep 1
  done
  if [[ -n "$ready" ]]; then
    python3 -c "import time,sys; print('PASS API cold start: %.1f s (restart to /health 200)' % (time.time()-float(sys.argv[1])))" "$start"
  else
    fail "API did not return 200 on /health within 120 s after restart"
  fi
else
  code_time="$(curl -sS -o /dev/null -w '%{http_code} %{time_total}' -A 'SkillRadar-probe/1.0' "$API_URL/health" 2>/dev/null || true)"
  printf 'INFO warm /health: %s (set MEASURE_COLD_START=yes to restart the api service and time it)\n' "$code_time"
fi

if [[ "$FAILURES" -gt 0 ]]; then
  printf '\nFAIL %s check group(s) failed\n' "$FAILURES" >&2
  exit 1
fi
printf '\nPASS all fresh-run checks\n'
