"""Public solve facade; only independently verified optima become recommendations."""

from __future__ import annotations

import scipy

from collateral_optimizer import __version__
from collateral_optimizer.domain import (
    Allocation, Cost, Coverage, Diagnostics, Movement, OptimizationResult, Snapshot,
)
from collateral_optimizer.formulation import compile_problem
from collateral_optimizer.solver import diagnose_call_shortfall, solve
from collateral_optimizer.verify import assess


def optimize(snapshot: Snapshot) -> OptimizationResult:
    compiled = compile_problem(snapshot)
    outcome = solve(compiled)
    current = {(p.asset_id, p.call_id): p.market_value for p in snapshot.current_pledges}
    incumbent = assess(snapshot, current)
    incumbent_errors = incumbent.errors
    base = dict(engine_version=__version__, book_id=snapshot.book_id, source=snapshot.source,
                input_hash=snapshot.canonical_hash(), parent_hash=snapshot.parent_hash,
                scenario_id=snapshot.scenario_id, formulation=compiled.formulation)
    diagnostics_base = dict(solver_version=scipy.__version__,
                            solver_status=outcome.status, message=outcome.message,
                            variable_count=len(compiled.c), row_count=len(compiled.row_names),
                            mip_gap=outcome.mip_gap, lp_duals_usd_per_unit=outcome.lp_duals,
                            incumbent_violations=incumbent_errors)
    if outcome.status != "optimal" or outcome.values is None:
        shortfall = diagnose_call_shortfall(compiled) if outcome.status == "infeasible" else {}
        return OptimizationResult(**base, status=outcome.status, verified=False,
                                  diagnostics=Diagnostics(**diagnostics_base,
                                                          call_shortfall_usd=shortfall))

    target = {(asset_id, call_id): float(outcome.values[index])
              for (asset_id, call_id), index in compiled.x_index.items()
              if outcome.values[index] > 1e-6}
    checked = assess(snapshot, target)
    errors = list(checked.errors)
    if outcome.objective is None or abs(checked.total_cost_usd - outcome.objective) > max(
        0.01, abs(checked.total_cost_usd) * 1e-6):
        errors.append("objective does not reconcile to source-domain economics")
    if errors:
        return OptimizationResult(**base, status="unverified", verified=False,
                                  diagnostics=Diagnostics(**diagnostics_base,
                                                          verification_errors=tuple(errors)))

    assets = {asset.asset_id: asset for asset in snapshot.assets}
    calls = {call.call_id: call for call in snapshot.calls}
    agreements = {agreement.agreement_id: agreement for agreement in snapshot.agreements}
    fx = {quote.currency: quote.usd_per_unit for quote in snapshot.fx}
    allocations = []
    for (asset_id, call_id), value in sorted(target.items()):
        asset, call = assets[asset_id], calls[call_id]
        rule = next(r for r in agreements[call.agreement_id].classes
                    if r.asset_class == asset.asset_class)
        previous = current.get((asset_id, call_id), 0.0)
        allocations.append(Allocation(asset_id=asset_id, call_id=call_id,
                                      asset_class=asset.asset_class, currency=asset.currency,
                                      issuer=asset.issuer,
                                      market_value=round(value, 6),
                                      haircut=rule.haircut,
                                      covered_usd=round(value * fx[asset.currency]
                                                        * (1 - rule.haircut), 6),
                                      carry_usd=round(value * fx[asset.currency]
                                                      * asset.annual_carry_bps / 10000
                                                      * snapshot.horizon_days / 365, 6),
                                      variable_move_usd=round(abs(value - previous)
                                                              * fx[asset.currency]
                                                              * asset.variable_move_bps / 10000, 6),
                                      activation_fee_usd=(asset.fixed_activation_fee_usd
                                                          if previous == 0 else 0)))
    movements = []
    for asset_id, call_id in sorted(set(target) | set(current)):
        before = current.get((asset_id, call_id), 0.0)
        after = target.get((asset_id, call_id), 0.0)
        if abs(after - before) > 1e-5:
            movements.append(Movement(asset_id=asset_id, call_id=call_id,
                                      previous_value=round(before, 6),
                                      target_value=round(after, 6),
                                      delta_value=round(after - before, 6),
                                      variable_move_usd=round(abs(after - before)
                                                              * fx[assets[asset_id].currency]
                                                              * assets[asset_id].variable_move_bps
                                                              / 10000, 6)))
    coverage = tuple(Coverage(call_id=call.call_id,
                              required_usd=round(call.required_value * fx[call.currency], 6),
                              covered_usd=round(checked.covered_usd[call.call_id], 6))
                     for call in snapshot.calls)
    current_cost = incumbent.total_cost_usd if not incumbent_errors else None
    cost = Cost(carry_usd=round(checked.carry_usd, 6),
                variable_move_usd=round(checked.variable_move_usd, 6),
                fixed_activation_usd=round(checked.fixed_activation_usd, 6),
                total_usd=round(checked.total_cost_usd, 6),
                current_cost_usd=round(current_cost, 6) if current_cost is not None else None,
                savings_usd=round(current_cost - checked.total_cost_usd, 6)
                if current_cost is not None else None)
    return OptimizationResult(**base, status="optimal", verified=True,
                              allocations=tuple(allocations), movements=tuple(movements),
                              coverage=coverage,
                              residual_liquidity_usd=round(checked.residual_liquidity_usd, 6),
                              cost=cost, diagnostics=Diagnostics(**diagnostics_base,
                                                                binding_constraints=checked.binding_constraints))
