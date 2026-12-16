# india-dcf-valuation

Discounted cash flow valuation for Indian listed companies: DCF, reverse DCF, sensitivity grids, scenarios and peer multiples, in plain Python.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-5a8cf2.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-F5A524.svg)](LICENSE)
[![CI](https://github.com/neelakanta-adimulam/india-dcf-valuation/actions/workflows/ci.yml/badge.svg)](https://github.com/neelakanta-adimulam/india-dcf-valuation/actions/workflows/ci.yml)
[![tests: pytest](https://img.shields.io/badge/tests-pytest-2eb961.svg)](tests/)

![Value bridge building from PV of free cash flow to value per share](assets/hero.gif)

*The value bridge for "Example Co (illustrative)", an invented company. Every input in this repo is made up.*

## What it does

- Builds a five-year FCFF forecast from a short YAML file (growth path, margin path, capex, D&A, working capital) in INR crore.
- Prices the cost of capital with CAPM and a target-weight WACC, using India's 25.17% new-regime corporate tax rate by default.
- Values the terminal year two ways, Gordon growth and exit EV/EBITDA, and reports what each one implies about the other.
- Walks enterprise value to equity value and value per share, and tells you how much of EV sits in the terminal value.
- Runs a reverse DCF: the constant revenue growth, or the terminal EBIT margin, that the current share price already assumes.
- Produces an 11 x 9 WACC by terminal-growth grid, bear / base / bull scenarios and a peer-multiple cross-check.
- Writes a markdown tear sheet and a one-page PNG, from Python or from the `indiadcf` command line.

## Quick start

```bash
git clone https://github.com/neelakanta-adimulam/india-dcf-valuation
cd india-dcf-valuation
pip install -e .
```

```python
from indiadcf import implied_revenue_growth, load_inputs, run_dcf, sensitivity_grid

inputs = load_inputs("examples/inputs/example_co.yaml")
result = run_dcf(inputs)  # Gordon growth, mid-year convention

print(f"WACC              {result.wacc:.2%}")
print(f"Enterprise value  {result.enterprise_value:,.0f} crore")
print(f"Value per share   ₹{result.value_per_share:,.1f}  vs price ₹{result.share_price:,.0f}  ({result.upside:+.1%})")
print(f"Terminal value    {result.terminal_value_share:.0%} of EV")
print(f"Price implies     {implied_revenue_growth(inputs):.1%} revenue growth a year")

grid = sensitivity_grid(inputs)  # 11 x 9 DataFrame, rows = WACC, cols = g
print(grid.shape, f"range ₹{grid.min().min():,.0f} to ₹{grid.max().max():,.0f}")
```

```text
WACC              12.06%
Enterprise value  26,118 crore
Value per share   ₹549.7  vs price ₹520  (+5.7%)
Terminal value    77% of EV
Price implies     11.1% revenue growth a year
(11, 9) range ₹344 to ₹1,467
```

The same thing from the shell:

```text
$ indiadcf value examples/inputs/example_co.yaml
Example Co (illustrative) · INR crore
------------------------------------------
Cost of equity (CAPM)               13.00%
WACC                                12.06%
Terminal method              Gordon growth
Terminal growth                      5.00%
Mid-year convention                    yes
------------------------------------------
Sum of PV(FCFF)                      5,979
PV of terminal value                20,139
Enterprise value                    26,118
Less: net debt                       1,200
Less: minority interest                180
Equity value                        24,738
------------------------------------------
Value per share                     ₹549.7
Current price                       ₹520.0
Upside / downside                    +5.7%
Terminal value share of EV           77.1%
------------------------------------------

$ indiadcf reverse examples/inputs/example_co.yaml
Reverse DCF · Example Co (illustrative)
----------------------------------------
Share price                       ₹520.0
Model value per share             ₹549.7
----------------------------------------
Implied constant revenue growth   11.13%
Model average growth              12.40%
----------------------------------------
Implied terminal EBIT margin      16.25%
Model terminal EBIT margin        17.00%
----------------------------------------
```

Other commands: `indiadcf grid <yaml>` prints the sensitivity grid, and
`indiadcf tearsheet <yaml> --peers data/sample/peers.csv --out examples/out` writes `tear_sheet.md` and `tear_sheet.png`.
Add `--method exit_multiple`, `--year-end` or `--forecast` to `indiadcf value` to change the terminal method, switch off mid-year discounting, or print the forecast table.

## Output gallery

**Sensitivity grid.** Value per share across 11 WACC rows and 9 terminal-growth columns. The saffron line is where value equals the current price; the box is the base case.

![Sensitivity heatmap](assets/sensitivity_heatmap.png)

**Football field.** Ranges from each method side by side, with the current price as a dashed line.

![Football field](assets/football_field.png)

**Reverse DCF.** How much constant revenue growth each share price needs. At ₹520 the market asks for 11.1% a year, a bit below the model's own 12.4%.

![Reverse DCF curve](assets/reverse_dcf.png)

**One-page tear sheet.** Bridge, grid and football field together, from `indiadcf tearsheet`.

![Tear sheet](assets/tear_sheet.png)

## How it works

**Free cash flow to the firm.** For each forecast year $t$:

$$\text{FCFF}_t = \text{EBIT}_t (1 - \tau) + \text{D\&A}_t - \text{Capex}_t - \Delta\text{NWC}_t$$

with $\text{Revenue}_t = \text{Revenue}_{t-1}(1 + g_t)$, $\text{EBIT}_t = m_t \cdot \text{Revenue}_t$, D&A and capex as a share of revenue, and $\Delta\text{NWC}_t$ as a share of the change in revenue. $\tau$ defaults to 25.17%, which is the section 115BAA rate: 22% base, plus 10% surcharge, plus 4% cess.

**Discount rate.** CAPM for equity and a target-weight WACC:

$$k_e = r_f + \beta \cdot \text{ERP}, \qquad \text{WACC} = (1 - w_d)\,k_e + w_d\,k_d(1 - \tau)$$

The example uses $r_f = 7.0\%$, ERP $= 6.0\%$ and $\beta = 1.0$. These are assumptions you should replace with your own view, not data.

**Discounting.** Year-end puts cash at $t = 1, 2, \dots, N$. The mid-year convention (on by default) puts it at $t - 0.5$, so every factor is $(1+\text{WACC})^{0.5}$ larger.

**Terminal value.** Two options:

$$TV_{\text{Gordon}} = \frac{\text{FCFF}_{N+1}}{\text{WACC} - g}, \qquad TV_{\text{exit}} = \text{EV/EBITDA} \times \text{EBITDA}_N$$

$\text{FCFF}_{N+1}$ comes from a normalised year in which revenue grows at $g$, the margin stays at year $N$, and capex and working capital are recomputed at that slower growth. Simply scaling year $N$ by $(1+g)$ would keep the heavier reinvestment of a 10% growth year forever. If $g \ge \text{WACC}$ the code raises a `ValueError`, because the perpetuity has no finite value.

With mid-year discounting the Gordon value is discounted from $N - 0.5$ (its cash also arrives mid-year), while the exit value is discounted from $N$ (a multiple is a price paid at year end). Each method reports the other's implied number: the Gordon run tells you its implied exit multiple (7.9x here), and the exit run tells you its implied perpetual growth (5.9% at 9x).

**Bridge.**

$$\text{EV} = \sum_{t=1}^{N} \frac{\text{FCFF}_t}{(1+\text{WACC})^{t}} + \frac{TV}{(1+\text{WACC})^{N}}, \qquad \text{Equity} = \text{EV} - (\text{Debt} - \text{Cash}) - \text{Minority interest}$$

(year-end form shown; the code uses the mid-year periods above when that switch is on). Value per share is equity divided by shares outstanding. Money is in crore and shares are in crore, so the answer is in rupees.

**Terminal value share.** In the example 77% of EV comes from the terminal value. That is normal for a DCF and it is the main reason to look at the sensitivity grid before trusting any single number.

**Reverse DCF.** Fix value per share at the market price and solve for one input with `scipy.optimize.brentq`:
the constant revenue growth $g^*$ such that $V(g^*) = P$, or the terminal EBIT margin $m^*$ (reached by a straight-line ramp from the year-1 margin) such that $V(m^*) = P$. Everything else stays at its input value.

**Peers.** Median and inter-quartile EV/EBITDA and P/E from the peer table, applied to year-1 EBITDA and net income. Net income is $(\text{EBIT}_1 - k_d \cdot \text{Debt})(1-\tau)$.

**Limits, honestly.**
- One discount rate for every year. No changing capital structure, no explicit country risk premium split.
- Tax is charged on EBIT even when it is negative; there are no loss carry-forwards or MAT credits.
- Capex, D&A and working capital are fixed ratios. Real companies are lumpier.
- The peer P/E leg ignores interest income on cash and the minority share of profit.
- The sensitivity grid always uses Gordon growth, since growth is the input it flexes.
- A DCF is only as good as its inputs. The tool makes the assumptions visible; it does not make them right.

## Project layout

```text
india-dcf-valuation/
├── src/indiadcf/
│   ├── inputs.py        # DCFInputs / WACCInputs dataclasses, YAML loader
│   ├── wacc.py          # CAPM, after-tax cost of debt, WACC
│   ├── dcf.py           # FCFF forecast, terminal value, run_dcf, value_bridge
│   ├── reverse.py       # implied growth and implied terminal margin (brentq)
│   ├── sensitivity.py   # WACC x g grid
│   ├── scenarios.py     # bear / base / bull overrides
│   ├── peers.py         # EV/EBITDA and P/E cross-check
│   ├── report.py        # markdown + PNG tear sheet, football field ranges
│   ├── plotting.py      # shared dark theme and chart functions
│   ├── animation.py     # the hero GIF
│   ├── fmt.py           # Indian digit grouping (1,23,45,678)
│   └── cli.py           # `indiadcf value | reverse | grid | tearsheet`
├── examples/
│   ├── inputs/example_co.yaml
│   ├── quickstart.py
│   └── make_readme_assets.py
├── scripts/
│   ├── make_sample_data.py
│   └── fetch_data.py
├── data/sample/peers.csv
├── assets/              # README images and GIF
└── tests/
```

## Data

Nothing here is real market data.

- `examples/inputs/example_co.yaml` describes "Example Co (illustrative)", a company I made up. The numbers are chosen to look like a mid-cap Indian manufacturer, but they do not belong to any listed company.
- `data/sample/peers.csv` holds six simulated peers, "Peer A" to "Peer F", created by `python scripts/make_sample_data.py` with a fixed seed. The file says so in its header.

To value a real company, run this on your own machine:

```bash
pip install yfinance
python scripts/fetch_data.py TCS.NS --peers INFY.NS WIPRO.NS HCLTECH.NS
```

It prints price, share count, cash and debt in crore as a YAML snippet and writes `data/real/peers.csv` (git-ignored). Revenue, margins, capex, working capital and the WACC block still come from your own reading of the annual report. Check everything Yahoo returns against the filings.

## Tests

```bash
pip install -e ".[dev]"
pytest -q
```

32 tests check the maths against closed forms and hand calculations:
Gordon growth against a brute-force 5,000-year sum, CAPM and WACC by hand, a flat cash flow against the annuity formula, the mid-year factor ($\sqrt{1+r}$ ratio),
reverse DCF round trips (value at the solved growth or margin equals the price within 1e-6), a monotonic sensitivity grid (higher WACC always lowers value),
`ValueError` when $g \ge$ WACC, bridge arithmetic, Gordon and exit-multiple values agreeing at the implied multiple, scenario ordering, the peer leg by hand, input validation and the CLI.

## Disclaimer

This is an educational project. It is not investment advice, a research report or a recommendation to buy or sell anything. The example company and peers are invented. Do your own work before you put money anywhere.

---

Built by Neelakanta Adimulam · [neelakanta.in](https://neelakanta.in) · [LinkedIn](https://www.linkedin.com/in/neelakanta-adimulam)
