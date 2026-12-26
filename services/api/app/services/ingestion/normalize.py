from __future__ import annotations
import hashlib
import re
from dataclasses import dataclass
from app.services.ingestion.utils import detect_remote_policy
PERIOD_FACTORS: dict[str, int] = {"year": 1, "month": 12, "week": 52, "day": 220, "hour": 1820}
MIN_ANNUAL_SALARY = 10_000.0
MAX_ANNUAL_SALARY = 1_000_000.0
_PERIOD_ALIASES: dict[str, str] = {
    "year": "year", "yearly": "year", "annual": "year", "annually": "year", "annum": "year", "yr": "year", "pa": "year", "p.a.": "year",
    "month": "month", "monthly": "month", "mo": "month", "pcm": "month",
    "week": "week", "weekly": "week", "wk": "week",
    "day": "day", "daily": "day", "pd": "day",
    "hour": "hour", "hourly": "hour", "hr": "hour", "ph": "hour",
}
_CURRENCY_SYMBOLS: dict[str, str] = {"£": "GBP", "€": "EUR", "$": "USD", "zł": "PLN", "zl": "PLN", "chf": "CHF"}
_CURRENCY_CODES = {"GBP", "EUR", "USD", "CHF", "PLN", "SEK", "DKK", "NOK", "CZK", "CAD", "AUD"}
EMPLOYMENT_TYPES = ("permanent", "contract", "freelance", "part_time", "internship", "unknown")
WORK_MODES = ("remote", "hybrid", "onsite", "unknown")
@dataclass(frozen=True, slots=True)
class AnnualSalary:
    minimum: float | None
    maximum: float | None
    currency: str | None
    period: str
    stated_min: float | None = None
    stated_max: float | None = None
def normalize_currency(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip()
    lowered = text.lower()
    if lowered in _CURRENCY_SYMBOLS:
        return _CURRENCY_SYMBOLS[lowered]
    upper = text.upper()
    return upper if upper in _CURRENCY_CODES else None
def normalize_period(value: str | None) -> str | None:
    if not value:
        return None
    key = re.sub(r"^(?:per|a|an)\s+|^/", "", value.strip().lower()).strip()
    return _PERIOD_ALIASES.get(key)
def normalize_salary(
    salary_min: float | None,
    salary_max: float | None,
    currency: str | None = None,
    period: str | None = None,
) -> AnnualSalary | None:
    """Convert a stated salary to annual terms.

    Returns None when nothing usable remains. Annual values outside 10k..1M are treated as parse errors.
    """
    values = [float(value) for value in (salary_min, salary_max) if value is not None and float(value) > 0]
    if not values:
        return None
    normalized_period = normalize_period(period) or "year"
    factor = PERIOD_FACTORS[normalized_period]
    annual = [value * factor for value in values]
    if any(value < MIN_ANNUAL_SALARY or value > MAX_ANNUAL_SALARY for value in annual):
        return None
    low = annual[0]
    high = annual[-1]
    if low > high:
        low, high = high, low
    stated = sorted(values)
    return AnnualSalary(round(low, 2), round(high, 2), normalize_currency(currency), normalized_period, stated[0], stated[-1])
_CUR = r"(?:£|€|\$|zł|CHF|GBP|EUR|USD|PLN)"
_NUM = r"\d{1,3}(?:[,.]\d{3})+|\d+(?:\.\d+)?"
_RANGE_RE = re.compile(
    rf"(?P<cur1>{_CUR})\s?(?P<min>{_NUM})\s?(?P<k1>[kK])?\s*(?:-|–|—|to)\s*(?P<cur2>{_CUR})?\s?(?P<max>{_NUM})\s?(?P<k2>[kK])?(?P<tail>[^\n]{{0,30}})",
    re.IGNORECASE,
)
_TRAILING_CUR_RE = re.compile(
    rf"(?P<min>{_NUM})\s?(?P<k1>[kK])?\s*(?:-|–|—|to)\s*(?P<max>{_NUM})\s?(?P<k2>[kK])?\s?(?P<cur1>GBP|EUR|USD|CHF|PLN)\b(?P<tail>[^\n]{{0,30}})",
    re.IGNORECASE,
)
_TAIL_PERIODS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bday rate\b|(?:per|a|/)\s?day\b|\bpd\b", re.I), "day"),
    (re.compile(r"(?:per|a|/)\s?(?:hour|hr)\b|\bph\b|\bhourly\b", re.I), "hour"),
    (re.compile(r"(?:per|a|/)\s?month\b|\bpcm\b|\bmonthly\b", re.I), "month"),
    (re.compile(r"(?:per|a|/)\s?week\b|\bweekly\b", re.I), "week"),
    (re.compile(r"(?:per|a|/)\s?(?:year|annum|yr)\b|\bp\.?a\.?(?!\w)|\bannual(?:ly)?\b|\byearly\b", re.I), "year"),
)
def _to_number(raw: str, thousands: str | None) -> float:
    text = raw
    if re.fullmatch(r"\d{1,3}(?:[,.]\d{3})+", text):
        text = re.sub(r"[,.]", "", text)
    value = float(text)
    return value * 1000 if thousands else value
def _period_from_tail(tail: str) -> str | None:
    for pattern, period in _TAIL_PERIODS:
        if pattern.search(tail):
            return period
    return None
def extract_salary_from_text(text: str | None) -> AnnualSalary | None:
    """Find a currency-marked salary range such as "£60,000 - £80,000". Bare numbers never match."""
    if not text:
        return None
    match = _RANGE_RE.search(text) or _TRAILING_CUR_RE.search(text)
    if not match:
        return None
    currency = normalize_currency(match.group("cur1"))
    low = _to_number(match.group("min"), match.group("k1"))
    high = _to_number(match.group("max"), match.group("k2"))
    # "£60-80k": a k suffix on the upper bound applies to a small lower bound as well.
    if match.group("k2") and not match.group("k1") and low < 1000:
        low *= 1000
    period = _period_from_tail(match.group("tail") or "")
    if period is None and high < 2000:
        period = "day" if high >= 100 else "hour"
    return normalize_salary(low, high, currency, period)
_INTERNSHIP = re.compile(r"\b(intern|internship|working student|werkstudent|graduate scheme|apprentice(?:ship)?)\b", re.I)
_FREELANCE = re.compile(r"\b(freelance|freelancer|self[- ]employed)\b", re.I)
_PART_TIME = re.compile(r"\bpart[- ]time\b", re.I)
_CONTRACT = re.compile(r"\b(contract|contractor|fixed[- ]term|temporary|temp|interim|c2c|corp[- ]to[- ]corp)\b", re.I)
_PERMANENT = re.compile(r"\b(permanent|full[- ]time)\b", re.I)
_STRICT_CONTRACT = re.compile(
    r"fixed[- ]term (?:contract|position|role)|\bday rate\b|outside ir35|inside ir35|\b\d{1,2}[- ]months? (?:fixed[- ]term )?contract\b|"
    r"\b(?:contract|temporary|interim) (?:position|role|opportunity|basis)\b|\bthis is a (?:contract|temporary|fixed[- ]term)\b|\bcontract to hire\b",
    re.I,
)
_STRICT_FREELANCE = re.compile(r"freelance (?:position|role|basis|contract|project)|\bfreelancers? (?:needed|wanted)\b", re.I)
_STRICT_PART_TIME = re.compile(r"part[- ]time (?:position|role|basis|contract)|\bthis is a part[- ]time\b", re.I)
_STRICT_INTERNSHIP = re.compile(r"\bthis is an? (?:internship|intern)\b|internship (?:position|role|programme|program)\b", re.I)
_STRICT_PERMANENT = re.compile(r"permanent (?:position|role|contract|employment|basis)|\bthis is a permanent\b", re.I)
def _classify_short_text(text: str) -> str | None:
    """Classify a short structured field or a title."""
    if _INTERNSHIP.search(text):
        return "internship"
    if _FREELANCE.search(text):
        return "freelance"
    if _PART_TIME.search(text):
        return "part_time"
    if _CONTRACT.search(text):
        return "contract"
    if _PERMANENT.search(text):
        return "permanent"
    return None
def normalize_employment_type(title: str | None, commitment: str | None = None, description: str | None = None) -> str:
    """Return one of EMPLOYMENT_TYPES. Structured field and title first, strict description phrases last."""
    for text in (commitment, title):
        if text:
            result = _classify_short_text(text)
            if result:
                return result
    if description:
        for pattern, label in (
            (_STRICT_INTERNSHIP, "internship"),
            (_STRICT_FREELANCE, "freelance"),
            (_STRICT_PART_TIME, "part_time"),
            (_STRICT_CONTRACT, "contract"),
            (_STRICT_PERMANENT, "permanent"),
        ):
            if pattern.search(description):
                return label
    return "unknown"
def normalize_work_mode(
    remote_policy: str | None = None,
    is_remote: bool | None = None,
    title: str = "",
    location: str | None = None,
    description: str = "",
) -> str:
    detected = detect_remote_policy(title, location, description)
    if detected == "hybrid":
        return "hybrid"
    if is_remote:
        return "remote"
    if detected == "onsite":
        return "onsite"
    if detected.startswith("remote"):
        return "remote"
    policy = (remote_policy or "").lower()
    if policy == "hybrid":
        return "hybrid"
    if policy == "onsite":
        return "onsite"
    if policy.startswith("remote"):
        return "remote"
    return "unknown"
_COMPANY_SUFFIXES = {"ltd", "limited", "plc", "gmbh", "bv", "ag", "sa", "sas", "inc", "llc"}
_PAREN_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_GENDER_RE = re.compile(r"\b[mwfdx](?:\s*/\s*[mwfdx]){1,3}\b", re.I)
def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
def company_slug(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", "", name.lower().replace(".", "")).split()
    while len(words) > 1 and words[-1] in _COMPANY_SUFFIXES:
        words.pop()
    return "-".join(words)
def title_slug(title: str) -> str:
    return _slug(_GENDER_RE.sub(" ", _PAREN_RE.sub(" ", title)))
def location_slug(city: str | None, country_code: str | None) -> str:
    city_slug = _slug(city) if city else ""
    if city_slug and city_slug != "remote":
        return city_slug
    return country_code.lower() if country_code else "remote"
def dedup_key(company_name: str, title: str, city: str | None, country_code: str | None) -> str:
    payload = "|".join([company_slug(company_name), title_slug(title), location_slug(city, country_code)])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
