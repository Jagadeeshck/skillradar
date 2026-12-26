from __future__ import annotations

import time

from app.ai.redact import redact_text


def test_redacts_contact_strings() -> None:
    text = "Jane Doe\njane@example.test\n12 Main Street\nPython developer\nhttps://example.test/x"
    out = redact_text(text)
    assert "@" not in out and "Main Street" not in out and "http" not in out and "Python developer" in out


def test_redaction_is_fast_on_long_single_line_input() -> None:
    for text in ("1 " * 25000, "1 a " * 12500, "a" * 50000, ("12 " + "word " * 4) * 3000):
        start = time.perf_counter()
        redact_text(text)
        assert time.perf_counter() - start < 2.0
