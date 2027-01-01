"""Heuristic ATS readiness check. Our own score, not the result of any real ATS."""
from __future__ import annotations
import math
import re
from collections import defaultdict
from functools import lru_cache
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Job, JobSkill, Skill
from app.services.classifier import SKILL_CATALOG, match_skill
from app.services.job_origin import LIVE_SOURCES
from app.services.matching import _skill_weight
from app.services.resume_inspect import FileFacts
WEIGHTS: dict[str, int] = {
    "text_extractable": 10,
    "file_type": 5,
    "formatting_risks": 10,
    "section_headings": 10,
    "contact_details": 8,
    "date_consistency": 7,
    "keyword_coverage": 25,
    "quantified_achievements": 10,
    "length": 5,
    "spelling_grammar": 10,
}
LABELS = {
    "text_extractable": "Text can be read from the file",
    "file_type": "File type",
    "formatting_risks": "Formatting that parsers struggle with",
    "section_headings": "Standard section headings",
    "contact_details": "Contact details",
    "date_consistency": "Dates in work history",
    "keyword_coverage": "Keywords from the target",
    "quantified_achievements": "Quantified achievements",
    "length": "Length",
    "spelling_grammar": "Spelling and grammar",
}
FILE_LEVEL = ("text_extractable", "file_type", "formatting_risks")
TOP_ROLE_KEYWORDS = 15
KEYWORD_WARNING = "Only add keywords for skills you really have. Claiming skills you lack tends to fail at interview."
DISCLAIMER = "This is SkillRadar's own heuristic score. It is not the result of any real applicant tracking system."
def status_for(credit: float) -> str:
    return "pass" if credit >= 0.9 else ("warn" if credit >= 0.5 else "fail")
def band_for(score: int) -> str:
    return "good" if score >= 80 else ("needs_work" if score >= 60 else "at_risk")
def _check(check_id: str, credit: float, message: str, fixes: list[str] | None = None) -> dict[str, Any]:
    credit = max(0.0, min(1.0, credit))
    return {"id": check_id, "label": LABELS[check_id], "weight": WEIGHTS[check_id], "credit": round(credit, 2), "status": status_for(credit), "message": message, "fixes": fixes or []}
def _not_assessed(check_id: str, reason: str) -> dict[str, Any]:
    return {"id": check_id, "label": LABELS[check_id], "weight": WEIGHTS[check_id], "credit": None, "status": "not_assessed", "message": reason, "fixes": []}
# ---------------------------------------------------------------- targets
def target_from_job(job: Job) -> dict[str, Any]:
    weights: dict[str, int] = {}
    for row in job.skills or []:
        if row.skill is not None:
            weights[row.skill.name] = max(weights.get(row.skill.name, 0), _skill_weight(bool(row.is_core), bool(row.is_required)))
    keywords = [{"name": name, "weight": weight} for name, weight in sorted(weights.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {"kind": "job", "label": job.title, "keywords": keywords}
def target_from_role(db: Session, role: str) -> dict[str, Any]:
    # Column rows, not Job entities: a role family can have thousands of open jobs and only the skill names and flags are used.
    rows = (
        db.query(JobSkill.job_id, Skill.name, JobSkill.is_core, JobSkill.is_required)
        .join(Job, Job.id == JobSkill.job_id)
        .join(Skill, Skill.id == JobSkill.skill_id)
        .filter(Job.role_family == role, Job.status == "open", Job.source.in_(sorted(LIVE_SOURCES)))
        .order_by(JobSkill.job_id, JobSkill.id)
        .all()
    )
    totals: dict[str, int] = defaultdict(int)
    seen: set[tuple[int, str]] = set()
    for job_id, name, is_core, is_required in rows:
        if (job_id, name) in seen:
            continue
        seen.add((job_id, name))
        totals[name] += _skill_weight(bool(is_core), bool(is_required))
    top = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_ROLE_KEYWORDS]
    return {"kind": "role", "label": role, "keywords": [{"name": name, "weight": weight} for name, weight in top]}
# ----------------------------------------------------------------- checks
def _words(text: str) -> int:
    return len(re.findall(r"\b[\w'’-]+\b", text))
def _file_checks(facts: FileFacts) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    total_chars = sum(facts.chars_per_page)
    per_page = total_chars / max(1, len(facts.chars_per_page))
    if total_chars < 200 or (facts.kind == "pdf" and per_page < 100):
        checks.append(_check("text_extractable", 0.0, "Almost no text could be read. The file may be a scanned image.", ["Export the CV as text-based PDF or DOCX from your editor instead of scanning or screenshotting it."]))
    elif per_page < 400 and facts.kind == "pdf":
        checks.append(_check("text_extractable", 0.6, "Very little text per page was readable.", ["Check that the PDF is not partly images, and re-export it from your editor."]))
    else:
        checks.append(_check("text_extractable", 1.0, "Text was extracted from every page."))
    if facts.kind in {"pdf", "docx"}:
        checks.append(_check("file_type", 1.0, f"{facts.kind.upper()} is widely accepted by applicant tracking systems."))
    else:
        checks.append(_check("file_type", 0.7, "Plain text is readable by every system but loses all layout.", ["Upload a DOCX or text-based PDF unless the employer asks for plain text."]))
    credit, problems, fixes = 1.0, [], []
    if facts.tables:
        credit -= min(0.5, 0.25 * facts.tables)
        problems.append(f"{facts.tables} table(s)")
        fixes.append("Replace tables with simple paragraphs and bullet lists. Many parsers read table cells out of order.")
    if facts.columns > 1:
        credit -= 0.4
        problems.append("multiple columns")
        fixes.append("Use a single column. Move side-column content such as skills into its own section below the profile.")
    if facts.images:
        credit -= 0.2
        problems.append(f"{facts.images} image(s)")
        fixes.append("Remove photos, logos and icons. Parsers ignore images and a photo adds nothing in the UK.")
    if facts.text_boxes:
        credit -= 0.3
        problems.append(f"{facts.text_boxes} text box(es)")
        fixes.append("Move text-box content into normal paragraphs. Text boxes are often skipped entirely.")
    if facts.header_footer_text:
        credit -= 0.2
        problems.append("text in header or footer")
        fixes.append("Put contact details in the main body. Many parsers ignore headers and footers.")
    if facts.nonstandard_fonts:
        credit -= 0.1
        problems.append("uncommon fonts: " + ", ".join(facts.nonstandard_fonts[:3]))
        fixes.append("Use a common font such as Arial, Calibri or Liberation Sans.")
    message = "No layout features that commonly break parsers." if not problems else "Found " + ", ".join(problems) + "."
    checks.append(_check("formatting_risks", credit, message, fixes))
    return checks
def _headings_check(structure: dict[str, Any]) -> dict[str, Any]:
    found = set(structure.get("sections", []))
    core = {"experience": "Work experience", "education": "Education", "skills": "Skills"}
    missing = [label for key, label in core.items() if key not in found]
    credit = (len(core) - len(missing)) / len(core) * 0.9 + (0.1 if "summary" in found else 0.0)
    fixes = [f"Add a '{label}' heading on its own line." for label in missing]
    if "summary" not in found:
        fixes.append("Add a short 'Personal profile' section at the top.")
    message = "Standard headings found: " + ", ".join(sorted(found & {*core, "summary"})) + "." if found & {*core, "summary"} else "No standard section headings were found."
    return _check("section_headings", credit, message, fixes)
def _contact_check(structure: dict[str, Any]) -> dict[str, Any]:
    contact = structure.get("contact", {})
    parts = (("email", 0.4, "Add your email address near the top of the CV."), ("phone", 0.3, "Add a phone number near the top of the CV."), ("location", 0.15, "Add your town or city and country, for example 'Leeds, UK'. A full home address is not needed."), ("name", 0.15, "Put your full name on the first line."))
    credit = sum(weight for key, weight, _ in parts if contact.get(key))
    fixes = [fix for key, _, fix in parts if not contact.get(key)]
    missing = [key for key, _, _ in parts if not contact.get(key)]
    return _check("contact_details", credit, "All contact details found." if not missing else "Missing: " + ", ".join(missing) + ".", fixes)
def _dates_check(structure: dict[str, Any]) -> dict[str, Any]:
    entries = structure.get("experience", [])
    if not entries:
        return _check("date_consistency", 0.0, "No dated work history was found.", ["List each role with dates in one format, for example 'Mar 2021 – Present'."])
    complete = sum(1 for e in entries if e.get("start") and e.get("end"))
    credit = complete / len(entries)
    fixes: list[str] = []
    if complete < len(entries):
        fixes.append("Give every role a start and end date, or 'Present' for your current job.")
    formats = {"month_year" if re.match(r"[A-Z][a-z]{2} \d{4}$", str(e.get("start"))) else "year" for e in entries if e.get("start")}
    if len(formats) > 1:
        credit -= 0.2
        fixes.append("Use one date format throughout, for example 'Mar 2021'.")
    years = [int(m.group(0)) for e in entries if (m := re.search(r"\d{4}", str(e.get("start") or "")))]
    if len(years) > 1 and years != sorted(years, reverse=True):
        credit -= 0.2
        fixes.append("List roles in reverse chronological order, newest first.")
    return _check("date_consistency", credit, f"{complete} of {len(entries)} roles have complete dates.", fixes)
@lru_cache(maxsize=1024)  # pure in (name, text); the sentence scan in match_skill costs about 2 ms per keyword on a long CV
def _keyword_present(name: str, text: str) -> bool:
    if name in SKILL_CATALOG:
        return match_skill(name, text) is not None
    return re.search(r"(?<![\w])" + re.escape(name.lower()) + r"(?![\w])", text.lower()) is not None
def _keyword_check(text: str, target: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    keywords = target["keywords"]
    total = sum(k["weight"] for k in keywords)
    matched = [k for k in keywords if _keyword_present(k["name"], text)]
    missing = [k for k in keywords if k not in matched]
    credit = sum(k["weight"] for k in matched) / total
    fixes = [f"If you have used {k['name']}, name it in your skills section and in a bullet that shows what you did with it." for k in missing[:5]]
    if missing:
        fixes.append(KEYWORD_WARNING)
    message = f"{len(matched)} of {len(keywords)} keywords for '{target['label']}' appear in your CV."
    return _check("keyword_coverage", credit, message, fixes), missing, [k["name"] for k in matched]
_NUMBER = re.compile(r"\d|%|£|\$|€")
def _quantified_check(structure: dict[str, Any], text: str) -> dict[str, Any]:
    bullets = [b for e in structure.get("experience", []) for b in e.get("bullets", [])]
    if not bullets:
        bullets = [re.sub(r"^\s*[-*•·▪◦●■–—]\s*", "", line) for line in text.split("\n") if re.match(r"^\s*[-*•·▪◦●■–—]\s+", line)]
    if not bullets:
        return _check("quantified_achievements", 0.0, "No achievement bullets were found.", ["Describe each role with 3 to 5 bullets that start with a verb and say what changed, with a number where you have one."])
    quantified = sum(1 for b in bullets if _NUMBER.search(b))
    credit = min(1.0, (quantified / len(bullets)) / 0.4)
    fixes = [] if credit >= 0.9 else ["Add a real figure where you have one, such as time saved, users, cost, volume or team size. Do not estimate numbers you cannot support."]
    return _check("quantified_achievements", credit, f"{quantified} of {len(bullets)} bullets contain a number.", fixes)
def _length_check(text: str, facts: FileFacts | None) -> dict[str, Any]:
    words = _words(text)
    pages = facts.pages if facts is not None else max(1, math.ceil(words / 500))
    if words < 150:
        return _check("length", 0.4, f"Only {words} words.", ["Add detail about your roles, skills and achievements. A CV usually has 300 to 800 words."])
    if pages <= 2:
        return _check("length", 1.0, f"About {pages} page(s) and {words} words.")
    if pages == 3:
        return _check("length", 0.5, f"About {pages} pages.", ["Cut the CV to two pages. Drop roles older than 10 to 15 years or shorten them to one line."])
    return _check("length", 0.2, f"About {pages} pages.", ["Cut the CV to two pages. UK recruiters rarely read beyond that."])
def _spelling_check(text: str, issues: list[Any]) -> dict[str, Any]:
    weighted = sum(1.0 if i.kind == "spelling" else 0.5 for i in issues)
    credit = max(0.0, 1 - weighted * 20 / max(_words(text), 100))
    counts = {kind: sum(1 for i in issues if i.kind == kind) for kind in ("spelling", "variant", "grammar")}
    fixes = [f"Fix the {counts['spelling']} possible misspelling(s) listed in the spelling check."] if counts["spelling"] else []
    if counts["variant"]:
        fixes.append(f"Use one spelling variant throughout ({counts['variant']} word(s) use the other variant).")
    if counts["grammar"]:
        fixes.append(f"Review the {counts['grammar']} grammar note(s) in the spelling check.")
    return _check("spelling_grammar", credit, f"{counts['spelling']} spelling, {counts['variant']} variant and {counts['grammar']} grammar issue(s).", fixes)
# ------------------------------------------------------------------- main
def run_ats_check(text: str, structure: dict[str, Any], file_facts: FileFacts | None, target: dict[str, Any] | None, spell_issues: list[Any], variant: str = "en-GB") -> dict[str, Any]:
    checks: dict[str, dict[str, Any]] = {}
    if file_facts is not None:
        checks.update({c["id"]: c for c in _file_checks(file_facts)})
    else:
        for check_id in FILE_LEVEL:
            checks[check_id] = _not_assessed(check_id, "Upload your CV file to assess this.")
    checks["section_headings"] = _headings_check(structure)
    checks["contact_details"] = _contact_check(structure)
    checks["date_consistency"] = _dates_check(structure)
    missing_keywords: list[dict[str, Any]] = []
    matched_keywords: list[str] = []
    if target is not None and target["keywords"]:
        checks["keyword_coverage"], missing_keywords, matched_keywords = _keyword_check(text, target)
    else:
        reason = "The target has no skills on record." if target is not None else "Choose a job or a role to assess keywords."
        checks["keyword_coverage"] = _not_assessed("keyword_coverage", reason)
    checks["quantified_achievements"] = _quantified_check(structure, text)
    checks["length"] = _length_check(text, file_facts)
    checks["spelling_grammar"] = _spelling_check(text, spell_issues)
    ordered = [checks[check_id] for check_id in WEIGHTS]
    assessed = [c for c in ordered if c["status"] != "not_assessed"]
    assessed_weight = sum(c["weight"] for c in assessed)
    score = round(sum(c["credit"] * c["weight"] for c in assessed) / assessed_weight * 100) if assessed_weight else 0
    skipped = [c["id"] for c in ordered if c["status"] == "not_assessed"]
    return {
        "score": score,
        "band": band_for(score),
        "variant": variant,
        "checks": ordered,
        "score_basis": {"assessed_weight": assessed_weight, "total_weight": sum(WEIGHTS.values()), "not_assessed": skipped, "renormalised": bool(skipped)},
        "target": None if target is None else {"kind": target["kind"], "label": target["label"], "keyword_count": len(target["keywords"])},
        "matched_keywords": matched_keywords,
        "missing_keywords": missing_keywords,
        "keyword_warning": KEYWORD_WARNING if missing_keywords else None,
        "disclaimer": DISCLAIMER,
    }
