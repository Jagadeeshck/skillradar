from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}")
URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com/\S*", re.IGNORECASE)
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")
_STREET_SUFFIX = r"(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|boulevard|blvd|way|court|ct)"
# Bounded, so matching stays linear-ish on adversarial input (no leading ".*", no open-ended class).
STREET = re.compile(rf"\b\d{{1,6}}\s+(?:[A-Za-z.]{{1,30}}\s+){{0,4}}{_STREET_SUFFIX}\b", re.IGNORECASE)
_STREET_SCAN_CHARS = 500


def _drop_street_lines(text: str) -> str:
    kept = [line for line in text.split("\n") if not STREET.search(line[:_STREET_SCAN_CHARS])]
    return "\n".join(kept)


def redact_text(text: str) -> str:
    """Remove emails, URLs, phone numbers and street-address lines before text leaves the machine."""
    text = _drop_street_lines(text)
    text = EMAIL.sub("", text)
    text = URL.sub("", text)
    text = PHONE.sub(lambda m: "" if sum(c.isdigit() for c in m.group(0)) >= 9 else m.group(0), text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
