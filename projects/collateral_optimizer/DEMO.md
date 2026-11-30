# Guided offline demo

Run `collateral-optimizer demo --output-dir ./demo-output` from the installed
nested project. The CLI creates `book.json`, one versioned request and result per
scenario, and `demo-summary.json`. To reproduce an individual solve, run:

```bash
collateral-optimizer optimize \
  --request ./demo-output/liquidity_scarcity.request.json \
  --output ./liquidity-result.json
```

The book is an invented, timestamped 15 October 2026 snapshot of three legal
entities, 56 lots, eight IM/VM/CCP/repo calls and seven agreements. It uses USD,
EUR and GBP, varied asset classes, agreement haircuts, issuer limits, custody,
delivery times, movement fees and a supplied liquidity reserve. The current
pledges are valid and deliberately expensive in the baseline. Every amount,
identifier, spread and FX quote is synthetic (`SIM`); no market or client data
is embedded. The 30-day costs are modeled USD cash costs, not realized savings.

| Step | Change to the same book | What the result demonstrates |
| --- | --- | --- |
| `baseline` | No change. | A verified lower-cost target, itemized moves, coverage and a valid current-versus-target comparison. |
| `margin_spike` | One US CCP call rises 35%. | More collateral is required; the old posting is undercovered, so savings are omitted. |
| `liquidity_scarcity` | Treasury raises the supplied reserve to 84% of the book's initial liquidity credit. | The reserve binds and the model chooses a more costly mix to protect liquidity. |
| `cutoff_and_fees` | Calls are due in 25 minutes; selected activation fees rise. | Slow new deliveries are excluded while existing postings may stay. The target costs more than the baseline. |
| `infeasible_stress` | A US CCP call jumps to an extreme $2.5 billion and IG haircuts rise. | There is no compliant target; the output contains only a separate call-shortfall diagnostic. |

For a walk-through, open each `.request.json` beside its `.result.json`. Check
`parent_hash` against the baseline hash to see the immutable overlay, then
compare `allocations`, `movements`, `coverage`, `residual_liquidity_usd`, and
the three cost components. A result is actionable as a **recommendation** only
when `status` is `optimal` and `verified` is true. The generated summary records
the 30-day USD cost difference from baseline. Its `savings_usd` is present only
when the scenario's current pledges independently pass the same hard checks.

The demo makes no settlement instruction, LCR/NSFR determination, pre-trade IM
estimate, or forecast. Those capabilities and their data gates are in the
[roadmap](../../specs/0023-standalone-collateral-optimizer/roadmap.md).
