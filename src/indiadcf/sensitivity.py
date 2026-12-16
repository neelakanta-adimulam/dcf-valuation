"""Sensitivity grid: value per share across WACC and terminal growth."""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from .dcf import run_dcf
from .fmt import indian_grouping
from .inputs import DCFInputs
from .wacc import cost_of_capital


def centred_range(centre: float, n: int, step: float) -> np.ndarray:
    """`n` evenly spaced values with `centre` in the middle (n should be odd)."""
    half = (n - 1) / 2.0
    return centre + step * (np.arange(n) - half)


def sensitivity_grid(
    inputs: DCFInputs,
    wacc_values: Sequence[float] | None = None,
    growth_values: Sequence[float] | None = None,
    n_wacc: int = 11,
    n_growth: int = 9,
    wacc_step: float = 0.005,
    growth_step: float = 0.005,
) -> pd.DataFrame:
    """Value per share for every (WACC, terminal growth) pair.

    The default is an 11 x 9 grid in 50 bp steps centred on the base case,
    rows = WACC, columns = terminal growth. The Gordon growth terminal value
    is used for every cell (growth is the thing being flexed). Cells where
    growth >= WACC have no finite value and are left as NaN.
    """
    base_wacc = cost_of_capital(inputs.wacc, inputs.tax_rate).wacc
    waccs = np.asarray(wacc_values if wacc_values is not None else centred_range(base_wacc, n_wacc, wacc_step), dtype=float)
    growths = np.asarray(
        growth_values if growth_values is not None else centred_range(inputs.terminal_growth, n_growth, growth_step),
        dtype=float,
    )
    out = np.full((len(waccs), len(growths)), np.nan)
    for i, w in enumerate(waccs):
        for j, g in enumerate(growths):
            if g < w:
                out[i, j] = run_dcf(inputs, wacc=w, terminal_growth=g, method="gordon").value_per_share
    return pd.DataFrame(
        out,
        index=pd.Index(np.round(waccs, 6), name="wacc"),
        columns=pd.Index(np.round(growths, 6), name="terminal_growth"),
    )


def format_grid(grid: pd.DataFrame, decimals: int = 0) -> pd.DataFrame:
    """Percent labels on the axes and Indian-grouped values, for printing."""
    g = grid.apply(lambda col: col.map(lambda v: indian_grouping(v, decimals) if np.isfinite(v) else "-"))
    g.index = [f"{w:.2%}" for w in grid.index]
    g.columns = [f"{x:.2%}" for x in grid.columns]
    g.index.name, g.columns.name = "WACC", "g"
    return g
