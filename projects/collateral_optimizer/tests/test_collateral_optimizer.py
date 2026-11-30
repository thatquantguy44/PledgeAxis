"""Behavioral checks for spec 0023's acceptance criteria."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
from pydantic import ValidationError

from collateral_optimizer.demo import apply_demo_scenario, build_demo_book
from collateral_optimizer.domain import (
    Agreement, AssetLot, ClassRule, CurrentPledge, FxQuote, MarginCall, Snapshot,
)
from collateral_optimizer.engine import optimize
from collateral_optimizer.solver import SolveOutcome
from collateral_optimizer.verify import assess

NOW = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)
OBS = NOW - timedelta(minutes=5)


def toy_book(*, haircut: float = 0, cap: float = 1,
             reserve: float = 0, fee: float = 0, lot: float = 0,
             b_settlement: int = 10, current_value: float = 100e6) -> Snapshot:
    assets = (
        AssetLot(asset_id="A", asset_class="BOND", issuer="ISSUER-A",
                 legal_entity="US", custodian="CUST", currency="USD",
                 allocatable_value=100e6, annual_carry_bps=100,
                 liquidity_credit=0, settlement_minutes=10, observed_at=OBS),
        AssetLot(asset_id="B", asset_class="CASH", issuer="ISSUER-B",
                 legal_entity="US", custodian="CUST", currency="USD",
                 allocatable_value=100e6, annual_carry_bps=20,
                 liquidity_credit=1, settlement_minutes=b_settlement,
                 fixed_activation_fee_usd=fee, minimum_lot_value=lot,
                 observed_at=OBS),
        AssetLot(asset_id="C", asset_class="CASH", issuer="ISSUER-C",
                 legal_entity="EU", custodian="CUST", currency="USD",
                 allocatable_value=100e6, annual_carry_bps=0,
                 liquidity_credit=0, settlement_minutes=10, observed_at=OBS),
    )
    call = MarginCall(call_id="CALL", agreement_id="CSA", margin_type="IM",
                      counterparty="SIM-CP", legal_entity="US", currency="USD",
                      required_value=100e6, deadline_minutes=30, observed_at=OBS)
    agreement = Agreement(agreement_id="CSA", legal_entity="US",
                          effective_from=NOW-timedelta(days=1),
                          allowed_custodians=("CUST",), maximum_issuer_fraction=cap,
                          classes=(ClassRule(asset_class="BOND", haircut=0),
                                   ClassRule(asset_class="CASH", haircut=haircut)))
    return Snapshot(book_id="TOY", source="SIM", as_of=NOW, horizon_days=30,
                    max_input_age_minutes=60,
                    minimum_liquidity_reserve_usd=reserve,
                    fx=(FxQuote(currency="USD", usd_per_unit=1, observed_at=OBS),),
                    assets=assets, calls=(call,), agreements=(agreement,),
                    current_pledges=(CurrentPledge(asset_id="A", call_id="CALL",
                                                   market_value=current_value),))


class CollateralOptimizerTests(unittest.TestCase):
    def test_ac001_portability(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, PYTHONPATH=str(project / "src"))
            proc = subprocess.run(
                [sys.executable, "-c",
                 "import collateral_optimizer,sys; "
                 "assert 'inventory_optimizer' not in sys.modules; "
                 "print(collateral_optimizer.__version__)"],
                cwd=directory, env=env, capture_output=True, text=True, check=True)
            self.assertEqual(proc.stdout.strip(), "0.1.0")

    def test_ac002_invalid_snapshots(self):
        valid = toy_book().model_dump(mode="python")
        cases = []
        duplicate = dict(valid, assets=(valid["assets"][0], valid["assets"][0]))
        cases.append(duplicate)
        overpledged = dict(valid, current_pledges=(CurrentPledge(asset_id="A", call_id="CALL",
                                                                  market_value=101e6),))
        cases.append(overpledged)
        stale = dict(valid, fx=(FxQuote(currency="USD", usd_per_unit=1,
                                       observed_at=NOW-timedelta(days=2)),))
        cases.append(stale)
        wrong_fx = dict(valid, fx=(FxQuote(currency="USD", usd_per_unit=1.01,
                                          observed_at=OBS),))
        cases.append(wrong_fx)
        cases.append(dict(valid, agreements=()))
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValidationError):
                Snapshot.model_validate(case)

    def test_ac003_hard_constraints(self):
        haircut = optimize(toy_book(haircut=0.2))
        self.assertTrue(haircut.verified)
        amounts = {a.asset_id: a.market_value for a in haircut.allocations}
        self.assertAlmostEqual(amounts["B"], 100e6, delta=1)
        self.assertAlmostEqual(amounts["A"], 20e6, delta=1)

        issuer = optimize(toy_book(cap=0.6))
        self.assertTrue(issuer.verified)
        self.assertAlmostEqual({a.asset_id: a.covered_usd for a in issuer.allocations}["B"],
                               60e6, delta=1)
        self.assertIsNone(issuer.cost.savings_usd)  # current posting breaches issuer cap

        reserved = optimize(toy_book(reserve=100e6))
        self.assertTrue(reserved.verified)
        self.assertEqual({a.asset_id for a in reserved.allocations}, {"A"})
        cutoff = optimize(toy_book(b_settlement=60))
        self.assertEqual({a.asset_id for a in cutoff.allocations}, {"A"})
        self.assertNotIn("C", {a.asset_id for a in haircut.allocations})

        # The EUR lot is cheaper, but only an explicit agreement permission can
        # make it cover a USD call; its nominal amount then uses the dated FX.
        base = toy_book()
        data = base.model_dump(mode="python")
        data["assets"] = tuple(a.model_copy(update={"legal_entity": "US", "currency": "EUR"})
                               if a.asset_id == "C" else a for a in base.assets)
        data["fx"] = base.fx + (FxQuote(currency="EUR", usd_per_unit=1.1, observed_at=OBS),)
        denied = optimize(Snapshot.model_validate(data))
        self.assertNotIn("C", {a.asset_id for a in denied.allocations})
        data["agreements"] = (base.agreements[0].model_copy(
            update={"cross_currency_allowed": True}),)
        allowed = optimize(Snapshot.model_validate(data))
        self.assertEqual({a.asset_id for a in allowed.allocations}, {"C"})
        self.assertAlmostEqual(allowed.allocations[0].market_value, 100e6 / 1.1, delta=1)

    def test_ac004_lp_mip_costs(self):
        lp = optimize(toy_book())
        self.assertEqual((lp.status, lp.formulation), ("optimal", "LP"))
        self.assertEqual({a.asset_id for a in lp.allocations}, {"B"})
        self.assertAlmostEqual(lp.cost.total_usd, 100e6 * 20 / 10000 * 30 / 365,
                               delta=0.01)
        mip = optimize(toy_book(fee=100000))
        self.assertEqual((mip.status, mip.formulation), ("optimal", "MIP"))
        self.assertEqual({a.asset_id for a in mip.allocations}, {"A"})
        too_large_lot = optimize(toy_book(cap=0.5, lot=60e6))
        self.assertEqual(too_large_lot.status, "infeasible")
        self.assertFalse(too_large_lot.allocations)

    def test_ac005_independent_verifier(self):
        snap = toy_book()
        altered = assess(snap, {("B", "CALL"): 90e6})
        self.assertIn("undercovered:CALL", altered.errors)
        self.assertIn("nonfinite allocation:B:CALL",
                      assess(snap, {("B", "CALL"): float("nan")}).errors)
        with patch("collateral_optimizer.engine.solve", return_value=SolveOutcome(
            "optimal", "tampered", values=np.array([100e6, 0]),
            objective=0)):
            result = optimize(snap)
        self.assertEqual(result.status, "unverified")
        self.assertFalse(result.allocations)

    def test_ac006_incumbent_and_duals(self):
        result = optimize(toy_book())
        self.assertIsNotNone(result.cost.current_cost_usd)
        self.assertGreater(result.cost.savings_usd, 0)
        self.assertIn("coverage:CALL:lower", result.diagnostics.lp_duals_usd_per_unit)
        underposted = optimize(toy_book(current_value=50e6))
        self.assertTrue(underposted.verified)
        self.assertIsNone(underposted.cost.savings_usd)
        self.assertIn("undercovered:CALL", underposted.diagnostics.incumbent_violations)
        mip = optimize(toy_book(fee=100000))
        self.assertFalse(mip.diagnostics.lp_duals_usd_per_unit)

    def test_ac007_immutable_stress(self):
        base = build_demo_book()
        baseline_hash = base.canonical_hash()
        scenario = apply_demo_scenario(base, "infeasible_stress")
        self.assertEqual(base.canonical_hash(), baseline_hash)
        self.assertEqual(scenario.parent_hash, baseline_hash)
        result = optimize(scenario)
        self.assertEqual(result.status, "infeasible")
        self.assertFalse(result.allocations)
        self.assertGreater(sum(result.diagnostics.call_shortfall_usd.values()), 0)

    def test_ac008_demo_repeatability(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            env = dict(os.environ, PYTHONPATH=str(project / "src"))
            outputs = []
            for directory in (first, second):
                proc = subprocess.run([sys.executable, "-m", "collateral_optimizer.cli",
                                       "demo", "--output-dir", directory], cwd=project,
                                      env=env, capture_output=True, text=True, check=True)
                self.assertIn("SIM", proc.stdout)
                outputs.append({p.name: p.read_bytes() for p in Path(directory).iterdir()})
            self.assertEqual(outputs[0], outputs[1])
            book = json.loads(outputs[0]["book.json"])
            self.assertEqual((book["source"], len(book["assets"]), len(book["calls"])),
                             ("SIM", 56, 8))
            base = json.loads(outputs[0]["baseline.result.json"])
            scarce = json.loads(outputs[0]["liquidity_scarcity.result.json"])
            self.assertTrue(base["verified"])
            self.assertGreater(scarce["cost"]["total_usd"], base["cost"]["total_usd"])
            self.assertTrue(scarce["verified"])
            self.assertIn("reserve:liquidity", scarce["diagnostics"]["binding_constraints"])
            self.assertAlmostEqual(sum(a["carry_usd"] for a in base["allocations"]),
                                   base["cost"]["carry_usd"], delta=0.01)
            self.assertAlmostEqual(sum(m["variable_move_usd"] for m in base["movements"]),
                                   base["cost"]["variable_move_usd"], delta=0.01)
            self.assertAlmostEqual(sum(a["activation_fee_usd"] for a in base["allocations"]),
                                   base["cost"]["fixed_activation_usd"], delta=0.01)
            summary = json.loads(outputs[0]["demo-summary.json"])
            self.assertEqual(summary["baseline_hash"], base["input_hash"])
            self.assertAlmostEqual(
                summary["scenarios"][2]["cost_delta_vs_baseline_usd"],
                scarce["cost"]["total_usd"] - base["cost"]["total_usd"], delta=1e-5)


if __name__ == "__main__":
    unittest.main()
