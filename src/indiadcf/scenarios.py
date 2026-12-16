"""Bear / base / bull scenarios as small sets of overrides on the base inputs."""

from __future__ import annotations

from dataclasses import fields, replace
from typing import Any, Mapping

import pandas as pd

from .dcf import DCFResult, run_dcf
from .inputs import DCFInputs, WACCInputs

# Used when the YAML file has no `scenarios:` block.
DEFAULT_SCENARIOS: dict[str, dict[str, Any]] = {
    "bear": {"revenue_growth_shift": -0.03, "ebit_margin_shift": -0.02, "terminal_growth": 0.045, "beta": 1.10},
    "base": {},
    "bull": {"revenue_growth_shift": 0.02, "ebit_margin_shift": 0.015, "terminal_growth": 0.055, "beta": 0.95},
}

_SHIFT_KEYS = {"revenue_growth_shift": "revenue_growth", "ebit_margin_shift": "ebit_margin"}
_WACC_KEYS = {f.name for f in fields(WACCInputs)}
_INPUT_KEYS = {f.name for f in fields(DCFInputs)} - {"wacc", "scenarios", "company"}


def apply_overrides(inputs: DCFInputs, overrides: Mapping[str, Any]) -> DCFInputs:
    """Return new inputs with a scenario's overrides applied.

    Supported keys:
      * `revenue_growth_shift`, `ebit_margin_shift`: added to every year of the path.
      * any WACC field (`beta`, `risk_free_rate`, ...): replaces that WACC input.
      * any other input field (`terminal_growth`, `exit_ev_ebitda`, ...): replaces it.
    """
    changes: dict[str, Any] = {}
    wacc_changes: dict[str, Any] = {}
    for key, val in overrides.items():
        if key in _SHIFT_KEYS:
            path = _SHIFT_KEYS[key]
            base_path = changes.get(path, getattr(inputs, path))
            changes[path] = tuple(x + float(val) for x in base_path)
        elif key in _WACC_KEYS:
            wacc_changes[key] = val
        elif key in _INPUT_KEYS:
            changes[key] = val
        else:
            raise ValueError(f"Unknown scenario override {key!r}.")
    if wacc_changes:
        changes["wacc"] = replace(inputs.wacc, **wacc_changes)
    return replace(inputs, **changes) if changes else inputs


def scenario_results(
    inputs: DCFInputs, scenarios: Mapping[str, Mapping[str, Any]] | None = None
) -> dict[str, DCFResult]:
    """Run the DCF once per scenario. Falls back to the inputs' own scenarios, then the defaults."""
    specs = scenarios or inputs.scenarios or DEFAULT_SCENARIOS
    return {name: run_dcf(apply_overrides(inputs, spec or {})) for name, spec in specs.items()}


def run_scenarios(
    inputs: DCFInputs, scenarios: Mapping[str, Mapping[str, Any]] | None = None
) -> pd.DataFrame:
    """One row per scenario with the headline outputs."""
    res = scenario_results(inputs, scenarios)
    rows = {
        name: {
            "value_per_share": r.value_per_share,
            "upside": r.upside,
            "enterprise_value": r.enterprise_value,
            "wacc": r.wacc,
            "terminal_growth": r.terminal_growth,
            "terminal_value_share": r.terminal_value_share,
        }
        for name, r in res.items()
    }
    df = pd.DataFrame.from_dict(rows, orient="index")
    df.index.name = "scenario"
    return df
