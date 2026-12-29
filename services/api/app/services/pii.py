"""Detect and redact contact details in free text. Used for review text and benefit evidence snippets."""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b[a-z0-9-]+\.(?:com|net|org|io|co|uk|de|eu|ai|dev|app|nl|fr|es)\b(?:/\S*)?", re.IGNORECASE)
_HANDLE = re.compile(r"(?<![\w.])@[A-Za-z0-9_]{2,}")
_PHONE = re.compile(r"(?<![\w])\+?\d[\d\s().-]{5,}\d")


def _phones(text: str) -> list[re.Match[str]]:
    return [match for match in _PHONE.finditer(text) if sum(char.isdigit() for char in match.group()) >= 7]


def contains_pii(text: str | None) -> bool:
    if not text:
        return False
    return bool(_EMAIL.search(text) or _URL.search(text) or _HANDLE.search(text) or _phones(text))


def redact(text: str) -> str:
    text = _EMAIL.sub("[removed]", text)
    text = _URL.sub("[removed]", text)
    text = _HANDLE.sub("[removed]", text)
    for match in reversed(_phones(text)):
        text = text[: match.start()] + "[removed]" + text[match.end():]
    return text
