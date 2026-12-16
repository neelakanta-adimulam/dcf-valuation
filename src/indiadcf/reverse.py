"""Reverse DCF: what does the current share price already assume?

Instead of asking "what is it worth?", fix the value per share at the
market price and solve for one operating assumption.
"""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from .dcf import run_dcf
from .inputs import DCFInputs


def value_at_constant_growth(inputs: DCFInputs, growth: float) -> float:
    """Value per share if revenue grows at one constant rate in every forecast year."""
    flat = inputs.with_overrides(revenue_growth=(growth,) * inputs.forecast_years)
    return run_dcf(flat).value_per_share


def margin_ramp(start: float, end: float, years: int) -> tuple[float, ...]:
    """Straight-line path from the year-1 margin to the terminal margin in year N."""
    if years == 1:
        return (end,)
    return tuple(float(x) for x in np.linspace(start, end, years))


def value_at_terminal_margin(inputs: DCFInputs, margin: float) -> float:
    """Value per share if the EBIT margin ramps linearly from year 1 to `margin` in year N.

    The terminal value then carries `margin` forward forever.
    """
    path = margin_ramp(inputs.ebit_margin[0], margin, inputs.forecast_years)
    return run_dcf(inputs.with_overrides(ebit_margin=path)).value_per_share


def _solve(func, target: float, lo: float, hi: float, what: str) -> float:
    f_lo, f_hi = func(lo) - target, func(hi) - target
    if np.sign(f_lo) == np.sign(f_hi):
        raise ValueError(
            f"No {what} in [{lo:.1%}, {hi:.1%}] reproduces a price of {target:,.2f}. "
            "Widen the bracket or check the inputs."
        )
    return float(brentq(lambda x: func(x) - target, lo, hi, xtol=1e-12, rtol=1e-12, maxiter=200))


def implied_revenue_growth(
    inputs: DCFInputs,
    price: float | None = None,
    bracket: tuple[float, float] = (-0.30, 0.80),
) -> float:
    """Constant annual revenue growth that makes the DCF value equal the price.

    Everything else (margins, reinvestment, WACC, terminal assumptions) stays as input.
    """
    target = inputs.share_price if price is None else float(price)
    return _solve(lambda g: value_at_constant_growth(inputs, g), target, *bracket, what="constant revenue growth")


def implied_terminal_margin(
    inputs: DCFInputs,
    price: float | None = None,
    bracket: tuple[float, float] = (-0.10, 0.70),
) -> float:
    """Terminal EBIT margin (reached by a straight-line ramp) that makes value equal price."""
    target = inputs.share_price if price is None else float(price)
    return _solve(lambda m: value_at_terminal_margin(inputs, m), target, *bracket, what="terminal EBIT margin")


def implied_growth_curve(inputs: DCFInputs, prices: Iterable[float]) -> pd.DataFrame:
    """Implied constant revenue growth for a range of share prices.

    Prices that cannot be reached inside the default bracket come back as NaN.
    """
    rows = []
    for p in prices:
        try:
            g = implied_revenue_growth(inputs, price=p)
        except ValueError:
            g = float("nan")
        rows.append({"price": float(p), "implied_growth": g})
    return pd.DataFrame(rows)
