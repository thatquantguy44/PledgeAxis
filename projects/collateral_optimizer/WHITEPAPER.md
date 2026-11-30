# Collateral allocation model: mechanics, theory and application

## Decision

Given one dated collateral book, choose the market value `x[a,c]` of asset lot
`a` to leave pledged to margin call `c`. `x` is denominated in the lot's native
currency. The result is a proposed post-state. The model does not move assets.

The cost is an incremental, horizon-specific estimate in USD:

```text
minimize
  sum[a,c] x[a,c] * FX[a] * carry_bps[a] / 10,000 * horizon_days / 365
  + sum[a,c] |x[a,c] - current[a,c]| * FX[a] * move_bps[a] / 10,000
  + sum[new routes a,c] activation_fee_usd[a] * active[a,c]
```

`carry_bps` is a supplied funding and opportunity-cost estimate. The movement
term charges both additions and releases. Fixed fees attach to newly active
asset/call routes. The optimizer uses continuous variables for allocation and
movement. A fee or minimum movement lot introduces a binary `active` variable
with `minimum_lot * active <= x <= route_capacity * active`. This selects an LP
when the book has no discrete terms and a MIP otherwise. SciPy HiGHS solves
both; the result records formulation, status, version, dimensions and MIP gap.

## Hard constraints

The model creates a route only when the asset and call share a legal entity,
the effective agreement permits the asset class, issuer, custodian and currency,
and the asset has capacity. New delivery must meet the call deadline. A current
pledge already at the destination can stay after the deadline, but cannot grow.

For each call, the USD value after FX and the agreement haircut must cover the
call's USD required value:

```text
sum[a] x[a,c] * FX[a] * (1 - haircut[a,c]) >= required[c] * FX[c]
```

For each lot, total pledged native value is at most `allocatable_value[a]`.
Issuer caps are measured per call against haircut-adjusted covered value. A
supplied local liquidity policy retains at least `minimum_liquidity_reserve_usd`:

```text
sum[a] (allocatable_value[a] - sum[c] x[a,c])
       * FX[a] * liquidity_credit[a] >= reserve_usd
```

This reserve is a policy input, not an LCR or NSFR calculation. The snapshot
does not contain bank-wide liquidity flows or stable-funding components needed
to calculate those ratios. An initial-margin call is an input, not an IM model
output. Settlement timing is one deadline check, not a multi-period custody
simulation.

## Verification and interpretation

Before publishing a recommendation, a second implementation reconstructs
eligibility, coverage, capacity, issuer limits, cutoff, liquidity and every
cost component from the source-domain objects. It does not trust the solver's
compiled matrix or objective. If either check fails, the candidate is hidden.
The same checker tests current pledges before reporting a savings comparison.
An infeasible main solve returns no target; a separate elastic solve can report
the minimum aggregate per-call coverage shortfall under the other hard rules.

LP duals are local objective sensitivity to named row bounds in the row's unit.
They are absent for MIP because a discrete optimum has no equivalent marginal
price. Neither duals nor a modeled carry estimate are executable market quotes.
The snapshot hash, parent hash, source, as-of time, schema and engine versions
allow an operator to reproduce a calculation.

## Application and limits

The [guided demo](DEMO.md) runs one invented `SIM` book through baseline,
margin, liquidity, cutoff and infeasible conditions. It shows why a cheaper
asset can be rejected by an agreement or delivery deadline, why preserving
liquidity can raise cost, and why an undercovered current posting is not a
valid savings baseline. The model is suitable as an offline decision component
for a later QuantMeridian Collateral service. Authoritative holdings, locks,
prices, agreements, legal authority, settlement state and approval workflow
must be integrated before any live recommendation is acted on. The
[roadmap](../../specs/0023-standalone-collateral-optimizer/roadmap.md) records
pre-trade IM, compression, regulation, stochastic planning and integration.
