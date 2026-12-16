"""Cost of capital: CAPM cost of equity and the weighted average cost of capital."""

from __future__ import annotations

from dataclasses import dataclass

from .inputs import WACCInputs


def capm_cost_of_equity(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    """CAPM: k_e = r_f + beta x ERP."""
    return risk_free_rate + beta * equity_risk_premium


def after_tax_cost_of_debt(pre_tax_cost_of_debt: float, tax_rate: float) -> float:
    """k_d x (1 - t): interest is tax deductible."""
    return pre_tax_cost_of_debt * (1.0 - tax_rate)


def weighted_cost(cost_of_equity: float, after_tax_debt_cost: float, debt_weight: float) -> float:
    """WACC = (1 - w_d) k_e + w_d k_d (1 - t)."""
    if not 0.0 <= debt_weight < 1.0:
        raise ValueError("debt_weight must be in [0, 1).")
    return (1.0 - debt_weight) * cost_of_equity + debt_weight * after_tax_debt_cost


@dataclass(frozen=True)
class CostOfCapital:
    """The pieces of the discount rate, kept together for reporting."""

    cost_of_equity: float
    after_tax_cost_of_debt: float
    debt_weight: float
    wacc: float


def cost_of_capital(w: WACCInputs, tax_rate: float) -> CostOfCapital:
    """Compute cost of equity, after-tax cost of debt and WACC from inputs."""
    ke = capm_cost_of_equity(w.risk_free_rate, w.beta, w.equity_risk_premium)
    kd = after_tax_cost_of_debt(w.pre_tax_cost_of_debt, tax_rate)
    return CostOfCapital(
        cost_of_equity=ke,
        after_tax_cost_of_debt=kd,
        debt_weight=w.target_debt_weight,
        wacc=weighted_cost(ke, kd, w.target_debt_weight),
    )
