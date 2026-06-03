from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = unescape(str(value))
    text = _TAG_RE.sub(" ", text)
    return _WS_RE.sub(" ", text).strip()


def split_location(location: str | None) -> tuple[str | None, str | None]:
    if not location:
        return None, None
    cleaned = clean_text(location)
    if not cleaned:
        return None, None
    parts = [part.strip() for part in re.split(r",|/|\|", cleaned) if part.strip()]
    if len(parts) >= 2:
        return parts[0], parts[-1]
    lowered = cleaned.lower()
    if "remote" in lowered:
        return "Remote", None
    return cleaned, None


def parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, (int, float)):
        # Lever createdAt is milliseconds since epoch.
        timestamp = float(value) / 1000 if value > 10_000_000_000 else float(value)
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).date()
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(text).date()
    except (TypeError, ValueError):
        return None


def content_hash(source: str, company_name: str, title: str, description: str) -> str:
    payload = "\n".join(
        [source.strip().lower(), company_name.strip().lower(), title.strip().lower(), clean_text(description).lower()]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def detect_remote_policy(title: str, location: str | None, description: str) -> str:
    text = f"{title} {location or ''} {description}".lower()
    if any(token in text for token in ("hybrid", "part remote", "partially remote")):
        return "hybrid"
    if any(token in text for token in ("onsite", "on-site", "office based", "office-based")):
        return "onsite"
    if "remote" not in text and "work from home" not in text and "distributed" not in text:
        return "unknown"
    if any(token in text for token in ("worldwide", "anywhere", "global", "emea", "apac")):
        return "remote_worldwide"
    if any(token in text for token in ("uk only", "united kingdom", "remote uk", "based in the uk")):
        return "remote_uk"
    if any(
        token in text
        for token in (
            "us only",
            "u.s. only",
            "usa only",
            "united states",
            "remote us",
            "remote, us",
            "remote - us",
            "remote (us",
            "within the us",
            "continental us",
        )
    ):
        return "remote_us_only"
    return "remote_worldwide"


def detect_employment_type(title: str, commitment: str | None, description: str) -> str:
    text = f"{title} {commitment or ''} {description}".lower()
    if any(token in text for token in ("contract", "contractor", "freelance", "c2c", "corp-to-corp")):
        return "contract"
    if any(token in text for token in ("intern", "internship")):
        return "internship"
    if any(token in text for token in ("temporary", "temp ", "fixed-term", "fixed term")):
        return "temporary"
    if any(token in text for token in ("full-time", "full time", "permanent", "employee")):
        return "permanent"
    return "unknown"


def restricted_contractor_flags(text: str) -> list[str]:
    checks = {
        "W2 only": r"\bw-?2 only\b|\bw2\b",
        "US citizens only": r"us citizens? only|u\.s\. citizens? only|must be a us citizen",
        "green card only": r"green card only|green card holder",
        "clearance required": r"clearance required|security clearance|active clearance",
        "continental US only": r"continental us only|continental u\.s\. only|contiguous us only",
        "no C2C": r"no c2c|no corp-to-corp|no corp to corp",
    }
    lowered = text.lower()
    return [label for label, pattern in checks.items() if re.search(pattern, lowered)]


def append_flags_to_description(description: str, flags: list[str]) -> str:
    if not flags:
        return description
    flag_text = "; ".join(flags)
    return f"{description}\n\nSkillRadar contractor fit flags: {flag_text}."
