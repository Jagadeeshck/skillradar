"""Which applicant tracking system hosts an apply page, and how the user submits there.

D1 (plan, Phase 5): there is no API submission route. Greenhouse, Lever, Ashby, SmartRecruiters and Workable only
document submission endpoints that need an API key issued by the employer for its own account, and SkillRadar never
holds third-party credentials. The routes are therefore only:
  extension        the apply page is on a supported ATS host, the user fills and submits it themselves
  open_apply_page  any other apply URL, opened for the user
  copy_paste       no apply URL, the user copies the pack text
"""
from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

Route = Literal["extension", "open_apply_page", "copy_paste"]

_EXACT_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "apply.workable.com": "workable",
}
_SUFFIX_HOSTS = (
    (".myworkdayjobs.com", "workday"),
    (".taleo.net", "oracle"),
    (".oraclecloud.com", "oracle"),
)
SUPPORTED_ATS = frozenset({"greenhouse", "lever", "ashby", "smartrecruiters", "workable", "workday", "oracle"})


def _host(url: str | None) -> str | None:
    if not url or not url.strip():
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    return (parts.hostname or "").lower().rstrip(".") or None


def detect_ats(apply_url: str | None) -> str:
    host = _host(apply_url)
    if host is None:
        return "other"
    if host in _EXACT_HOSTS:
        return _EXACT_HOSTS[host]
    for suffix, name in _SUFFIX_HOSTS:
        if host.endswith(suffix):
            return name
    return "other"


def apply_route(apply_url: str | None) -> dict[str, str]:
    """Return {"ats": ..., "route": ...} for an apply URL."""
    if _host(apply_url) is None:
        return {"ats": "other", "route": "copy_paste"}
    ats = detect_ats(apply_url)
    return {"ats": ats, "route": "extension" if ats in SUPPORTED_ATS else "open_apply_page"}
