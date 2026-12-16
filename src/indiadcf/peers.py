"""Relative valuation from a peer table (EV/EBITDA and P/E)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .dcf import forecast_fcff
from .inputs import DCFInputs

REQUIRED_COLUMNS = ("company", "ev_ebitda", "pe")


def load_peers(path: str | Path) -> pd.DataFrame:
    """Read a peer CSV. Lines starting with '#' are comments."""
    df = pd.read_csv(path, comment="#")
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Peer file is missing columns: {missing}")
    return df


def forward_metrics(inputs: DCFInputs) -> dict[str, float]:
    """Year-1 EBITDA and net income for the target.

    Net income = (EBIT - interest) x (1 - t), with interest = pre-tax cost of
    debt x current debt. Interest income on cash and the minority share of
    profit are ignored, which keeps the P/E leg simple.
    """
    y1 = forecast_fcff(inputs).iloc[0]
    interest = inputs.wacc.pre_tax_cost_of_debt * inputs.debt
    net_income = (float(y1["ebit"]) - interest) * (1.0 - inputs.tax_rate)
    return {"ebitda": float(y1["ebitda"]), "net_income": net_income}


def peer_valuation(inputs: DCFInputs, peers: pd.DataFrame, low_q: float = 0.25, high_q: float = 0.75) -> pd.DataFrame:
    """Value per share implied by the peers' median and inter-quartile multiples.

    EV/EBITDA: EV = multiple x EBITDA, then the same bridge as the DCF.
    P/E: equity = multiple x net income.
    """
    m = forward_metrics(inputs)
    bridge = inputs.net_debt + inputs.minority_interest
    shares = inputs.shares_outstanding
    rows = {}
    for label, col in (("EV/EBITDA", "ev_ebitda"), ("P/E", "pe")):
        mult = peers[col].astype(float)
        stats = {"low": mult.quantile(low_q), "median": mult.median(), "high": mult.quantile(high_q)}
        row: dict[str, float] = {}
        for k, x in stats.items():
            if col == "ev_ebitda":
                per_share = (x * m["ebitda"] - bridge) / shares
            else:
                per_share = x * m["net_income"] / shares
            row[f"multiple_{k}"] = float(x)
            row[f"value_{k}"] = float(per_share)
        rows[label] = row
    df = pd.DataFrame.from_dict(rows, orient="index")
    df.index.name = "method"
    df["upside_median"] = df["value_median"] / inputs.share_price - 1.0
    return df
