"""No-invention guardrail. Generated text may only reuse facts that are in the user's own CV content.

Pure functions, no database. A violation blocks a rewrite suggestion; user-typed edits are only flagged.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.classifier import SKILL_CATALOG, match_skill

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

_WORD = re.compile(r"[^\W\d_](?:[\w'’+#.-]*[^\W_])?|[^\W\d_]", re.UNICODE)
_NUMBER = re.compile(r"(?<![\w.])([£$€]\s?)?(\d[\d,]*(?:\.\d+)?)(\s?%)?")
_MONTH_YEAR = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+((?:19|20)\d{2})\b", re.IGNORECASE)
_DEGREE = re.compile(r"\b(?:b\.?sc|m\.?sc|ph\.?d|mba|bachelor(?:'s|’s|s)?|doctorate|masters?|master(?:'s|’s))\b", re.IGNORECASE)
_QUALIFICATION = re.compile(r"\b(certified|chartered|licensed|licenced|accredited)\b", re.IGNORECASE)
_FLUENT = re.compile(r"\bfluent in\s+([A-Za-z]+)", re.IGNORECASE)
_SENIOR_TITLE = re.compile(
    r"\b(?:senior|junior|lead|principal|staff|chief|head of|director of|vice president|vp of)\s+(?:[A-Za-z&-]+\s+){0,2}?"
    r"(?:engineer|developer|architect|analyst|scientist|consultant|manager|administrator|director|officer|designer)\b",
    re.IGNORECASE,
)
_TITLE_NOUNS = frozenset({"manager", "director", "architect", "consultant", "officer", "cto", "ceo", "cio", "vp", "president", "head"})
_MONTH_WORDS = frozenset({"january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december", "sept", *MONTHS})
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_NAME_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
MAX_NAME_TOKENS = 4
# Words that put a following ordinary-word name in employer position ("worked at bright", "Joined Target").
_EMPLOYER_CUES = frozenset({"at", "joined", "left"})
# A single-token company name counts as an ordinary English word when its share of the pyspellchecker
# corpus is at least this. "apple", "shell", "target" and "wise" are above it; "stripe", "oracle" and
# "amazon" are below it. Ordinary words are only flagged when capitalised and not at the start of a sentence, or when they follow
# an employer cue word (_EMPLOYER_CUES) in any case.
COMMON_WORD_FREQUENCY = 3e-6


@dataclass
class GuardrailResult:
    ok: bool
    violations: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "violations": list(self.violations)}


@dataclass
class SourceFacts:
    text: str
    vocab: frozenset[str]
    numbers: frozenset[str]
    month_years: frozenset[tuple[str, str]]
    skills: frozenset[str]
    titles: tuple[str, ...]


@lru_cache(maxsize=1)
def _tech_terms() -> frozenset[str]:
    terms: set[str] = set()
    for line in (DATA_DIR / "tech_terms.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            terms.add(line)
    return frozenset(terms)


@lru_cache(maxsize=1)
def _sentence_starters() -> frozenset[str]:
    words: set[str] = set()
    for line in (DATA_DIR / "guardrail_sentence_starters.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            words.add(line)
    return frozenset(words)
def normalise_name(value: str) -> str:
    """Lower case, punctuation stripped, single spaces: 'Initech, Ltd.' becomes 'initech ltd'."""
    return " ".join(t.lower() for t in _NAME_TOKEN.findall(value or ""))
def known_company_names(db: Any) -> frozenset[str]:
    """Normalised names from the companies table, for the employer check in check_generated."""
    from app.models import Company
    names = (normalise_name(name) for (name,) in db.query(Company.name).all())
    return frozenset(n for n in names if n)
@lru_cache(maxsize=4096)
def _is_common_word(word: str) -> bool:
    from app.services.spellcheck import _speller
    return _speller().word_usage_frequency(word) >= COMMON_WORD_FREQUENCY
def content_text_items(content: dict[str, Any]) -> list[tuple[str, str]]:
    """Every user-visible string of the structured content with its path (for example experience.0.bullets.1)."""
    items: list[tuple[str, str]] = []
    contact = content.get("contact") or {}
    for key in ("name", "email", "phone", "location"):
        if contact.get(key):
            items.append((f"contact.{key}", str(contact[key])))
    for index, link in enumerate(contact.get("links") or []):
        items.append((f"contact.links.{index}", str(link)))
    if content.get("summary"):
        items.append(("summary", str(content["summary"])))
    for i, entry in enumerate(content.get("experience") or []):
        for key in ("title", "employer", "location", "start", "end"):
            if entry.get(key):
                items.append((f"experience.{i}.{key}", str(entry[key])))
        for j, bullet in enumerate(entry.get("bullets") or []):
            items.append((f"experience.{i}.bullets.{j}", str(bullet)))
    for i, edu in enumerate(content.get("education") or []):
        if edu.get("text"):
            items.append((f"education.{i}.text", str(edu["text"])))
    for i, skill in enumerate(content.get("skills") or []):
        items.append((f"skills.{i}", str(skill)))
    for section in ("certifications", "projects"):
        for i, text in enumerate(content.get(section) or []):
            items.append((f"{section}.{i}", str(text)))
    return items


def _month_index(name: str) -> int:
    return MONTHS.index(name[:3].lower()) + 1


def _parse_point(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    if value.strip().lower() in {"present", "current", "now"}:
        today = date.today()
        return today.year, today.month
    found = re.search(r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+)?((?:19|20)\d{2})", value, re.IGNORECASE)
    if not found:
        return None
    return int(found.group(2)), _month_index(found.group(1)) if found.group(1) else 1


def experience_years(content: dict[str, Any]) -> float:
    """Total years of dated work history, overlapping roles counted once."""
    spans: list[tuple[int, int]] = []
    for entry in content.get("experience") or []:
        start = _parse_point(entry.get("start"))
        end = _parse_point("Present" if entry.get("current") else entry.get("end")) or (start if start else None)
        if start and end:
            first, last = start[0] * 12 + start[1], end[0] * 12 + end[1]
            if last >= first:
                spans.append((first, last))
    spans.sort()
    total, cursor = 0, None
    for first, last in spans:
        if cursor is None or first > cursor:
            total += last - first
            cursor = last
        elif last > cursor:
            total += last - cursor
            cursor = last
    return total / 12


def _words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text)}


def _normalise_number(raw: str) -> str:
    value = raw.replace(",", "")
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value.lstrip("0") or "0"


def _numbers(text: str) -> set[str]:
    return {_normalise_number(m.group(2)) for m in _NUMBER.finditer(text)}


def _month_years(text: str) -> set[tuple[str, str]]:
    return {(m.group(1).lower(), m.group(2)) for m in _MONTH_YEAR.finditer(text)}


def build_source_facts(content: dict[str, Any]) -> SourceFacts:
    items = content_text_items(content)
    text = "\n".join(value for _, value in items)
    lowered = text.lower()
    numbers = _numbers(text)
    years = experience_years(content)
    numbers.update({_normalise_number(str(int(years))), _normalise_number(str(round(years)))})
    skills = frozenset(name for name in SKILL_CATALOG if match_skill(name, text) is not None)
    titles = tuple(str(e["title"]).lower() for e in content.get("experience") or [] if e.get("title"))
    return SourceFacts(text=lowered, vocab=frozenset(_words(text)), numbers=frozenset(numbers), month_years=frozenset(_month_years(text)), skills=skills, titles=titles)


def _extend(facts: SourceFacts, allow: Iterable[str] | None) -> SourceFacts:
    extra = " ".join(a for a in (allow or []) if a)
    if not extra:
        return facts
    return SourceFacts(
        text=facts.text + "\n" + extra.lower(),
        vocab=facts.vocab | frozenset(_words(extra)),
        numbers=facts.numbers | frozenset(_numbers(extra)),
        month_years=facts.month_years,
        skills=facts.skills | frozenset(name for name in SKILL_CATALOG if match_skill(name, extra) is not None),
        titles=facts.titles,
    )


def _classify_number(match: re.Match[str]) -> str:
    if match.group(3):
        return "percentage"
    if match.group(1):
        return "currency"
    digits = match.group(2)
    if re.fullmatch(r"(?:19|20)\d{2}", digits):
        return "year"
    return "number"


def _degree_key(word: str) -> str:
    return re.sub(r"s$", "", re.sub(r"['’]s$", "s", re.sub(r"[.]", "", word.lower())))


def check_generated(
    text: str, facts: SourceFacts, allow: Iterable[str] | None = None, known_names: frozenset[str] | None = None
) -> GuardrailResult:
    """allow: extra strings that may appear, for letters the target job's company name and title.
    known_names: normalised employer and company names (known_company_names). A 1 to 4 word window of the text that
    equals one is an 'employer' violation unless the name is in the CV text or allow. Documented limit: a lower case
    unknown word that is not a known name or tech term is not flagged."""
    facts = _extend(facts, allow)
    seen: set[tuple[str, str]] = set()
    violations: list[dict[str, str]] = []

    def flag(kind: str, value: str) -> None:
        if (kind, value) not in seen:
            seen.add((kind, value))
            violations.append({"kind": kind, "value": value})

    lowered = text.lower()
    for name in SKILL_CATALOG:
        if name not in facts.skills and match_skill(name, text) is not None:
            flag("skill", name)
    present = _words(text)
    for term in sorted(present & _tech_terms()):
        if term not in facts.vocab:
            flag("tech_term", term)
    starters = _sentence_starters()
    sentences = _SENTENCE_SPLIT.split(text)
    for sentence in sentences:
        tokens = _WORD.findall(sentence)
        for index, token in enumerate(tokens):
            if token.lower() in _MONTH_WORDS:
                continue
            if index == 0 and token.lower() in starters:
                continue
            if token[0].isupper() and not token.isupper() and token.lower() not in facts.vocab:
                flag("proper_noun", token)
            elif token.isupper() and len(token) > 1 and token.lower() not in facts.vocab and token.lower() not in _tech_terms():
                flag("proper_noun", token)
    if known_names:
        cv_text = f" {normalise_name(facts.text)} "
        for sentence in sentences:
            words = _NAME_TOKEN.findall(sentence)
            for start in range(len(words)):
                for size in range(1, MAX_NAME_TOKENS + 1):
                    window = words[start:start + size]
                    if len(window) < size:
                        break
                    key = " ".join(w.lower() for w in window)
                    if key not in known_names or f" {key} " in cv_text:
                        continue
                    cued = start > 0 and words[start - 1].lower() in _EMPLOYER_CUES
                    if size == 1 and _is_common_word(key) and not cued and (start == 0 or not window[0][0].isupper()):
                        continue
                    flag("employer", " ".join(window))
    for match in _MONTH_YEAR.finditer(text):
        pair = (match.group(1).lower(), match.group(2))
        if pair not in facts.month_years:
            flag("month_year", f"{match.group(1).title()} {match.group(2)}")
    for match in _NUMBER.finditer(text):
        value = _normalise_number(match.group(2))
        if value not in facts.numbers:
            flag(_classify_number(match), match.group(0).strip())
    degree_vocab = {_degree_key(w) for w in facts.vocab}
    for match in _DEGREE.finditer(text):
        if _degree_key(match.group(0)) not in degree_vocab:
            flag("degree", match.group(0))
    for match in _SENIOR_TITLE.finditer(text):
        phrase = re.sub(r"\s+", " ", match.group(0).lower())
        if phrase not in re.sub(r"\s+", " ", facts.text):
            flag("job_title", match.group(0))
    for noun in sorted(present & _TITLE_NOUNS):
        if noun not in facts.vocab:
            flag("job_title", noun)
    for match in _QUALIFICATION.finditer(text):
        if match.group(1).lower() not in facts.vocab:
            flag("qualification", match.group(1).lower())
    for match in _FLUENT.finditer(lowered):
        if match.group(0) not in facts.text:
            flag("qualification", match.group(0))
    return GuardrailResult(ok=not violations, violations=violations)
