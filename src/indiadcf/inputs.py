"""Model inputs: two small dataclasses and a YAML loader.

All money amounts are in one unit (INR crore by default) and per-share
amounts come out in rupees because shares are also counted in crore.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

# India's corporate tax rate under the new regime (section 115BAA):
# 22% base rate + 10% surcharge + 4% health & education cess
# = 22% x 1.10 x 1.04 = 25.168%, usually quoted as 25.17%.
INDIA_CORPORATE_TAX_RATE: float = 0.2517

TERMINAL_METHODS = ("gordon", "exit_multiple")


@dataclass(frozen=True)
class WACCInputs:
    """Inputs for the cost of capital.

    Attributes:
        risk_free_rate: Long government bond yield (e.g. 10y G-Sec), decimal.
        equity_risk_premium: Expected market return over the risk-free rate.
        beta: Levered equity beta of the company.
        pre_tax_cost_of_debt: Marginal borrowing rate before tax.
        target_debt_weight: D / (D + E) at the target capital structure.
    """

    risk_free_rate: float
    equity_risk_premium: float
    beta: float
    pre_tax_cost_of_debt: float
    target_debt_weight: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.target_debt_weight < 1.0:
            raise ValueError("target_debt_weight must be in [0, 1).")
        if self.equity_risk_premium < 0:
            raise ValueError("equity_risk_premium cannot be negative.")


@dataclass(frozen=True)
class DCFInputs:
    """Everything the DCF needs for one company.

    Growth and margin paths can be given as one number (used for every
    forecast year) or as a list with one value per forecast year.
    """

    company: str
    base_revenue: float
    revenue_growth: tuple[float, ...]
    ebit_margin: tuple[float, ...]
    da_pct_revenue: float
    capex_pct_revenue: float
    nwc_pct_revenue_change: float
    cash: float
    debt: float
    minority_interest: float
    shares_outstanding: float
    share_price: float
    wacc: WACCInputs
    forecast_years: int = 5
    tax_rate: float = INDIA_CORPORATE_TAX_RATE
    terminal_growth: float = 0.05
    exit_ev_ebitda: float = 14.0
    terminal_method: str = "gordon"
    mid_year: bool = True
    currency: str = "INR crore"
    scenarios: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        n = int(self.forecast_years)
        if n < 1:
            raise ValueError("forecast_years must be at least 1.")
        object.__setattr__(self, "forecast_years", n)
        object.__setattr__(self, "revenue_growth", _expand_path(self.revenue_growth, n, "revenue_growth"))
        object.__setattr__(self, "ebit_margin", _expand_path(self.ebit_margin, n, "ebit_margin"))
        if self.terminal_method not in TERMINAL_METHODS:
            raise ValueError(f"terminal_method must be one of {TERMINAL_METHODS}, got {self.terminal_method!r}.")
        if self.base_revenue <= 0:
            raise ValueError("base_revenue must be positive.")
        if self.shares_outstanding <= 0:
            raise ValueError("shares_outstanding must be positive.")
        if not 0.0 <= self.tax_rate < 1.0:
            raise ValueError("tax_rate must be in [0, 1).")

    @property
    def net_debt(self) -> float:
        """Debt minus cash (negative means net cash)."""
        return self.debt - self.cash

    def with_overrides(self, **changes: Any) -> "DCFInputs":
        """Return a copy with some fields replaced (paths are re-validated)."""
        return replace(self, **changes)


def _expand_path(values: float | Sequence[float], n: int, name: str) -> tuple[float, ...]:
    if isinstance(values, (int, float)):
        return tuple(float(values) for _ in range(n))
    vals = tuple(float(v) for v in values)
    if len(vals) == 1:
        return vals * n
    if len(vals) != n:
        raise ValueError(f"{name} has {len(vals)} values but forecast_years is {n}.")
    return vals


_DCF_FIELDS = {f.name for f in fields(DCFInputs)}
_WACC_FIELDS = {f.name for f in fields(WACCInputs)}


def inputs_from_dict(data: Mapping[str, Any]) -> DCFInputs:
    """Build :class:`DCFInputs` from a plain mapping (e.g. parsed YAML)."""
    data = dict(data)
    wacc_block = data.pop("wacc", None)
    if wacc_block is None:
        raise ValueError("Inputs need a 'wacc' block.")
    unknown_wacc = set(wacc_block) - _WACC_FIELDS
    if unknown_wacc:
        raise ValueError(f"Unknown keys in wacc block: {sorted(unknown_wacc)}")
    unknown = set(data) - _DCF_FIELDS
    if unknown:
        raise ValueError(f"Unknown input keys: {sorted(unknown)}")
    return DCFInputs(wacc=WACCInputs(**wacc_block), **data)


def load_inputs(path: str | Path) -> DCFInputs:
    """Load inputs from a YAML file."""
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, Mapping):
        raise ValueError(f"{path} does not contain a YAML mapping.")
    return inputs_from_dict(data)
