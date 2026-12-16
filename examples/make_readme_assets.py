"""Regenerate every image and GIF used by the README into assets/.

    python examples/make_readme_assets.py

All inputs are invented ("Example Co (illustrative)") and the peer set is simulated.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from indiadcf import load_inputs, load_peers
from indiadcf import plotting as P
from indiadcf.animation import make_bridge_gif
from indiadcf.fmt import pct
from indiadcf.report import build_pack, football_field_ranges, tear_sheet_figure
from indiadcf.reverse import implied_growth_curve

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


def save(fig, name: str, dpi: int = 110) -> Path:
    path = ASSETS / name
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    P.apply_theme()
    inputs = load_inputs(ROOT / "examples" / "inputs" / "example_co.yaml")
    peers = load_peers(ROOT / "data" / "sample" / "peers.csv")
    pack = build_pack(inputs, peers)
    r = pack.result
    written = []

    # 1. Hero GIF: the value bridge builds step by step.
    written.append(make_bridge_gif(r, ASSETS / "hero.gif"))

    # 2. Sensitivity heatmap.
    fig, ax = plt.subplots(figsize=(8.6, 5.6))
    fig.subplots_adjust(left=0.1, right=0.98, top=0.86, bottom=0.12)
    P.draw_heatmap(ax, pack.grid, inputs.share_price, r.wacc, inputs.terminal_growth)
    fig.text(0.1, 0.94, "Value per share (₹) across WACC and terminal growth", fontsize=12, fontweight="bold")
    fig.text(0.1, 0.9, f"11 x 9 grid · box = base case · saffron line = current price ₹{inputs.share_price:,.0f}",
             fontsize=8.5, color=P.MUTED)
    P.footnote(fig)
    written.append(save(fig, "sensitivity_heatmap.png"))

    # 3. Football field.
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    fig.subplots_adjust(left=0.22, right=0.97, top=0.84, bottom=0.13)
    P.draw_football_field(ax, football_field_ranges(pack), inputs.share_price)
    fig.text(0.22, 0.93, "Football field: value per share by method", fontsize=12, fontweight="bold")
    fig.text(0.22, 0.885, "bar = range · dark tick = central value · dashed line = current price",
             fontsize=8.5, color=P.MUTED)
    P.footnote(fig)
    written.append(save(fig, "football_field.png"))

    # 4. Reverse DCF curve.
    prices = np.linspace(300, 900, 41)
    curve = implied_growth_curve(inputs, prices)
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    fig.subplots_adjust(left=0.11, right=0.97, top=0.84, bottom=0.13)
    P.draw_reverse_curve(ax, curve, inputs.share_price, pack.implied_growth, float(np.mean(inputs.revenue_growth)))
    fig.text(0.11, 0.93, "Reverse DCF: growth the share price already assumes", fontsize=12, fontweight="bold")
    fig.text(0.11, 0.885, f"constant 5-year revenue growth that sets DCF value = price · "
             f"WACC {pct(r.wacc, 2)} · g {pct(inputs.terminal_growth)}", fontsize=8.5, color=P.MUTED)
    P.footnote(fig)
    written.append(save(fig, "reverse_dcf.png"))

    # 5. One-page tear sheet.
    fig = tear_sheet_figure(pack)
    written.append(save(fig, "tear_sheet.png", dpi=100))

    for p in written:
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size / 1024:,.0f} KB")


if __name__ == "__main__":
    main()
