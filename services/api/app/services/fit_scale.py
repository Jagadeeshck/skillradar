"""The one place a 0..1 fit value becomes a displayed percentage: an integer clamped to 0..100."""
from __future__ import annotations
def to_percent(value: float | None) -> int:
    if value is None or value != value:
        return 0
    return max(0, min(100, int(round(value * 100))))
