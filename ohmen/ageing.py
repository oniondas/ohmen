"""Slow-ageing "service due" line, on top of the fast fault alarm.

The fast alarm (observer.py) compares R0 with a pack's normal over minutes.
Ageing is slower and smaller, so this line works on per-period medians of the
in-stream R0 (for example one value per 50 charge cycles or per week):

    baseline = mean of the first `base_periods` medians (the pack when new)
    SERVICE when a period's median R0 >= baseline * line

`line` = 1.10 was chosen on NASA's random-walk 18650 cells (docs/REAL_DATA.md).
"""
from __future__ import annotations


def service_due(medians_mohm: list[float], line: float = 1.10, base_periods: int = 2) -> int | None:
    """Index of the first period at or above the line, or None."""
    if len(medians_mohm) <= base_periods:
        return None
    base = sum(medians_mohm[:base_periods]) / base_periods
    for k in range(base_periods, len(medians_mohm)):
        if medians_mohm[k] >= base * line:
            return k
    return None
