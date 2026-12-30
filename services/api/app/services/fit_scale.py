"""The one place a 0..1 fit value becomes a displayed percentage: an integer clamped to 0..100."""
from __future__ import annotations
import math
def to_percent(value: float | None) -> int:
    if value is None or not math.isfinite(value):
        return 0
    return max(0, min(100, math.floor(value * 100 + 0.5)))  # halves round up, like fractionToPercent in the web client
