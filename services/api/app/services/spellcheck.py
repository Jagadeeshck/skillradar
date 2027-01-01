"""Local spelling, UK/US variant and grammar checks for resume text.
Engine: pyspellchecker (US word list, offline). UK spellings are accepted through a rule-based variant mapper.
Issues carry offsets and short words only; callers must never log the text.
"""
from __future__ import annotations
import json
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable
from app.services.classifier import SKILL_CATALOG
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VARIANTS = ("en-GB", "en-US")
MAX_ISSUES = 200
# pyspellchecker's candidates() searches edit distance 2 and takes 2 to 8 s for a word that is not in its list. A resume
# has dozens of such words (names, jargon), so suggestions are limited by count and by a time budget per call.
MAX_SUGGESTIONS = 15
SUGGEST_BUDGET_SECONDS = 1.5
@dataclass
class SpellIssue:
    kind: str  # spelling | variant | grammar
    offset: int
    length: int
    word: str
    suggestions: list[str] = field(default_factory=list)
    message: str = ""
@lru_cache(maxsize=1)
def _speller():  # type: ignore[no-untyped-def]
    from spellchecker import SpellChecker
    return SpellChecker(language="en")
@lru_cache(maxsize=1)
def _variant_data() -> tuple[dict[str, str], dict[str, str], frozenset[str]]:
    data = json.loads((DATA_DIR / "uk_us_variants.json").read_text(encoding="utf-8"))
    uk_to_us = data["uk_to_us"]
    return uk_to_us, {us: uk for uk, us in uk_to_us.items()}, frozenset(data["ize_exceptions"])
@lru_cache(maxsize=1)
def _static_whitelist() -> frozenset[str]:
    words: set[str] = set()
    for line in (DATA_DIR / "tech_terms.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            words.add(line)
    for name, (_category, aliases) in SKILL_CATALOG.items():
        for term in (name, *aliases):
            term = term.strip().lower()
            words.add(term)
            words.update(re.findall(r"[a-z]+", term))
    return frozenset(words)
_SUFFIXES = ("", "s", "es", "ed", "d", "ing", "ful", "less", "ly", "er", "ers", "ist", "ists", "ment", "ments")
_IZE_FAMILY = re.compile(r"^(?P<stem>[a-z]{3,}?)(?P<z>iz)(?P<end>e|es|ed|er|ers|ing|ation|ations)$")
_ISE_FAMILY = re.compile(r"^(?P<stem>[a-z]{3,}?)(?P<s>is)(?P<end>e|es|ed|er|ers|ing|ation|ations)$")
_YZE_FAMILY = re.compile(r"^(?P<stem>[a-z]{2,}?)yz(?P<end>e|es|ed|er|ers|ing)$")
_YSE_FAMILY = re.compile(r"^(?P<stem>[a-z]{2,}?)ys(?P<end>e|es|ed|er|ers|ing)$")
def classify_variant(word: str) -> tuple[str, str] | None:
    """Return ("uk"|"us", counterpart) for a word with a known UK/US spelling pair, else None."""
    w = word.lower()
    speller = _speller()
    uk_to_us, us_to_uk, ize_exceptions = _variant_data()
    for suffix in _SUFFIXES:
        if suffix and not w.endswith(suffix):
            continue
        stem = w[: len(w) - len(suffix)] if suffix else w
        if stem in uk_to_us:
            return "uk", uk_to_us[stem] + suffix
        if stem in us_to_uk:
            return "us", us_to_uk[stem] + suffix
    known = w in speller
    if not known:
        for pattern, middle in ((_ISE_FAMILY, "iz"), (_YSE_FAMILY, "yz")):
            found = pattern.match(w)
            if found:
                us = found.group("stem") + middle + found.group("end")
                if us in speller:
                    return "uk", us
        if re.search(r"our(?:s|ed|ing|ful|able)?$", w):
            us = re.sub(r"our(s|ed|ing|ful|able)?$", lambda m: "or" + (m.group(1) or ""), w)
            if us in speller:
                return "uk", us
        if re.search(r"ll(?:ed|ing|er|ers)$", w):
            us = re.sub(r"ll(ed|ing|er|ers)$", r"l\1", w)
            if us in speller:
                return "uk", us
        return None
    if w in ize_exceptions:
        return None
    for pattern, middle in ((_IZE_FAMILY, "is"), (_YZE_FAMILY, "ys")):
        found = pattern.match(w)
        if found:
            uk = found.group("stem") + middle + found.group("end")
            if uk not in speller:
                return "us", uk
    return None
def _match_case(original: str, replacement: str) -> str:
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement
# ------------------------------------------------------------ tokenisation
_TOKEN = re.compile(r"\S+")
_EDGE = "\"'“”‘’()[]{}<>.,;:!?*•·–—-"
_SENTENCE_END = re.compile(r"[.!?]$")
_BULLET = re.compile(r"^\s*(?:[-*•·▪◦●■–—]|\d{1,2}[.)])\s+")
_PREFIXES = frozenset({"multi", "non", "pre", "post", "anti", "co", "cross", "micro", "inter", "intra", "auto", "semi", "sub", "super", "over", "under", "re", "full", "end", "high", "low", "real", "open", "cloud", "data", "self"})
def _skip_token(token: str) -> bool:
    if "@" in token or re.search(r"https?:|www\.", token, re.IGNORECASE):
        return True
    if re.search(r"[\d/+#._]", token):
        return True
    letters = re.sub(r"[^A-Za-z]", "", token)
    if len(letters) >= 2 and letters.isupper():
        return True
    return bool(re.search(r"[a-z][A-Z]", token))
def _line_is_title_case(line: str) -> bool:
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'’-]*", line) if len(w) > 2]
    return len(words) >= 1 and sum(1 for w in words if w[0].isupper()) / len(words) >= 0.6
def _line_start(text: str, offset: int) -> int:
    return text.rfind("\n", 0, offset) + 1
class _SuggestBudget:
    """How many suggestions may still be computed in one check_text call, and until when."""
    def __init__(self, enabled: bool) -> None:
        self.left = MAX_SUGGESTIONS if enabled else 0
        self.deadline = time.monotonic() + SUGGEST_BUDGET_SECONDS
    def take(self) -> bool:
        if self.left <= 0 or time.monotonic() >= self.deadline:
            return False
        self.left -= 1
        return True
def check_text(text: str, variant: str = "en-GB", extra_terms: Iterable[str] = (), structure: dict[str, Any] | None = None, suggest: bool = True) -> list[SpellIssue]:
    """Spelling, variant, grammar and tense issues. `suggest=False` skips spelling suggestions (scoring only counts issues)."""
    if variant not in VARIANTS:
        raise ValueError("variant must be en-GB or en-US")
    issues: list[SpellIssue] = []
    try:
        issues.extend(_spelling_issues(text, variant, extra_terms, _SuggestBudget(suggest)))
        issues.extend(_grammar_issues(text))
        if structure:
            issues.extend(_tense_issues(text, structure))
    except Exception:  # noqa: BLE001  (never fail the whole check on odd input)
        pass
    issues.sort(key=lambda i: (i.offset, i.kind))
    return issues[:MAX_ISSUES]
def _spelling_issues(text: str, variant: str, extra_terms: Iterable[str], budget: _SuggestBudget) -> list[SpellIssue]:
    speller = _speller()
    whitelist = set(_static_whitelist())
    for term in extra_terms:
        term = (term or "").strip().lower()
        if term:
            whitelist.add(term)
            whitelist.update(re.findall(r"[a-z]+", term))
    issues: list[SpellIssue] = []
    sentence_start = True
    for match in _TOKEN.finditer(text):
        raw = match.group(0)
        stripped = raw.strip(_EDGE)
        at_start = sentence_start
        line_start = _line_start(text, match.start())
        sentence_start = bool(_SENTENCE_END.search(raw)) or text[match.end() : match.end() + 1] == "\n"
        if not stripped or _skip_token(stripped):
            continue
        offset = match.start() + raw.index(stripped)
        parts = stripped.split("-")
        cursor = 0
        for part in parts:
            part_offset = offset + stripped.index(part, cursor) if part else offset
            cursor += len(part) + 1
            if len(parts) > 1 and (len(part) <= 3 or part.lower() in _PREFIXES):
                continue
            issue = _check_word(part, part_offset, variant, whitelist, speller, at_start and part is parts[0], text, line_start, budget)
            if issue:
                issues.append(issue)
    return issues
def _check_word(word: str, offset: int, variant: str, whitelist: set[str], speller, at_start: bool, text: str, line_start: int, budget: _SuggestBudget) -> SpellIssue | None:  # type: ignore[no-untyped-def]
    word = re.sub(r"['’]s$", "", word)
    if len(word) < 3 or not word.isalpha():
        return None
    lowered = word.lower()
    if lowered in whitelist:
        return None
    classified = classify_variant(lowered)
    if classified is not None:
        kind, counterpart = classified
        wanted = "uk" if variant == "en-GB" else "us"
        if kind == wanted:
            return None
        label_found, label_wanted = ("British", "US") if kind == "uk" else ("US", "British")
        return SpellIssue(
            "variant", offset, len(word), word, [_match_case(word, counterpart)],
            f"'{word}' is the {label_found} spelling; this check uses {label_wanted} English ({variant}).",
        )
    if lowered in speller:
        return None
    if word[0].isupper():
        # Capitalised mid-sentence is a proper noun; at a sentence or line start, skip lines that are mostly names.
        if not at_start:
            return None
        line_end = text.find("\n", line_start)
        if _line_is_title_case(text[line_start : line_end if line_end != -1 else len(text)]):
            return None
    suggestions = _suggest(lowered, speller) if budget.take() else []
    return SpellIssue("spelling", offset, len(word), word, [_match_case(word, s) for s in suggestions], f"'{word}' may be misspelt.")
def _suggest(word: str, speller) -> list[str]:  # type: ignore[no-untyped-def]
    candidates = speller.candidates(word) or set()
    best = speller.correction(word)
    ranked = sorted(candidates - {word}, key=lambda c: (-speller.word_usage_frequency(c), c))
    if best and best != word:
        ranked = [best, *[c for c in ranked if c != best]]
    return ranked[:3]
# ---------------------------------------------------------------- grammar
_VOWEL_SOUND_EXCEPTIONS_A = frozenset({"user", "users", "university", "unique", "unit", "units", "united", "universal", "usage", "use", "used", "useful", "utility", "uniform", "unified", "european", "one", "once", "ubiquitous", "usual", "ui", "url", "uk", "eu", "ukrainian", "euro"})
_SILENT_H = frozenset({"hour", "hours", "honest", "honour", "honor", "heir", "honourable"})
def _grammar_issues(text: str) -> list[SpellIssue]:
    issues: list[SpellIssue] = []
    for m in re.finditer(r"\b([A-Za-z]{2,})\s+\1\b", text, re.IGNORECASE):
        if m.group(1).lower() in {"had", "that"}:
            continue
        issues.append(SpellIssue("grammar", m.start(), m.end() - m.start(), m.group(0), [m.group(1)], f"Repeated word '{m.group(1)}'."))
    for m in re.finditer(r"\b([Aa]n?)\s+([A-Za-z]+)\b", text):
        article, nxt = m.group(1), m.group(2)
        if nxt.isupper() and len(nxt) > 1:
            continue
        low = nxt.lower()
        vowel_sound = (low[0] in "aeiou" and low not in _VOWEL_SOUND_EXCEPTIONS_A and not low.startswith(("eu", "uni", "use", "one"))) or low in _SILENT_H
        if article.lower() == "a" and vowel_sound:
            issues.append(SpellIssue("grammar", m.start(1), len(article), article, [_match_case(article, "an")], f"Use 'an' before '{nxt}'."))
        elif article.lower() == "an" and not vowel_sound:
            issues.append(SpellIssue("grammar", m.start(1), len(article), article, [_match_case(article, "a")], f"Use 'a' before '{nxt}'."))
    for m in re.finditer(r"(?<![\w/])(I|me|my|myself|mine)(?![\w/'’])", text):
        word = m.group(1)
        if word != "I" and word.lower() != word:
            continue
        issues.append(SpellIssue("grammar", m.start(), len(word), word, [], "Avoid first-person pronouns in a CV; start with an action verb."))
    for m in re.finditer(r"(?<=\S)  +(?=\S)", text):
        issues.append(SpellIssue("grammar", m.start(), m.end() - m.start(), m.group(0), [" "], "Use a single space."))
    for m in re.finditer(r"\bresponsible for\b", text, re.IGNORECASE):
        issues.append(SpellIssue("grammar", m.start(), m.end() - m.start(), m.group(0), [], "Passive wording. Start with an action verb, for example 'Managed ...'."))
    issues.extend(_capital_issues(text))
    return issues
def _capital_issues(text: str) -> list[SpellIssue]:
    issues: list[SpellIssue] = []
    whitelist = _static_whitelist()
    offset = 0
    for line in text.split("\n"):
        bullet = _BULLET.match(line)
        body_start = bullet.end() if bullet else 0
        if bullet:
            _flag_lowercase_start(line, offset, body_start, whitelist, issues)
        for m in re.finditer(r"[.!?]\s+(?=[a-z])", line):
            _flag_lowercase_start(line, offset, m.end(), whitelist, issues)
        offset += len(line) + 1
    return issues
def _flag_lowercase_start(line: str, line_offset: int, start: int, whitelist: frozenset[str], issues: list[SpellIssue]) -> None:
    word_match = re.match(r"[A-Za-z][A-Za-z'’]*", line[start:])
    if not word_match or not word_match.group(0)[0].islower():
        return
    word = word_match.group(0)
    token = (re.match(r"\S+", line[start:]) or word_match).group(0).strip(_EDGE)
    if word.lower() in whitelist or _skip_token(token) or len(line[start:].split()) < 3:
        return
    if re.match(r"(?:e\.g|i\.e|etc|vs)\b", line[start:]):
        return
    issues.append(SpellIssue("grammar", line_offset + start, len(word), word, [word[0].upper() + word[1:]], "Start the sentence with a capital letter."))
# ------------------------------------------------------------------ tense
_PRESENT_VERBS = frozenset(
    "manage lead build develop design deliver create implement maintain drive run write work support improve reduce increase analyse analyze coordinate "
    "own architect migrate automate monitor mentor train collaborate optimise optimize deploy test review plan establish launch define "
    "partner organise organize produce provide ensure oversee handle perform resolve configure integrate secure operate administer".split()
)
_IRREGULAR_PAST = {"lead": "led", "build": "built", "drive": "drove", "run": "ran", "write": "wrote", "make": "made", "grow": "grew", "win": "won", "set": "set", "teach": "taught", "spend": "spent", "begin": "began", "choose": "chose", "give": "gave", "take": "took"}
_PAST_IRREGULAR = frozenset(_IRREGULAR_PAST.values())
def _past_form(verb: str) -> str:
    if verb in _IRREGULAR_PAST:
        return _IRREGULAR_PAST[verb]
    if verb.endswith("e"):
        return verb + "d"
    if re.search(r"[^aeiou]y$", verb):
        return verb[:-1] + "ied"
    return verb + "ed"
def _is_past(word: str) -> bool:
    return word in _PAST_IRREGULAR or (word.endswith("ed") and len(word) > 3)
def _tense_issues(text: str, structure: dict[str, Any]) -> list[SpellIssue]:
    issues: list[SpellIssue] = []
    for entry in structure.get("experience", []) or []:
        bullets = [b for b in entry.get("bullets", []) if b]
        firsts = [(b, (re.match(r"[A-Za-z]+", b) or [""])[0].lower()) for b in bullets]
        if not entry.get("current"):
            for bullet, word in firsts:
                if word in _PRESENT_VERBS:
                    issues.append(_tense_issue(text, bullet, word, _past_form(word), "This role has ended, so use past tense."))
        else:
            present = [x for x in firsts if x[1] in _PRESENT_VERBS]
            if len(present) >= 2:
                for bullet, word in firsts:
                    if _is_past(word) and word not in _PRESENT_VERBS:
                        issues.append(_tense_issue(text, bullet, word, "", "Current role: use present tense for ongoing work, or keep past tense only for finished achievements."))
    return [i for i in issues if i is not None]
def _tense_issue(text: str, bullet: str, word: str, suggestion: str, message: str) -> SpellIssue:
    at = text.find(bullet)
    offset = max(at, 0)
    shown = bullet[: len(word)]
    return SpellIssue("grammar", offset, len(word), shown, [_match_case(shown, suggestion)] if suggestion else [], message)
