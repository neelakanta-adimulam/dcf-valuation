"""The README quick-start example."""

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
