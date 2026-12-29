"""Benefits mentioned in a company's job descriptions, from a closed keyword taxonomy.

Only what the job ads say is reported, with the number of jobs mentioning it and one short snippet as evidence.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from app.services.pii import redact

MIN_JOBS = 2
MIN_SHARE = 0.2
SNIPPET_CHARS = 160

TAXONOMY: dict[str, tuple[str, tuple[str, ...]]] = {
    "pension": ("Pension", (r"\bpension\b", r"\b401\s?\(?k\)?", r"\bretirement (?:plan|savings|contribution)", r"\bprovident fund\b")),
    "leave": ("Generous leave", (r"\b\d{2}\s+(?:days|day)\s+(?:of\s+)?(?:annual\s+)?(?:leave|holiday|vacation|pto)", r"\bunlimited (?:pto|holiday|vacation|leave)\b", r"\bpaid time off\b", r"\bannual leave\b", r"\bholiday allowance\b", r"\bsabbatical\b")),
    "remote_policy": ("Remote or hybrid working", (r"\bremote[- ]first\b", r"\bfully remote\b", r"\bwork from (?:home|anywhere)\b", r"\bhybrid (?:working|work|model|policy)\b", r"\bremote[- ]friendly\b")),
    "equity": ("Equity", (r"\bstock options?\b", r"\bequity\b", r"\bshare (?:option|scheme|plan)s?\b", r"\brsus?\b", r"\bemployee share\b")),
    "learning_budget": ("Learning budget", (r"\blearning (?:budget|allowance|stipend)\b", r"\b(?:training|education|conference) (?:budget|allowance)\b", r"\bprofessional development (?:budget|fund|allowance)\b", r"\bcertification (?:support|budget|reimbursement)\b")),
    "parental_leave": ("Parental leave", (r"\bparental leave\b", r"\bmaternity\b", r"\bpaternity\b", r"\badoption leave\b", r"\bfamily leave\b")),
    "health": ("Health and medical", (r"\bhealth (?:insurance|cover|care|plan)\b", r"\bmedical (?:insurance|cover|plan)\b", r"\bprivate (?:medical|health)\b", r"\bdental\b", r"\bwellbeing (?:programme|program|allowance|budget)\b")),
    "flexible_hours": ("Flexible hours", (r"\bflexible (?:working|hours|schedule|work)\b", r"\bflexi[- ]?time\b", r"\bcompressed hours\b", r"\b4[- ]day (?:work )?week\b")),
    "bonus": ("Bonus", (r"\b(?:annual|performance|discretionary|signing|sign-on|referral) bonus\b", r"\bbonus scheme\b", r"\bprofit[- ]sharing\b")),
}
_COMPILED = {key: (label, [re.compile(pattern, re.IGNORECASE) for pattern in patterns]) for key, (label, patterns) in TAXONOMY.items()}


def _snippet(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    stops = [pos for pos in (text.find(".", end), text.find("\n", end)) if pos != -1]
    right = min(stops) if stops else len(text)
    sentence = text[left:right]
    if len(sentence) > SNIPPET_CHARS:
        offset = max(0, start - left - SNIPPET_CHARS // 2)
        sentence = sentence[offset : offset + SNIPPET_CHARS]
    return redact(" ".join(sentence.split()))


def extract_benefits(descriptions: Iterable[str | None]) -> list[dict[str, Any]]:
    """Per benefit: jobs mentioning it, share of the company's jobs and one evidence snippet.

    A benefit is reported only when at least MIN_JOBS jobs or at least MIN_SHARE of the jobs mention it.
    """
    texts = [text or "" for text in descriptions]
    total = len(texts)
    if total == 0:
        return []
    found: list[dict[str, Any]] = []
    for key, (label, patterns) in _COMPILED.items():
        jobs = 0
        evidence: str | None = None
        for text in texts:
            hit = next((match for pattern in patterns if (match := pattern.search(text))), None)
            if hit is None:
                continue
            jobs += 1
            if evidence is None:
                evidence = _snippet(text, hit.start(), hit.end())
        share = jobs / total
        if jobs and (jobs >= MIN_JOBS or share >= MIN_SHARE):
            found.append({"key": key, "label": label, "jobs": jobs, "share": round(share, 2), "evidence": evidence or ""})
    return sorted(found, key=lambda item: (-item["jobs"], item["key"]))
