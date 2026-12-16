"""indiadcf: discounted cash flow valuation for Indian listed companies.

Quick use::

    from indiadcf import load_inputs, run_dcf
    inputs = load_inputs("examples/inputs/example_co.yaml")
    result = run_dcf(inputs)
    print(result.value_per_share, result.terminal_value_share)
"""

from .dcf import (
    DCFResult,
    discount_factors,
    exit_multiple_terminal_value,
    forecast_fcff,
    gordon_terminal_value,
    present_value,
    run_dcf,
    value_bridge,
)
from .inputs import INDIA_CORPORATE_TAX_RATE, DCFInputs, WACCInputs, load_inputs
from .peers import load_peers, peer_valuation
from .reverse import implied_revenue_growth, implied_terminal_margin
from .scenarios import apply_overrides, run_scenarios
from .sensitivity import sensitivity_grid
from .wacc import capm_cost_of_equity, cost_of_capital, weighted_cost

__version__ = "0.1.0"

__all__ = [
    "DCFInputs",
    "DCFResult",
    "INDIA_CORPORATE_TAX_RATE",
    "WACCInputs",
    "apply_overrides",
    "capm_cost_of_equity",
    "cost_of_capital",
    "discount_factors",
    "exit_multiple_terminal_value",
    "forecast_fcff",
    "gordon_terminal_value",
    "implied_revenue_growth",
    "implied_terminal_margin",
    "load_inputs",
    "load_peers",
    "peer_valuation",
    "present_value",
    "run_dcf",
    "run_scenarios",
    "sensitivity_grid",
    "value_bridge",
    "weighted_cost",
]
