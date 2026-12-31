"""Heading-based structure parser for resume text. Pure and deterministic; never raises on odd input."""
from __future__ import annotations
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from app.services.resume_parser import DATE_RANGE_PATTERN, EDUCATION_PATTERN, TITLE_PATTERN, extract_education
HEADING_SYNONYMS: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "profile", "personal profile", "professional profile", "professional summary", "personal statement", "career summary", "career objective", "objective", "about me", "executive summary"),
    "experience": ("experience", "work experience", "professional experience", "employment history", "employment", "work history", "career history", "relevant experience", "experience and achievements"),
    "education": ("education", "education and training", "academic background", "academic qualifications", "qualifications", "education and qualifications"),
    "skills": ("skills", "key skills", "technical skills", "core skills", "core competencies", "skills and tools", "technologies", "tech stack", "skills and technologies", "technical proficiencies"),
    "certifications": ("certifications", "certificates", "licences", "licenses", "certifications and licences", "professional qualifications", "professional development", "training"),
    "projects": ("projects", "personal projects", "selected projects", "key projects", "open source", "open source projects"),
    "other": ("languages", "interests", "hobbies", "references", "additional information", "awards", "publications", "volunteering", "achievements"),
}
_HEADING_LOOKUP = {phrase: section for section, phrases in HEADING_SYNONYMS.items() for phrase in phrases}
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_PATTERN = re.compile(r"(?<![\w/])(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?){2,4}\d{2,4}(?![\w/])")
LINK_PATTERN = re.compile(r"(?:https?://|www\.)\S+|(?:linkedin\.com|github\.com|gitlab\.com)/\S+", re.IGNORECASE)
LOCATION_PATTERN = re.compile(r"^[A-Z][A-Za-z.'-]+(?: [A-Z][A-Za-z.'-]+)*,\s*[A-Z][A-Za-z.'-]+(?: [A-Z][A-Za-z.'-]+)*$")
BULLET_PATTERN = re.compile(r"^\s*(?:[-*•·▪◦●■–—]|\d{1,2}[.)])\s+")
MAX_LINES = 3000
TRACKING_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "igshid", "si", "ref", "ref_src", "trk", "trkinfo", "originalsubdomain"})
def normalise_link(raw: str) -> str | None:
    """Trim punctuation and drop tracking parameters. Never fetches anything; None when it is not a web address."""
    text = raw.strip().rstrip(".,;)")
    if not text:
        return None
    parts = urlsplit(text if "://" in text else f"https://{text}")
    if not parts.netloc or "." not in parts.netloc:
        return None
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not (k.lower().startswith("utm_") or k.lower() in TRACKING_PARAMS)]
    rebuilt = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))
    return rebuilt if "://" in text else rebuilt.split("://", 1)[1]


def link_kind(url: str) -> str:
    """linkedin, github, other (GitLab, Bitbucket) or portfolio, decided by host only."""
    host = (urlsplit(url if "://" in url else f"https://{url}").hostname or "").lower()
    for domain, kind in (("linkedin.com", "linkedin"), ("github.com", "github"), ("gitlab.com", "other"), ("bitbucket.org", "other")):
        if host == domain or host.endswith("." + domain):
            return kind
    return "portfolio"


def heading_section(line: str) -> str | None:
    cleaned = re.sub(r"[:\s]+$", "", line.strip()).lower().replace("&", "and")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned or len(cleaned) > 45:
        return None
    return _HEADING_LOOKUP.get(cleaned)
def _empty() -> dict[str, Any]:
    return {
        "contact": {"name": None, "email": None, "phone": None, "location": None, "links": []},
        "summary": "",
        "experience": [],
        "education": [],
        "skills": [],
        "certifications": [],
        "projects": [],
        "sections": [],
    }
def parse_resume_structure(text: str) -> dict[str, Any]:
    try:
        return _parse(text or "")
    except Exception:  # noqa: BLE001  (odd input must not break the check)
        return _empty()
def _parse(text: str) -> dict[str, Any]:
    result = _empty()
    lines = [line.rstrip() for line in text.replace("\r", "").split("\n")[:MAX_LINES]]
    sections: dict[str, list[str]] = {}
    header: list[str] = []
    current: str | None = None
    order: list[str] = []
    for line in lines:
        section = heading_section(line)
        if section is not None:
            current = section
            if section not in order:
                order.append(section)
            sections.setdefault(section, [])
            continue
        if current is None:
            header.append(line)
        else:
            sections[current].append(line)
    result["sections"] = order
    result["contact"] = _parse_contact(header, text)
    result["summary"] = " ".join(line.strip() for line in sections.get("summary", []) if line.strip())[:1500]
    result["experience"] = _parse_experience(sections.get("experience", []))
    result["education"] = _parse_education(sections.get("education", []), text)
    result["skills"] = _parse_skills(sections.get("skills", []))
    result["certifications"] = [_strip_bullet(line)[:200] for line in sections.get("certifications", []) if line.strip()][:30]
    result["projects"] = [_strip_bullet(line)[:200] for line in sections.get("projects", []) if line.strip()][:30]
    return result
def _strip_bullet(line: str) -> str:
    return BULLET_PATTERN.sub("", line).strip()
def _parse_contact(header: list[str], full_text: str) -> dict[str, Any]:
    head_text = "\n".join(header[:12]) or "\n".join(full_text.split("\n")[:12])
    email = EMAIL_PATTERN.search(head_text) or EMAIL_PATTERN.search(full_text)
    links = [link for link in (normalise_link(m.group(0)) for m in LINK_PATTERN.finditer(head_text)) if link]
    phone = None
    for match in PHONE_PATTERN.finditer(EMAIL_PATTERN.sub(" ", LINK_PATTERN.sub(" ", head_text))):
        digits = re.sub(r"\D", "", match.group(0))
        if 9 <= len(digits) <= 15 and not re.fullmatch(r"(?:19|20)\d{2}(?:19|20)\d{2}", digits):
            phone = match.group(0).strip()
            break
    name = None
    location = None
    for index, line in enumerate(header[:12]):
        stripped = line.strip()
        if not stripped:
            continue
        if name is None and index < 4 and _looks_like_name(stripped):
            name = stripped
            continue
        for segment in re.split(r"\s*[|•·;]\s*|\s{3,}", stripped):
            segment = segment.strip()
            if location is None and LOCATION_PATTERN.match(segment) and not EMAIL_PATTERN.search(segment):
                location = segment
    return {"name": name, "email": email.group(0) if email else None, "phone": phone, "location": location, "links": list(dict.fromkeys(links))[:5]}
def _looks_like_name(line: str) -> bool:
    if len(line) > 50 or re.search(r"[\d@/:|]", line) or heading_section(line):
        return False
    words = line.split()
    if not 2 <= len(words) <= 4:
        return False
    if TITLE_PATTERN.search(line):
        return False
    return all(re.fullmatch(r"[^\W\d_][\w'’.-]*", w) and w[0].isupper() for w in words)
def _format_date(month: str | None, year: str | None) -> str | None:
    if not year:
        return None
    return f"{month[:3].title()} {year}" if month else year
def _parse_experience(lines: list[str]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    pending: list[str] = []
    current: dict[str, Any] | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        match = DATE_RANGE_PATTERN.search(line)
        if match and not BULLET_PATTERN.match(line):
            rest = (line[: match.start()] + " " + line[match.end() :]).strip(" \t-–—|,()")
            header_lines = [h for h in (pending[-2:] + ([rest] if rest else [])) if h]
            is_current = bool(match.group("now"))
            current = {
                **_split_header(" | ".join(header_lines)),
                "start": _format_date(match.group("sm"), match.group("sy")),
                "end": "Present" if is_current else _format_date(match.group("em"), match.group("ey")),
                "current": is_current,
                "bullets": [],
            }
            entries.append(current)
            pending = []
        elif BULLET_PATTERN.match(line):
            if current is not None:
                current["bullets"].append(_strip_bullet(line)[:400])
            pending = []
        elif len(line) > 80 or line.endswith("."):
            if current is not None:
                current["bullets"].append(line[:400])
            pending = []
        else:
            pending.append(line)
    return entries[:30]
def _split_header(header: str) -> dict[str, Any]:
    segments = [s.strip() for s in re.split(r"\s+\|\s+|\s+[–—-]\s+|\s+at\s+|\s+@\s+", header) if s.strip()]
    if len(segments) == 1:
        segments = [s.strip() for s in segments[0].split(",") if s.strip()]
    title = next((s for s in segments if TITLE_PATTERN.search(s)), segments[0] if segments else None)
    others = [s for s in segments if s is not title]
    employer = others[0] if others else None
    location = ", ".join(others[1:]) if len(others) > 1 else None
    return {"title": title, "employer": employer, "location": location}
def _parse_education(lines: list[str], full_text: str) -> list[dict[str, Any]]:
    items = [_strip_bullet(line) for line in lines if line.strip()]
    if not items:
        items = extract_education(full_text)
    return [{"text": item[:200], "has_degree": bool(EDUCATION_PATTERN.search(item))} for item in items[:10]]
def _parse_skills(lines: list[str]) -> list[str]:
    skills: list[str] = []
    for line in lines:
        body = _strip_bullet(line)
        if ":" in body and len(body.split(":", 1)[0]) <= 30:
            body = body.split(":", 1)[1]
        for part in re.split(r"[,;|•·]", body):
            part = part.strip()
            if 1 <= len(part) <= 40 and part.lower() not in {s.lower() for s in skills}:
                skills.append(part)
    return skills[:80]
