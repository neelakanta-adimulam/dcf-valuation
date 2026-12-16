"""Shared chart theme and the four chart types used in the README and tear sheet.

Colours follow neelakanta.in: dark background, cream text, saffron accent.
"""

from __future__ import annotations

import re
from typing import Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .fmt import indian_grouping, pct, rupees  # noqa: E402

BG = "#0b0f14"
PANEL = "#121821"
GRID = "#1f2a37"
TEXT = "#f3efe4"
MUTED = "#8b95a5"
SAFFRON = "#F5A524"
GREEN = "#2eb961"
RED = "#e25151"
BLUE = "#5a8cf2"
PURPLE = "#9068ea"
FONT = "DejaVu Sans Mono"

SIM_NOTE = "Example Co is invented · Simulated data · for illustration"


def apply_theme() -> None:
    """Set matplotlib rcParams for the dark theme."""
    plt.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": PANEL,
            "savefig.facecolor": BG,
            "axes.edgecolor": GRID,
            "axes.labelcolor": MUTED,
            "axes.titlecolor": TEXT,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": TEXT,
            "font.family": FONT,
            "font.size": 9,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
        }
    )


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    """Thin spines, no top/right, subtle grid on one axis."""
    ax.set_facecolor(PANEL)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
        ax.spines[side].set_linewidth(0.8)
    ax.grid(False)
    if grid_axis:
        ax.grid(True, axis=grid_axis, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, labelsize=8, length=3)


def footnote(fig: plt.Figure, text: str = SIM_NOTE, x: float = 0.99, y: float = 0.012) -> None:
    """Small muted note in the bottom-right corner."""
    fig.text(x, y, text, ha="right", va="bottom", color=MUTED, fontsize=7, family=FONT)


# --------------------------------------------------------------------------
# Value bridge waterfall
# --------------------------------------------------------------------------

_SHORT_LABELS = {
    "PV terminal": "Terminal\nvalue",
    "Enterprise value": "EV",
    "Net debt": "Net\ndebt",
    "Net cash": "Net\ncash",
    "Minority int.": "Minority\nint.",
    "Equity value": "Equity",
}


def _short_label(label: str) -> str:
    m = re.match(r"PV FCFF Y(\d+)", label)
    if m:
        return f"FCFF\nY{m.group(1)}"
    return _SHORT_LABELS.get(label, label)


def _bar_colour(row: pd.Series) -> str:
    if row["kind"] == "total":
        return SAFFRON
    if row["label"] == "PV terminal":
        return PURPLE
    if row["label"].startswith("PV FCFF"):
        return BLUE
    return GREEN if row["value"] >= 0 else RED


def draw_waterfall(
    ax: plt.Axes,
    bridge: pd.DataFrame,
    progress: Sequence[float] | None = None,
    label_size: float = 7.5,
) -> None:
    """Draw the EV-to-equity bridge. `progress[i]` in [0, 1] grows bar i (for animation)."""
    n = len(bridge)
    prog = np.ones(n) if progress is None else np.clip(np.asarray(progress, dtype=float), 0, 1)
    top = float(max(bridge["start"].max(), bridge["end"].max()))
    style_axes(ax)
    ax.set_xlim(-0.6, n - 0.4)
    ax.set_ylim(0, top * 1.14)
    ax.set_xticks(range(n))
    ax.set_xticklabels([_short_label(lbl) for lbl in bridge["label"]], fontsize=7.5)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: indian_grouping(v)))
    for i, row in bridge.iterrows():
        p = prog[i]
        if p <= 0:
            continue
        colour = _bar_colour(row)
        if row["kind"] == "total":
            bottom, height = 0.0, row["end"] * p
        else:
            bottom, height = row["start"], (row["end"] - row["start"]) * p
        ax.bar(i, height, bottom=bottom, width=0.64, color=colour, linewidth=0, zorder=3)
        if p >= 1:
            y_text = max(row["start"], row["end"]) if row["kind"] != "total" else row["end"]
            txt = indian_grouping(row["value"])
            ax.text(i, y_text + top * 0.015, txt, ha="center", va="bottom", fontsize=label_size,
                    color=TEXT if row["kind"] == "total" else MUTED, zorder=4)
            if i + 1 < n and prog[i + 1] > 0:
                ax.plot([i + 0.32, i + 0.68], [row["end"], row["end"]], color=MUTED, lw=0.7, ls=(0, (2, 2)), zorder=2)


# --------------------------------------------------------------------------
# Sensitivity heatmap
# --------------------------------------------------------------------------

_HEAT_CMAP = LinearSegmentedColormap.from_list("dcf", [RED, "#3a2a30", "#1d2733", "#1f3a2c", GREEN])


def draw_heatmap(
    ax: plt.Axes,
    grid: pd.DataFrame,
    price: float,
    base_wacc: float | None = None,
    base_growth: float | None = None,
    annotate: bool = True,
    fontsize: float = 6.5,
):
    """Value per share heatmap (WACC rows x growth columns), centred on the current price.

    Cells above the price shade green, below shade red. A saffron line traces
    where value equals price, and a saffron box marks the base case.
    """
    vals = grid.to_numpy(dtype=float)
    finite = vals[np.isfinite(vals)]
    vmin = min(float(finite.min()), price * 0.98)
    vmax = max(float(finite.max()), price * 1.02)
    norm = TwoSlopeNorm(vcenter=price, vmin=vmin, vmax=vmax)
    cmap = _HEAT_CMAP.copy()
    cmap.set_bad(BG)
    img = ax.imshow(np.ma.masked_invalid(vals), cmap=cmap, norm=norm, aspect="auto", interpolation="nearest")
    style_axes(ax, grid_axis="")
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_xticks(range(grid.shape[1]))
    ax.set_xticklabels([pct(g, 1) for g in grid.columns], fontsize=7)
    ax.set_yticks(range(grid.shape[0]))
    ax.set_yticklabels([pct(w, 1) for w in grid.index], fontsize=7)
    ax.set_xlabel("terminal growth g", fontsize=8)
    ax.set_ylabel("WACC", fontsize=8)
    if annotate:
        for i in range(vals.shape[0]):
            for j in range(vals.shape[1]):
                v = vals[i, j]
                if np.isfinite(v):
                    ax.text(j, i, indian_grouping(v), ha="center", va="center", fontsize=fontsize, color=TEXT)
    if np.nanmin(vals) < price < np.nanmax(vals):
        xx, yy = np.meshgrid(np.arange(vals.shape[1]), np.arange(vals.shape[0]))
        ax.contour(xx, yy, np.ma.masked_invalid(vals), levels=[price], colors=[SAFFRON], linewidths=1.4)
    if base_wacc is not None and base_growth is not None:
        i = int(np.argmin(np.abs(grid.index.to_numpy() - base_wacc)))
        j = int(np.argmin(np.abs(grid.columns.to_numpy() - base_growth)))
        ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, edgecolor=SAFFRON, lw=1.8, zorder=5))
    return img


# --------------------------------------------------------------------------
# Football field
# --------------------------------------------------------------------------

_FIELD_COLOURS = [BLUE, PURPLE, SAFFRON, GREEN, "#4fb3c8", "#c77dba"]


def draw_football_field(ax: plt.Axes, ranges: pd.DataFrame, price: float, label_size: float = 7.5) -> None:
    """Horizontal low-high bars per method with a tick at the mid value and a price line."""
    style_axes(ax, grid_axis="x")
    n = len(ranges)
    ys = np.arange(n)[::-1]
    span_lo = min(ranges["low"].min(), price)
    span_hi = max(ranges["high"].max(), price)
    pad = (span_hi - span_lo) * 0.16
    ax.set_xlim(span_lo - pad, span_hi + pad)
    ax.set_ylim(-0.75, n - 0.4)
    for k, (y, (_, row)) in enumerate(zip(ys, ranges.iterrows())):
        c = _FIELD_COLOURS[k % len(_FIELD_COLOURS)]
        ax.barh(y, row["high"] - row["low"], left=row["low"], height=0.52, color=c, alpha=0.85, linewidth=0, zorder=3)
        ax.plot([row["mid"], row["mid"]], [y - 0.26, y + 0.26], color=BG, lw=2.0, zorder=4)
        ax.text(row["low"] - pad * 0.06, y, indian_grouping(row["low"]), ha="right", va="center", fontsize=label_size, color=MUTED)
        ax.text(row["high"] + pad * 0.06, y, indian_grouping(row["high"]), ha="left", va="center", fontsize=label_size, color=MUTED)
    ax.set_yticks(ys)
    ax.set_yticklabels(ranges["label"], fontsize=7.5, color=TEXT)
    ax.axvline(price, color=SAFFRON, lw=1.4, ls=(0, (4, 2)), zorder=5)
    ax.text(price, -0.66, f" price {rupees(price)}", color=SAFFRON, fontsize=7.5, va="bottom", ha="left")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: rupees(v)))


# --------------------------------------------------------------------------
# Reverse DCF curve
# --------------------------------------------------------------------------


def draw_reverse_curve(
    ax: plt.Axes, curve: pd.DataFrame, price: float, implied_growth: float, model_growth: float
) -> None:
    """Implied constant revenue growth against share price."""
    style_axes(ax, grid_axis="both")
    c = curve.dropna()
    ax.plot(c["price"], c["implied_growth"], color=BLUE, lw=2.0, zorder=3)
    ax.axhline(model_growth, color=MUTED, lw=0.9, ls=(0, (3, 3)))
    ax.text(c["price"].min(), model_growth, f" model's average growth {pct(model_growth)}",
            color=MUTED, fontsize=7.5, va="bottom")
    ax.axvline(price, color=SAFFRON, lw=0.9, ls=(0, (3, 3)))
    ax.scatter([price], [implied_growth], s=46, color=SAFFRON, zorder=5, edgecolor=BG, linewidth=1.2)
    ax.annotate(
        f"price {rupees(price)}\nimplies {pct(implied_growth)} a year",
        xy=(price, implied_growth), xytext=(14, -30), textcoords="offset points",
        color=TEXT, fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8),
    )
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: rupees(v)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: pct(v, 0)))
    ax.set_xlabel("share price", fontsize=8)
    ax.set_ylabel("implied constant revenue growth", fontsize=8)
