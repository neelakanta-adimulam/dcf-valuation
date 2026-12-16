"""Building blocks checked against hand calculations and closed forms."""

from __future__ import annotations

import math

import numpy as np
import pytest

from indiadcf import (
    INDIA_CORPORATE_TAX_RATE,
    WACCInputs,
    capm_cost_of_equity,
    cost_of_capital,
    discount_factors,
    exit_multiple_terminal_value,
    gordon_terminal_value,
    present_value,
    weighted_cost,
)
from indiadcf.dcf import discount_periods
from indiadcf.fmt import indian_grouping


def test_gordon_growth_hand_calc():
    # 100 next year, 10% discount, 4% growth: 100 / 0.06 = 1,666.67
    assert gordon_terminal_value(100.0, 0.10, 0.04) == pytest.approx(1666.6666667)


def test_gordon_growth_equals_long_sum():
    # The closed form should match a brute-force sum of a long growing stream.
    cf, r, g = 50.0, 0.12, 0.05
    t = np.arange(1, 5000)
    brute = np.sum(cf * (1 + g) ** (t - 1) / (1 + r) ** t)
    assert gordon_terminal_value(cf, r, g) == pytest.approx(brute, rel=1e-9)


@pytest.mark.parametrize("g", [0.10, 0.12])
def test_growth_at_or_above_wacc_raises(g):
    with pytest.raises(ValueError, match="must be below"):
        gordon_terminal_value(100.0, 0.10, g)


def test_exit_multiple_tv():
    assert exit_multiple_terminal_value(250.0, 9.0) == 2250.0
    with pytest.raises(ValueError):
        exit_multiple_terminal_value(250.0, 0.0)


def test_capm_and_wacc_hand_calc():
    # k_e = 7% + 1.2 x 6% = 14.2%
    assert capm_cost_of_equity(0.07, 1.2, 0.06) == pytest.approx(0.142)
    # k_d after tax = 9% x (1 - 25%) = 6.75%; WACC = 0.7 x 14.2% + 0.3 x 6.75% = 11.965%
    w = WACCInputs(risk_free_rate=0.07, equity_risk_premium=0.06, beta=1.2,
                   pre_tax_cost_of_debt=0.09, target_debt_weight=0.30)
    coc = cost_of_capital(w, tax_rate=0.25)
    assert coc.cost_of_equity == pytest.approx(0.142)
    assert coc.after_tax_cost_of_debt == pytest.approx(0.0675)
    assert coc.wacc == pytest.approx(0.11965)
    assert weighted_cost(0.142, 0.0675, 0.30) == pytest.approx(0.11965)


def test_india_tax_rate_constant():
    assert INDIA_CORPORATE_TAX_RATE == pytest.approx(0.22 * 1.10 * 1.04, abs=1e-4)


def test_flat_cash_flow_pv_equals_annuity_formula():
    c, r, n = 120.0, 0.11, 7
    annuity = c * (1 - (1 + r) ** -n) / r
    assert present_value([c] * n, r) == pytest.approx(annuity, rel=1e-12)


def test_mid_year_factor():
    r, n = 0.12, 5
    end = discount_factors(r, n, mid_year=False)
    mid = discount_factors(r, n, mid_year=True)
    np.testing.assert_allclose(discount_periods(n, True), [0.5, 1.5, 2.5, 3.5, 4.5])
    # Mid-year factors are year-end factors pulled forward by half a year.
    np.testing.assert_allclose(mid / end, np.full(n, math.sqrt(1 + r)))
    assert mid[0] == pytest.approx(1 / 1.12 ** 0.5)


def test_mid_year_annuity():
    c, r, n = 100.0, 0.10, 4
    annuity = c * (1 - (1 + r) ** -n) / r
    assert present_value([c] * n, r, mid_year=True) == pytest.approx(annuity * (1 + r) ** 0.5)


def test_indian_grouping():
    assert indian_grouping(12345678.9, 1) == "1,23,45,678.9"
    assert indian_grouping(999) == "999"
    assert indian_grouping(-1234567) == "-12,34,567"
