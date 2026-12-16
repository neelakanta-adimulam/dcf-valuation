"""Number formatting with Indian digit grouping (12,34,567)."""

from __future__ import annotations

import math


def indian_grouping(x: float, decimals: int = 0) -> str:
    """Format a number with Indian grouping: last three digits, then pairs.

    >>> indian_grouping(12345678.9, 1)
    '1,23,45,678.9'
    """
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    sign = "-" if x < 0 else ""
    s = f"{abs(x):.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        whole = ",".join(pairs + [tail])
    return f"{sign}{whole}" + (f".{frac}" if frac else "")


def rupees(x: float, decimals: int = 0) -> str:
    """'₹1,234' style string."""
    return f"₹{indian_grouping(x, decimals)}" if x >= 0 else f"-₹{indian_grouping(-x, decimals)}"


def pct(x: float, decimals: int = 1, signed: bool = False) -> str:
    """Percent string; `signed=True` adds a leading + for positive numbers."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    return f"{x:+.{decimals}%}" if signed else f"{x:.{decimals}%}"
