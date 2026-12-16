"""Command line interface.

    indiadcf value     examples/inputs/example_co.yaml
    indiadcf reverse   examples/inputs/example_co.yaml
    indiadcf grid      examples/inputs/example_co.yaml
    indiadcf tearsheet examples/inputs/example_co.yaml --peers data/sample/peers.csv --out examples/out
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

import numpy as np

from .dcf import run_dcf
from .fmt import indian_grouping, pct, rupees
from .inputs import load_inputs
from .reverse import implied_revenue_growth, implied_terminal_margin
from .sensitivity import format_grid, sensitivity_grid


def _table(title: str, rows: list[tuple[str, str]]) -> str:
    w1 = max(len(k) for k, _ in rows)
    w2 = max(len(v) for _, v in rows)
    rule = "-" * (w1 + w2 + 3)
    out = [title, rule]
    out += [f"{k:<{w1}}   {v:>{w2}}" if k else rule for k, v in rows]
    out.append(rule)
    return "\n".join(out)


def _cmd_value(args: argparse.Namespace) -> int:
    inputs = load_inputs(args.file)
    r = run_dcf(inputs, method=args.method, mid_year=False if args.year_end else None)
    method = "Gordon growth" if r.method == "gordon" else f"exit {inputs.exit_ev_ebitda:.1f}x EV/EBITDA"
    rows = [
        ("Cost of equity (CAPM)", pct(r.cost_of_equity, 2)),
        ("WACC", pct(r.wacc, 2)),
        ("Terminal method", method),
        ("Terminal growth" if r.method == "gordon" else "Implied terminal growth",
         pct(r.terminal_growth if r.method == "gordon" else r.implied_terminal_growth, 2)),
        ("Mid-year convention", "yes" if r.mid_year else "no"),
        ("", ""),
        ("Sum of PV(FCFF)", indian_grouping(r.sum_pv_fcff)),
        ("PV of terminal value", indian_grouping(r.pv_terminal_value)),
        ("Enterprise value", indian_grouping(r.enterprise_value)),
        ("Less: net debt", indian_grouping(r.net_debt)),
        ("Less: minority interest", indian_grouping(r.minority_interest)),
        ("Equity value", indian_grouping(r.equity_value)),
        ("", ""),
        ("Value per share", rupees(r.value_per_share, 1)),
        ("Current price", rupees(r.share_price, 1)),
        ("Upside / downside", pct(r.upside, 1, signed=True)),
        ("Terminal value share of EV", pct(r.terminal_value_share, 1)),
    ]
    print(_table(f"{inputs.company} · {inputs.currency}", rows))
    if args.forecast:
        cols = ["revenue", "growth", "ebit_margin", "nopat", "capex", "delta_nwc", "fcff", "pv_fcff"]
        fc = r.forecast[cols].copy()
        for c in cols:
            fc[c] = fc[c].map(pct if c in ("growth", "ebit_margin") else indian_grouping)
        print()
        print(fc.to_string())
    return 0


def _cmd_reverse(args: argparse.Namespace) -> int:
    inputs = load_inputs(args.file)
    price = args.price if args.price is not None else inputs.share_price
    g = implied_revenue_growth(inputs, price=price)
    m = implied_terminal_margin(inputs, price=price)
    rows = [
        ("Share price", rupees(price, 1)),
        ("Model value per share", rupees(run_dcf(inputs).value_per_share, 1)),
        ("", ""),
        ("Implied constant revenue growth", pct(g, 2)),
        ("Model average growth", pct(float(np.mean(inputs.revenue_growth)), 2)),
        ("", ""),
        ("Implied terminal EBIT margin", pct(m, 2)),
        ("Model terminal EBIT margin", pct(inputs.ebit_margin[-1], 2)),
    ]
    print(_table(f"Reverse DCF · {inputs.company}", rows))
    return 0


def _cmd_grid(args: argparse.Namespace) -> int:
    inputs = load_inputs(args.file)
    grid = sensitivity_grid(inputs)
    print(f"Value per share (₹), {inputs.company}: rows = WACC, columns = terminal growth")
    print(format_grid(grid).to_string(na_rep="-"))
    return 0


def _cmd_tearsheet(args: argparse.Namespace) -> int:
    from .peers import load_peers
    from .report import build_pack, write_tear_sheet

    inputs = load_inputs(args.file)
    peers = load_peers(args.peers) if args.peers else None
    md, png = write_tear_sheet(build_pack(inputs, peers), args.out)
    print(f"wrote {md}\nwrote {png}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="indiadcf", description="DCF valuation for Indian listed companies.")
    sub = p.add_subparsers(dest="command", required=True)

    v = sub.add_parser("value", help="run the DCF and print a summary")
    v.add_argument("file", help="inputs YAML")
    v.add_argument("--method", choices=["gordon", "exit_multiple"], default=None)
    v.add_argument("--year-end", action="store_true", help="use year-end instead of mid-year discounting")
    v.add_argument("--forecast", action="store_true", help="also print the FCFF forecast table")
    v.set_defaults(func=_cmd_value)

    r = sub.add_parser("reverse", help="solve for the growth and margin implied by the price")
    r.add_argument("file")
    r.add_argument("--price", type=float, default=None, help="price to reverse-engineer (default: from YAML)")
    r.set_defaults(func=_cmd_reverse)

    g = sub.add_parser("grid", help="print the WACC x terminal growth sensitivity grid")
    g.add_argument("file")
    g.set_defaults(func=_cmd_grid)

    t = sub.add_parser("tearsheet", help="write a markdown + PNG tear sheet")
    t.add_argument("file")
    t.add_argument("--peers", default=None, help="peer CSV (optional)")
    t.add_argument("--out", default="examples/out")
    t.set_defaults(func=_cmd_tearsheet)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
