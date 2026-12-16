"""Free cash flow to the firm (FCFF) forecast, terminal value and the equity bridge."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd

from .inputs import DCFInputs
from .wacc import cost_of_capital

# --------------------------------------------------------------------------
# Small building blocks (each one is tested against a hand calculation)
# --------------------------------------------------------------------------


def discount_periods(years: int, mid_year: bool = False) -> np.ndarray:
    """Time (in years) at which each forecast cash flow is assumed to arrive.

    Year-end convention: 1, 2, ..., N. Mid-year convention: 0.5, 1.5, ..., N - 0.5,
    which treats cash as arriving evenly through the year.
    """
    t = np.arange(1, years + 1, dtype=float)
    return t - 0.5 if mid_year else t


def discount_factors(rate: float, years: int, mid_year: bool = False) -> np.ndarray:
    """1 / (1 + r)^t for each forecast year."""
    if rate <= -1.0:
        raise ValueError("Discount rate must be greater than -100%.")
    return (1.0 + rate) ** -discount_periods(years, mid_year)


def present_value(cash_flows: Sequence[float], rate: float, mid_year: bool = False) -> float:
    """Present value of a stream of annual cash flows starting next year."""
    cf = np.asarray(cash_flows, dtype=float)
    return float(np.sum(cf * discount_factors(rate, len(cf), mid_year)))


def gordon_terminal_value(next_cash_flow: float, rate: float, growth: float) -> float:
    """Gordon growth perpetuity: CF_{N+1} / (r - g), valued at time N.

    Raises:
        ValueError: if growth >= rate, because the perpetuity then has no finite value.
    """
    if growth >= rate:
        raise ValueError(
            f"Terminal growth ({growth:.2%}) must be below the discount rate ({rate:.2%}). "
            "A cash flow growing forever at or above the discount rate has no finite value."
        )
    return next_cash_flow / (rate - growth)


def exit_multiple_terminal_value(ebitda: float, multiple: float) -> float:
    """Terminal value as EV/EBITDA multiple x final-year EBITDA, valued at time N."""
    if multiple <= 0:
        raise ValueError("Exit multiple must be positive.")
    return ebitda * multiple


# --------------------------------------------------------------------------
# Forecast
# --------------------------------------------------------------------------

FORECAST_COLUMNS = [
    "revenue", "growth", "ebit_margin", "ebit", "tax", "nopat",
    "da", "ebitda", "capex", "delta_nwc", "fcff",
]


def _fcff_row(inputs: DCFInputs, prev_revenue: float, growth: float, margin: float) -> dict[str, float]:
    revenue = prev_revenue * (1.0 + growth)
    ebit = revenue * margin
    tax = ebit * inputs.tax_rate
    nopat = ebit - tax
    da = revenue * inputs.da_pct_revenue
    capex = revenue * inputs.capex_pct_revenue
    delta_nwc = (revenue - prev_revenue) * inputs.nwc_pct_revenue_change
    return {
        "revenue": revenue,
        "growth": growth,
        "ebit_margin": margin,
        "ebit": ebit,
        "tax": tax,
        "nopat": nopat,
        "da": da,
        "ebitda": ebit + da,
        "capex": capex,
        "delta_nwc": delta_nwc,
        "fcff": nopat + da - capex - delta_nwc,
    }


def forecast_fcff(inputs: DCFInputs) -> pd.DataFrame:
    """Year-by-year FCFF forecast.

    FCFF = EBIT x (1 - t) + D&A - capex - change in net working capital.
    Tax is charged on EBIT even when EBIT is negative (no loss carry-forward),
    which is a deliberate simplification.
    """
    rows = []
    prev = inputs.base_revenue
    for g, m in zip(inputs.revenue_growth, inputs.ebit_margin):
        row = _fcff_row(inputs, prev, g, m)
        rows.append(row)
        prev = row["revenue"]
    df = pd.DataFrame(rows, columns=FORECAST_COLUMNS)
    df.index = pd.RangeIndex(1, len(rows) + 1, name="year")
    return df


def terminal_year(inputs: DCFInputs, forecast: pd.DataFrame, growth: float) -> pd.Series:
    """A normalised year N+1: revenue grows at the terminal rate, margin stays at year N.

    Reinvestment (capex, D&A, working capital) is recomputed at the terminal
    growth rate instead of carrying over year N's faster-growth reinvestment.
    """
    last = forecast.iloc[-1]
    row = _fcff_row(inputs, float(last["revenue"]), growth, float(last["ebit_margin"]))
    return pd.Series(row, name="terminal")


# --------------------------------------------------------------------------
# Full valuation
# --------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class DCFResult:
    """Output of :func:`run_dcf`. Money in the input currency unit, per-share in rupees."""

    inputs: DCFInputs
    method: str
    mid_year: bool
    cost_of_equity: float
    wacc: float
    terminal_growth: float
    exit_multiple: float
    forecast: pd.DataFrame
    terminal_fcff: float
    terminal_value: float
    terminal_discount_factor: float
    pv_terminal_value: float
    sum_pv_fcff: float
    enterprise_value: float
    net_debt: float
    minority_interest: float
    equity_value: float
    value_per_share: float
    share_price: float
    implied_exit_multiple: float
    implied_terminal_growth: float

    @property
    def upside(self) -> float:
        """Value per share / current price - 1."""
        return self.value_per_share / self.share_price - 1.0

    @property
    def terminal_value_share(self) -> float:
        """Share of enterprise value that comes from the terminal value."""
        return self.pv_terminal_value / self.enterprise_value

    def summary(self) -> pd.Series:
        """Headline numbers as a labelled Series."""
        return pd.Series(
            {
                "cost_of_equity": self.cost_of_equity,
                "wacc": self.wacc,
                "terminal_growth": self.terminal_growth,
                "sum_pv_fcff": self.sum_pv_fcff,
                "pv_terminal_value": self.pv_terminal_value,
                "enterprise_value": self.enterprise_value,
                "net_debt": self.net_debt,
                "minority_interest": self.minority_interest,
                "equity_value": self.equity_value,
                "value_per_share": self.value_per_share,
                "share_price": self.share_price,
                "upside": self.upside,
                "terminal_value_share": self.terminal_value_share,
            },
            name=self.inputs.company,
        )


def run_dcf(
    inputs: DCFInputs,
    *,
    wacc: float | None = None,
    terminal_growth: float | None = None,
    method: str | None = None,
    mid_year: bool | None = None,
    exit_multiple: float | None = None,
) -> DCFResult:
    """Value the company. Keyword arguments override the matching input for this run only.

    Args:
        inputs: Model inputs.
        wacc: Use this discount rate instead of the CAPM/WACC built from inputs.
        terminal_growth: Override the perpetual growth rate.
        method: "gordon" or "exit_multiple".
        mid_year: Override the mid-year convention flag.
        exit_multiple: Override the exit EV/EBITDA multiple.
    """
    coc = cost_of_capital(inputs.wacc, inputs.tax_rate)
    r = coc.wacc if wacc is None else float(wacc)
    g = inputs.terminal_growth if terminal_growth is None else float(terminal_growth)
    how = inputs.terminal_method if method is None else method
    mid = inputs.mid_year if mid_year is None else bool(mid_year)
    multiple = inputs.exit_ev_ebitda if exit_multiple is None else float(exit_multiple)
    if how not in ("gordon", "exit_multiple"):
        raise ValueError(f"Unknown terminal method {how!r}.")

    fc = forecast_fcff(inputs)
    n = len(fc)
    fc["discount_period"] = discount_periods(n, mid)
    fc["discount_factor"] = discount_factors(r, n, mid)
    fc["pv_fcff"] = fc["fcff"] * fc["discount_factor"]
    sum_pv = float(fc["pv_fcff"].sum())

    ebitda_n = float(fc["ebitda"].iloc[-1])
    # Half a year of extra discounting separates a mid-year Gordon TV from a year-end one.
    half_step = (1.0 + r) ** 0.5 if mid else 1.0

    # Steady-state reinvestment pieces for the implied-growth cross check.
    term_g = terminal_year(inputs, fc, g)
    rev_n = float(fc["revenue"].iloc[-1])
    margin_n = float(fc["ebit_margin"].iloc[-1])
    a = rev_n * (margin_n * (1 - inputs.tax_rate) + inputs.da_pct_revenue - inputs.capex_pct_revenue)
    b = rev_n * inputs.nwc_pct_revenue_change

    if how == "gordon":
        tv = gordon_terminal_value(float(term_g["fcff"]), r, g)
        # The perpetuity's first cash flow lands mid-way through year N+1, so the
        # value sits at N - 0.5 on the same timeline as the forecast flows.
        tv_period = n - 0.5 if mid else float(n)
        implied_multiple = tv * half_step / ebitda_n
        implied_growth = g
    else:
        tv = exit_multiple_terminal_value(ebitda_n, multiple)
        tv_period = float(n)  # a multiple is a price paid at the end of year N
        implied_multiple = multiple
        tv_g_equiv = tv / half_step
        implied_growth = (tv_g_equiv * r - a) / (tv_g_equiv + a - b)

    tv_df = float((1.0 + r) ** -tv_period)
    pv_tv = tv * tv_df
    ev = sum_pv + pv_tv
    equity = ev - inputs.net_debt - inputs.minority_interest
    per_share = equity / inputs.shares_outstanding

    return DCFResult(
        inputs=inputs,
        method=how,
        mid_year=mid,
        cost_of_equity=coc.cost_of_equity,
        wacc=r,
        terminal_growth=g,
        exit_multiple=multiple,
        forecast=fc,
        terminal_fcff=float(term_g["fcff"]),
        terminal_value=tv,
        terminal_discount_factor=tv_df,
        pv_terminal_value=pv_tv,
        sum_pv_fcff=sum_pv,
        enterprise_value=ev,
        net_debt=inputs.net_debt,
        minority_interest=inputs.minority_interest,
        equity_value=equity,
        value_per_share=per_share,
        share_price=inputs.share_price,
        implied_exit_multiple=implied_multiple,
        implied_terminal_growth=implied_growth,
    )


def value_bridge(result: DCFResult) -> pd.DataFrame:
    """Steps from PV of each year's FCFF to equity value, ready for a waterfall chart.

    Columns: label, kind ("add" | "sub" | "total"), value (signed change or total),
    start and end (running level before and after the step).
    """
    rows: list[dict[str, object]] = []
    level = 0.0
    for year, pv in result.forecast["pv_fcff"].items():
        rows.append({"label": f"PV FCFF Y{year}", "kind": "add", "value": float(pv), "start": level, "end": level + pv})
        level += pv
    rows.append({"label": "PV terminal", "kind": "add", "value": result.pv_terminal_value,
                 "start": level, "end": level + result.pv_terminal_value})
    level += result.pv_terminal_value
    rows.append({"label": "Enterprise value", "kind": "total", "value": level, "start": 0.0, "end": level})
    nd = -result.net_debt
    rows.append({"label": "Net debt" if nd <= 0 else "Net cash", "kind": "sub" if nd <= 0 else "add",
                 "value": nd, "start": level, "end": level + nd})
    level += nd
    mi = -result.minority_interest
    rows.append({"label": "Minority int.", "kind": "sub", "value": mi, "start": level, "end": level + mi})
    level += mi
    rows.append({"label": "Equity value", "kind": "total", "value": level, "start": 0.0, "end": level})
    return pd.DataFrame(rows)
