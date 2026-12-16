"""Whole-model behaviour: bridge arithmetic, reverse DCF, grid, scenarios, peers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from indiadcf import (
    apply_overrides,
    forecast_fcff,
    implied_revenue_growth,
    implied_terminal_margin,
    load_peers,
    peer_valuation,
    run_dcf,
    run_scenarios,
    sensitivity_grid,
    value_bridge,
)
from indiadcf.inputs import inputs_from_dict
from indiadcf.reverse import value_at_constant_growth, value_at_terminal_margin


def test_fcff_identity(example_inputs):
    fc = forecast_fcff(example_inputs)
    t = example_inputs.tax_rate
    recomputed = fc["ebit"] * (1 - t) + fc["da"] - fc["capex"] - fc["delta_nwc"]
    np.testing.assert_allclose(fc["fcff"], recomputed)
    assert fc["revenue"].iloc[0] == pytest.approx(example_inputs.base_revenue * (1 + example_inputs.revenue_growth[0]))
    assert len(fc) == example_inputs.forecast_years


def test_bridge_arithmetic(example_inputs):
    r = run_dcf(example_inputs)
    assert r.enterprise_value == pytest.approx(r.sum_pv_fcff + r.pv_terminal_value)
    assert r.equity_value == pytest.approx(
        r.enterprise_value - example_inputs.debt + example_inputs.cash - example_inputs.minority_interest
    )
    assert r.value_per_share == pytest.approx(r.equity_value / example_inputs.shares_outstanding)
    assert r.upside == pytest.approx(r.value_per_share / example_inputs.share_price - 1)
    assert 0 < r.terminal_value_share < 1

    b = value_bridge(r)
    steps = b[b["kind"] != "total"]
    # Each step starts where the previous one ended.
    np.testing.assert_allclose(steps["start"].to_numpy()[1:], steps["end"].to_numpy()[:-1])
    ev_row = b.loc[b["label"] == "Enterprise value", "value"].item()
    eq_row = b.loc[b["label"] == "Equity value", "value"].item()
    assert ev_row == pytest.approx(r.enterprise_value)
    assert eq_row == pytest.approx(r.equity_value)
    assert steps["value"].sum() == pytest.approx(r.equity_value)


def test_gordon_tv_uses_terminal_year(example_inputs):
    r = run_dcf(example_inputs, mid_year=False)
    assert r.terminal_value == pytest.approx(r.terminal_fcff / (r.wacc - example_inputs.terminal_growth))
    n = example_inputs.forecast_years
    assert r.pv_terminal_value == pytest.approx(r.terminal_value / (1 + r.wacc) ** n)


def test_mid_year_raises_value(example_inputs):
    # Pulling cash forward by half a year can only add value when flows are positive.
    assert run_dcf(example_inputs, mid_year=True).value_per_share > run_dcf(example_inputs, mid_year=False).value_per_share


def test_exit_and_gordon_cross_checks_are_consistent(example_inputs):
    gordon = run_dcf(example_inputs, method="gordon")
    # Valuing with the multiple that Gordon implies gives the same answer, and back again.
    exit_ = run_dcf(example_inputs, method="exit_multiple", exit_multiple=gordon.implied_exit_multiple)
    assert exit_.value_per_share == pytest.approx(gordon.value_per_share, rel=1e-10)
    assert exit_.implied_terminal_growth == pytest.approx(example_inputs.terminal_growth, abs=1e-10)


def test_g_at_or_above_wacc_in_model_raises(example_inputs):
    r = run_dcf(example_inputs)
    with pytest.raises(ValueError, match="must be below"):
        run_dcf(example_inputs, terminal_growth=r.wacc)
    with pytest.raises(ValueError):
        run_dcf(example_inputs, terminal_growth=r.wacc + 0.01)


def test_reverse_dcf_round_trip_growth(example_inputs):
    g = implied_revenue_growth(example_inputs)
    assert value_at_constant_growth(example_inputs, g) == pytest.approx(example_inputs.share_price, abs=1e-6)


def test_reverse_dcf_round_trip_margin(example_inputs):
    m = implied_terminal_margin(example_inputs)
    assert value_at_terminal_margin(example_inputs, m) == pytest.approx(example_inputs.share_price, abs=1e-6)


def test_reverse_dcf_other_price(example_inputs):
    # A higher price needs more growth.
    g_lo = implied_revenue_growth(example_inputs, price=450)
    g_hi = implied_revenue_growth(example_inputs, price=700)
    assert g_hi > g_lo
    assert value_at_constant_growth(example_inputs, g_hi) == pytest.approx(700, abs=1e-6)


def test_reverse_dcf_unreachable_price(example_inputs):
    with pytest.raises(ValueError, match="No constant revenue growth"):
        implied_revenue_growth(example_inputs, price=1e7)


def test_sensitivity_grid_shape_and_monotonic(example_inputs):
    grid = sensitivity_grid(example_inputs)
    assert grid.shape == (11, 9)
    vals = grid.to_numpy()
    # Higher WACC (down the rows) lowers value; higher growth (across) raises it.
    assert np.all(np.diff(vals, axis=0) < 0)
    assert np.all(np.diff(vals, axis=1) > 0)
    # Centre cell is the base case.
    assert vals[5, 4] == pytest.approx(run_dcf(example_inputs, method="gordon").value_per_share)


def test_sensitivity_grid_blanks_invalid_cells(example_inputs):
    grid = sensitivity_grid(example_inputs, wacc_values=[0.05, 0.08, 0.10], growth_values=[0.04, 0.06, 0.09])
    assert np.isnan(grid.loc[0.05, 0.06]) and np.isnan(grid.loc[0.08, 0.09])
    assert np.isfinite(grid.loc[0.10, 0.09])


def test_scenarios_order(example_inputs):
    sc = run_scenarios(example_inputs)
    assert list(sc.index) == ["bear", "base", "bull"]
    assert sc.loc["bear", "value_per_share"] < sc.loc["base", "value_per_share"] < sc.loc["bull", "value_per_share"]
    assert sc.loc["base", "value_per_share"] == pytest.approx(run_dcf(example_inputs).value_per_share)


def test_apply_overrides(example_inputs):
    new = apply_overrides(example_inputs, {"revenue_growth_shift": -0.02, "beta": 1.3, "terminal_growth": 0.04})
    np.testing.assert_allclose(new.revenue_growth, np.array(example_inputs.revenue_growth) - 0.02)
    assert new.wacc.beta == 1.3 and new.terminal_growth == 0.04
    with pytest.raises(ValueError):
        apply_overrides(example_inputs, {"not_a_field": 1})


def test_peer_valuation(example_inputs, peers_path):
    peers = load_peers(peers_path)
    assert len(peers) == 6 and peers["company"].str.startswith("Peer").all()
    table = peer_valuation(example_inputs, peers)
    assert list(table.index) == ["EV/EBITDA", "P/E"]
    assert (table["value_low"] <= table["value_median"]).all()
    assert (table["value_median"] <= table["value_high"]).all()
    # EV/EBITDA leg by hand.
    ebitda1 = forecast_fcff(example_inputs)["ebitda"].iloc[0]
    med = peers["ev_ebitda"].median()
    hand = (med * ebitda1 - example_inputs.net_debt - example_inputs.minority_interest) / example_inputs.shares_outstanding
    assert table.loc["EV/EBITDA", "value_median"] == pytest.approx(hand)


def test_inputs_validation(example_inputs):
    base = {
        "company": "X", "base_revenue": 100, "revenue_growth": 0.1, "ebit_margin": [0.2],
        "da_pct_revenue": 0.03, "capex_pct_revenue": 0.04, "nwc_pct_revenue_change": 0.1,
        "cash": 10, "debt": 20, "minority_interest": 0, "shares_outstanding": 1, "share_price": 50,
        "wacc": {"risk_free_rate": 0.07, "equity_risk_premium": 0.06, "beta": 1.0,
                 "pre_tax_cost_of_debt": 0.09, "target_debt_weight": 0.2},
    }
    inp = inputs_from_dict(base)
    assert inp.revenue_growth == (0.1,) * 5 and inp.ebit_margin == (0.2,) * 5
    with pytest.raises(ValueError, match="forecast_years"):
        inputs_from_dict({**base, "revenue_growth": [0.1, 0.1]})
    with pytest.raises(ValueError, match="Unknown input keys"):
        inputs_from_dict({**base, "typo_field": 1})
    with pytest.raises(ValueError, match="terminal_method"):
        inputs_from_dict({**base, "terminal_method": "magic"})


def test_forecast_is_dataframe(example_inputs):
    assert isinstance(run_dcf(example_inputs).forecast, pd.DataFrame)
