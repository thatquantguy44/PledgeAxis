"""Offline CLI for a local snapshot solve or guided synthetic demo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from collateral_optimizer.demo import (
    SCENARIOS, SCENARIO_DESCRIPTIONS, apply_demo_scenario, build_demo_book,
)
from collateral_optimizer.domain import Snapshot
from collateral_optimizer.engine import optimize


def _write_json(path: Path, value: object) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="collateral-optimizer")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("optimize", help="solve a versioned JSON snapshot")
    one.add_argument("--request", type=Path, required=True)
    one.add_argument("--output", type=Path, required=True)
    demo = sub.add_parser("demo", help="run five deterministic, offline SIM scenarios")
    demo.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "optimize":
        snapshot = Snapshot.model_validate_json(args.request.read_text())
        result = optimize(snapshot)
        _write_json(args.output, result)
        print(f"{result.status}: verified={result.verified} input={result.input_hash[:12]}")
        return 0 if result.status == "optimal" and result.verified else 2

    base = build_demo_book()
    _write_json(args.output_dir / "book.json", base)
    print("SIM · invented collateral book · recommendations only")
    print(f"Book {base.book_id}: {len(base.assets)} lots, {len(base.calls)} calls")
    print(f"Costs and savings: USD over {base.horizon_days} days")
    summary = []
    baseline_cost = None
    failed = False
    for scenario_id in SCENARIOS:
        snapshot = apply_demo_scenario(base, scenario_id)
        result = optimize(snapshot)
        _write_json(args.output_dir / f"{scenario_id}.request.json", snapshot)
        _write_json(args.output_dir / f"{scenario_id}.result.json", result)
        cost = f"${result.cost.total_usd:,.0f}" if result.cost else "—"
        savings = (f"${result.cost.savings_usd:,.0f}"
                   if result.cost and result.cost.savings_usd is not None else "—")
        if scenario_id == "baseline" and result.cost:
            baseline_cost = result.cost.total_usd
        delta = (round(result.cost.total_usd - baseline_cost, 6)
                 if result.cost and baseline_cost is not None else None)
        delta_label = f"${delta:+,.0f}" if delta is not None else "—"
        if delta is not None and abs(delta) < 0.5:
            delta_label = "$0"
        summary.append({"scenario_id": scenario_id,
                        "description": SCENARIO_DESCRIPTIONS[scenario_id],
                        "status": result.status,
                        "verified": result.verified, "input_hash": result.input_hash,
                        "parent_hash": result.parent_hash,
                        "cost_usd": result.cost.total_usd if result.cost else None,
                        "cost_delta_vs_baseline_usd": delta,
                        "call_shortfall_usd": result.diagnostics.call_shortfall_usd,
                        "binding_constraints": result.diagnostics.binding_constraints})
        print(f"{scenario_id:20} {result.status:11} verified={str(result.verified):5} "
              f"cost={cost:>12} savings={savings:>12} "
              f"Δcost={delta_label:>12} "
              f"shortfall={sum(result.diagnostics.call_shortfall_usd.values()):,.0f}")
        print(f"  {SCENARIO_DESCRIPTIONS[scenario_id]}")
        if scenario_id != "infeasible_stress" and not result.verified:
            failed = True
        if scenario_id == "infeasible_stress" and result.status != "infeasible":
            failed = True
    _write_json(args.output_dir / "demo-summary.json",
                {"source": "SIM", "book_id": base.book_id,
                 "horizon_days": base.horizon_days, "cost_currency": "USD",
                 "baseline_hash": base.canonical_hash(), "scenarios": summary})
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
