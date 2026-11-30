# Collateral Optimizer

An independently installable, offline post-trade collateral allocation model.
It lives in InventoryBallast for now but imports no InventoryBallast or
QuantMeridian modules. See the [approved spec](../../specs/0023-standalone-collateral-optimizer/spec.md)
and [retained roadmap](../../specs/0023-standalone-collateral-optimizer/roadmap.md).
The [guided demo](DEMO.md) explains the five scenarios and generated artifacts.
The [model white paper](WHITEPAPER.md) explains its objective, constraints and limits.

```bash
python -m pip install -e .
collateral-optimizer demo --output-dir ./demo-output
collateral-optimizer optimize --request ./demo-output/book.json --output ./result.json
```

All demo names, amounts, prices, rates and agreements are invented and marked
`SIM`. The eight calls and 56 lots form one reconciled dated book. Each guided
step uses a fresh immutable overlay and a real LP/MIP solve. An infeasible step
has no proposed allocation. `result.cost.savings_usd` appears only when the
current posting passes the same coverage, eligibility, issuer and reserve checks.

`allocatable_value` is the total market value in each lot available to this
snapshot, including any recorded current pledge that may be released. Amounts
on assets and calls are in native currency; FX quotes convert coverage,
liquidity and cost to USD. `annual_carry_bps` is a supplied combined funding and
opportunity-cost estimate. The reserve is a supplied local liquidity policy,
not an LCR or NSFR calculation. The target is a recommendation, not a settlement
instruction. No real market data, credentials or network connection is used.

The contract and output version are `1.0`; the distribution version is `0.1.0`.
The model currently supports LP and MIP only. Later capabilities and their
prerequisites are tracked in the roadmap rather than inferred from this demo.
