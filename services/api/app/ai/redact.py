from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com/\S*", re.IGNORECASE)
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")
STREET = re.compile(
    r"^.*\b\d{1,6}\s+[A-Za-z0-9 .]+\s(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|boulevard|blvd|way|court|ct)\b.*$",
    re.IGNORECASE | re.MULTILINE,
)


def redact_text(text: str) -> str:
    """Remove emails, URLs, phone numbers and street-address lines before text leaves the machine."""
    text = STREET.sub("", text)
    text = EMAIL.sub("", text)
    text = URL.sub("", text)
    text = PHONE.sub(lambda m: "" if sum(c.isdigit() for c in m.group(0)) >= 9 else m.group(0), text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
