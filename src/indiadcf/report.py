"""Run every piece of the model once and turn it into a markdown and PNG tear sheet."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .dcf import DCFResult, run_dcf, value_bridge
from .fmt import indian_grouping, pct, rupees
from .inputs import DCFInputs
from .peers import peer_valuation
from .reverse import implied_revenue_growth, implied_terminal_margin
from .scenarios import run_scenarios
from .sensitivity import sensitivity_grid


@dataclass(frozen=True, eq=False)
class ValuationPack:
    """All outputs for one company, computed together so charts and tables agree."""

    inputs: DCFInputs
    result: DCFResult
    gordon: DCFResult
    exit: DCFResult
    grid: pd.DataFrame
    scenarios: pd.DataFrame
    peer_table: pd.DataFrame | None
    implied_growth: float
    implied_margin: float
    exit_range: tuple[float, float]


def build_pack(inputs: DCFInputs, peers: pd.DataFrame | None = None, exit_band: float = 2.0) -> ValuationPack:
    """Run DCF (both terminal methods), grid, scenarios, reverse DCF and peers."""
    gordon = run_dcf(inputs, method="gordon")
    exit_ = run_dcf(inputs, method="exit_multiple")
    lo = run_dcf(inputs, method="exit_multiple", exit_multiple=inputs.exit_ev_ebitda - exit_band).value_per_share
    hi = run_dcf(inputs, method="exit_multiple", exit_multiple=inputs.exit_ev_ebitda + exit_band).value_per_share
    return ValuationPack(
        inputs=inputs,
        result=gordon if inputs.terminal_method == "gordon" else exit_,
        gordon=gordon,
        exit=exit_,
        grid=sensitivity_grid(inputs),
        scenarios=run_scenarios(inputs),
        peer_table=peer_valuation(inputs, peers) if peers is not None else None,
        implied_growth=implied_revenue_growth(inputs),
        implied_margin=implied_terminal_margin(inputs),
        exit_range=(lo, hi),
    )


def football_field_ranges(pack: ValuationPack, band: float = 0.01) -> pd.DataFrame:
    """Low / mid / high value per share for each method (rows in display order)."""
    inp = pack.inputs
    g = pack.grid
    w0 = pack.gordon.wacc
    near_w = np.abs(g.index.to_numpy() - w0) <= band + 1e-9
    near_g = np.abs(g.columns.to_numpy() - inp.terminal_growth) <= band + 1e-9
    sub = g.to_numpy()[np.ix_(near_w, near_g)]
    rows = [
        {"label": f"DCF Gordon\nWACC/g ±{band:.0%}", "low": np.nanmin(sub), "mid": pack.gordon.value_per_share, "high": np.nanmax(sub)},
        {"label": f"DCF exit multiple\n{inp.exit_ev_ebitda:.0f}x ± 2x", "low": pack.exit_range[0],
         "mid": pack.exit.value_per_share, "high": pack.exit_range[1]},
        {"label": "Scenarios\nbear to bull", "low": pack.scenarios["value_per_share"].min(),
         "mid": pack.scenarios["value_per_share"].get("base", pack.gordon.value_per_share),
         "high": pack.scenarios["value_per_share"].max()},
    ]
    if pack.peer_table is not None:
        for method, row in pack.peer_table.iterrows():
            rows.append({"label": f"Peers {method}\ninter-quartile", "low": row["value_low"],
                         "mid": row["value_median"], "high": row["value_high"]})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md_table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join([df.index.name or ""] + cols) + " |",
             "|" + "---|" * (len(cols) + 1)]
    for idx, row in df.iterrows():
        lines.append("| " + " | ".join([str(idx)] + [str(v) for v in row.tolist()]) + " |")
    return "\n".join(lines)


def tear_sheet_markdown(pack: ValuationPack) -> str:
    """A one-page markdown summary of the valuation."""
    r, inp = pack.result, pack.inputs
    method = "Gordon growth" if r.method == "gordon" else f"exit multiple ({inp.exit_ev_ebitda:.1f}x EV/EBITDA)"
    fc = r.forecast
    fc_view = pd.DataFrame(
        {
            "Revenue": fc["revenue"].map(indian_grouping),
            "Growth": fc["growth"].map(pct),
            "EBIT margin": fc["ebit_margin"].map(pct),
            "NOPAT": fc["nopat"].map(indian_grouping),
            "Capex": fc["capex"].map(indian_grouping),
            "Chg NWC": fc["delta_nwc"].map(indian_grouping),
            "FCFF": fc["fcff"].map(indian_grouping),
            "PV FCFF": fc["pv_fcff"].map(indian_grouping),
        }
    )
    fc_view.index = [f"Y{i}" for i in fc.index]
    fc_view.index.name = "Year"

    sc = pack.scenarios.copy()
    sc_view = pd.DataFrame(
        {
            "Value / share": sc["value_per_share"].map(rupees),
            "Upside": sc["upside"].map(lambda x: pct(x, signed=True)),
            "WACC": sc["wacc"].map(pct),
            "g": sc["terminal_growth"].map(pct),
            "TV share of EV": sc["terminal_value_share"].map(lambda x: pct(x, 0)),
        },
        index=sc.index,
    )

    lines = [
        f"# {inp.company}: DCF tear sheet",
        "",
        f"*Money in {inp.currency}; per-share values in ₹. All inputs are invented for illustration.*",
        "",
        "## Headline",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Cost of equity (CAPM) | {pct(r.cost_of_equity, 2)} |",
        f"| WACC | {pct(r.wacc, 2)} |",
        f"| Terminal method | {method} |",
        f"| Terminal growth | {pct(inp.terminal_growth, 2)} |",
        f"| Mid-year convention | {'yes' if r.mid_year else 'no'} |",
        f"| Sum of PV(FCFF) | {indian_grouping(r.sum_pv_fcff)} |",
        f"| PV of terminal value | {indian_grouping(r.pv_terminal_value)} |",
        f"| Enterprise value | {indian_grouping(r.enterprise_value)} |",
        f"| Less net debt | {indian_grouping(r.net_debt)} |",
        f"| Less minority interest | {indian_grouping(r.minority_interest)} |",
        f"| Equity value | {indian_grouping(r.equity_value)} |",
        f"| **Value per share** | **{rupees(r.value_per_share)}** |",
        f"| Current price | {rupees(r.share_price)} |",
        f"| Upside / downside | {pct(r.upside, 1, signed=True)} |",
        f"| Terminal value share of EV | {pct(r.terminal_value_share, 0)} |",
        "",
        f"> Terminal value is {pct(r.terminal_value_share, 0)} of enterprise value. "
        "The long-run assumptions drive most of this answer, so test them first.",
        "",
        "## Cross-checks",
        "",
        f"- Gordon growth value: {rupees(pack.gordon.value_per_share)} "
        f"(implies {pack.gordon.implied_exit_multiple:.1f}x exit EV/EBITDA)",
        f"- Exit multiple value: {rupees(pack.exit.value_per_share)} "
        f"(implies {pct(pack.exit.implied_terminal_growth, 2)} perpetual growth)",
        f"- Reverse DCF: the price implies {pct(pack.implied_growth)} constant revenue growth "
        f"(model average {pct(float(np.mean(inp.revenue_growth)))}), "
        f"or a terminal EBIT margin of {pct(pack.implied_margin)} (model {pct(inp.ebit_margin[-1])}).",
        "",
        "## Forecast",
        "",
        _md_table(fc_view),
        "",
        "## Scenarios",
        "",
        _md_table(sc_view),
        "",
    ]
    if pack.peer_table is not None:
        pt = pack.peer_table
        pv = pd.DataFrame(
            {
                "Median multiple": pt["multiple_median"].map(lambda x: f"{x:.1f}x"),
                "Value (25th pct)": pt["value_low"].map(rupees),
                "Value (median)": pt["value_median"].map(rupees),
                "Value (75th pct)": pt["value_high"].map(rupees),
            },
            index=pt.index,
        )
        lines += ["## Peer multiples (illustrative peers)", "", _md_table(pv), ""]
    lines += ["---", "Educational model. Not investment advice."]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# PNG tear sheet
# --------------------------------------------------------------------------


def tear_sheet_figure(pack: ValuationPack):
    """One-page PNG: headline, value bridge, sensitivity heatmap and football field."""
    from matplotlib import pyplot as plt
    from matplotlib.gridspec import GridSpec

    from . import plotting as P

    P.apply_theme()
    r, inp = pack.result, pack.inputs
    fig = plt.figure(figsize=(14, 9.6), dpi=100)
    gs = GridSpec(3, 2, figure=fig, height_ratios=[0.28, 1.15, 1.35], width_ratios=[1.3, 1],
                  left=0.06, right=0.97, top=0.95, bottom=0.07, hspace=0.36, wspace=0.30)

    # Header strip
    head = fig.add_subplot(gs[0, :])
    head.axis("off")
    head.text(0, 0.98, inp.company, fontsize=17, fontweight="bold", color=P.TEXT, va="top")
    head.text(0, 0.30, f"DCF tear sheet · {inp.currency} · per-share in ₹", fontsize=9, color=P.MUTED, va="top")
    tiles = [
        ("Value / share", rupees(r.value_per_share), P.TEXT),
        ("Price", rupees(r.share_price), P.MUTED),
        ("Upside", pct(r.upside, 1, signed=True), P.GREEN if r.upside >= 0 else P.RED),
        ("WACC", pct(r.wacc, 2), P.TEXT),
        ("TV share of EV", pct(r.terminal_value_share, 0), P.SAFFRON),
        ("Price implies", f"{pct(pack.implied_growth)} growth", P.BLUE),
    ]
    for k, (lbl, val, col) in enumerate(tiles):
        x = 0.335 + k * 0.113
        head.text(x, 0.98, lbl, fontsize=8, color=P.MUTED, va="top")
        head.text(x, 0.52, val, fontsize=13, color=col, va="top", fontweight="bold")

    ax_w = fig.add_subplot(gs[1, 0])
    P.draw_waterfall(ax_w, value_bridge(r), label_size=7)
    ax_w.set_title(f"Value bridge ({inp.currency})", pad=8)

    ax_t = fig.add_subplot(gs[1, 1])
    ax_t.axis("off")
    ax_t.set_title("Key assumptions", pad=8)
    ka = [
        ("Revenue growth Y1→Y%d" % inp.forecast_years, f"{pct(inp.revenue_growth[0])} → {pct(inp.revenue_growth[-1])}"),
        ("EBIT margin Y1→Y%d" % inp.forecast_years, f"{pct(inp.ebit_margin[0])} → {pct(inp.ebit_margin[-1])}"),
        ("Tax rate", pct(inp.tax_rate, 2)),
        ("Capex / D&A (% rev)", f"{pct(inp.capex_pct_revenue)} / {pct(inp.da_pct_revenue)}"),
        ("Cost of equity (CAPM)", pct(r.cost_of_equity, 2)),
        ("Terminal growth / exit", f"{pct(inp.terminal_growth)} / {inp.exit_ev_ebitda:.0f}x"),
        ("Gordon vs exit value", f"{rupees(pack.gordon.value_per_share)} / {rupees(pack.exit.value_per_share)}"),
        ("Implied terminal margin", pct(pack.implied_margin)),
    ]
    for k, (lbl, val) in enumerate(ka):
        y = 0.94 - k * 0.12
        ax_t.text(0.0, y, lbl, color=P.MUTED, fontsize=9, va="top", transform=ax_t.transAxes)
        ax_t.text(1.0, y, val, color=P.TEXT, fontsize=9, va="top", ha="right", transform=ax_t.transAxes)

    ax_h = fig.add_subplot(gs[2, 0])
    P.draw_heatmap(ax_h, pack.grid, r.share_price, pack.gordon.wacc, inp.terminal_growth, fontsize=6)
    ax_h.set_title("Value per share: WACC x terminal growth (line = price)", pad=8)

    ax_f = fig.add_subplot(gs[2, 1])
    P.draw_football_field(ax_f, football_field_ranges(pack), r.share_price, label_size=7)
    ax_f.set_title("Football field (₹ per share)", pad=8)

    P.footnote(fig)
    return fig


def write_tear_sheet(pack: ValuationPack, out_dir: str | Path) -> tuple[Path, Path]:
    """Write tear_sheet.md and tear_sheet.png into `out_dir`."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md_path = out / "tear_sheet.md"
    md_path.write_text(tear_sheet_markdown(pack), encoding="utf-8")
    from matplotlib import pyplot as plt

    fig = tear_sheet_figure(pack)
    png_path = out / "tear_sheet.png"
    fig.savefig(png_path, dpi=100)
    plt.close(fig)
    return md_path, png_path
