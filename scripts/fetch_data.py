"""Pull a listed company's share price and share count to help fill the YAML.

Run this on your own machine (it needs internet access and yfinance):

    pip install yfinance
    python scripts/fetch_data.py RELIANCE.NS
    python scripts/fetch_data.py TCS.NS --peers INFY.NS WIPRO.NS HCLTECH.NS

NSE tickers end in .NS and BSE tickers in .BO. The script prints a YAML
snippet in INR crore (1 crore = 10,000,000). It only fills market data:
revenue, margins, capex, working capital and the WACC block still need your
own reading of the annual report. Always check the numbers against the
company's filings; Yahoo data can be stale or mislabelled.

With --peers it also writes data/real/peers.csv in the same layout as the
sample file, using trailing / forward multiples where Yahoo has them.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CRORE = 1e7


def _need_yfinance():
    try:
        import yfinance as yf  # noqa: F401
    except ImportError:
        sys.exit("yfinance is not installed. Run: pip install yfinance")
    import yfinance as yf

    return yf


def snapshot(ticker: str) -> dict[str, float | str | None]:
    """Price, shares, cash, debt and currency for one ticker (None where missing)."""
    yf = _need_yfinance()
    t = yf.Ticker(ticker)
    info: dict = {}
    try:
        info = t.info or {}
    except Exception as exc:  # Yahoo sometimes fails on .info; fast_info is lighter
        print(f"warning: .info failed for {ticker}: {exc}", file=sys.stderr)
    fast = getattr(t, "fast_info", {}) or {}

    def pick(*vals):
        for v in vals:
            if v not in (None, 0):
                return v
        return None

    price = pick(fast.get("last_price") if hasattr(fast, "get") else None,
                 info.get("currentPrice"), info.get("regularMarketPrice"))
    shares = pick(fast.get("shares") if hasattr(fast, "get") else None, info.get("sharesOutstanding"))
    return {
        "ticker": ticker,
        "name": info.get("longName") or info.get("shortName") or ticker,
        "currency": info.get("currency") or (fast.get("currency") if hasattr(fast, "get") else None),
        "price": price,
        "shares": shares,
        "cash": info.get("totalCash"),
        "debt": info.get("totalDebt"),
        "ev_ebitda": info.get("enterpriseToEbitda"),
        "pe": pick(info.get("forwardPE"), info.get("trailingPE")),
    }


def yaml_snippet(s: dict) -> str:
    def cr(x):
        return "null  # fill in" if x is None else f"{x / CRORE:,.1f}".replace(",", "")

    return "\n".join(
        [
            f"# {s['name']} ({s['ticker']}), pulled with yfinance. Check against filings.",
            f"company: \"{s['name']}\"",
            "currency: \"INR crore\"",
            f"share_price: {s['price'] if s['price'] is not None else 'null  # fill in'}",
            f"shares_outstanding: {cr(s['shares'])}   # crore shares",
            f"cash: {cr(s['cash'])}",
            f"debt: {cr(s['debt'])}",
            "# base_revenue, revenue_growth, ebit_margin, capex, NWC and the wacc block: from your own research",
        ]
    )


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ticker", help="e.g. RELIANCE.NS")
    ap.add_argument("--peers", nargs="*", default=[], help="peer tickers for data/real/peers.csv")
    args = ap.parse_args(argv)

    s = snapshot(args.ticker)
    if s["currency"] not in (None, "INR"):
        print(f"note: {args.ticker} is quoted in {s['currency']}, not INR", file=sys.stderr)
    print(yaml_snippet(s))

    if args.peers:
        import pandas as pd

        rows = []
        for tk in args.peers:
            p = snapshot(tk)
            rows.append({"company": p["name"], "ev_ebitda": p["ev_ebitda"], "pe": p["pe"]})
        out = Path(__file__).resolve().parents[1] / "data" / "real" / "peers.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="") as fh:
            fh.write("# Pulled with yfinance by scripts/fetch_data.py. Multiples as reported by Yahoo; verify.\n")
            pd.DataFrame(rows).dropna().to_csv(fh, index=False)
        print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
