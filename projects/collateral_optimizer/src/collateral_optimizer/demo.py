"""Deterministic, reconciled synthetic collateral desk book and named overlays."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from collateral_optimizer.domain import (
    Agreement, AssetLot, ClassRule, CurrentPledge, FxQuote, MarginCall, Snapshot,
)

AS_OF = datetime(2026, 10, 15, 10, 0, tzinfo=timezone.utc)
OBSERVED = AS_OF - timedelta(minutes=5)


def _rules(kind: str) -> tuple[ClassRule, ...]:
    haircuts = {"CASH": 0, "SOVEREIGN": 0.02, "AGENCY": 0.05,
                "IG": 0.08, "EQUITY": 0.18, "GOLD": 0.15}
    if kind == "CCP":
        haircuts = {k: v for k, v in haircuts.items()
                    if k in {"CASH", "SOVEREIGN", "AGENCY", "IG"}}
    if kind == "REPO":
        haircuts = {k: v for k, v in haircuts.items()
                    if k in {"CASH", "SOVEREIGN", "IG"}}
    return tuple(ClassRule(asset_class=name, haircut=haircut)
                 for name, haircut in haircuts.items())


def build_demo_book() -> Snapshot:
    """Create 56 invented lots and eight calls from one consistent dated book."""
    fx = (FxQuote(currency="USD", usd_per_unit=1, observed_at=OBSERVED),
          FxQuote(currency="EUR", usd_per_unit=1.09, observed_at=OBSERVED),
          FxQuote(currency="GBP", usd_per_unit=1.31, observed_at=OBSERVED))
    # Amounts are native currency, in dollars/euros/pounds, never in millions.
    call_definitions = (
        ("US-CSA-1", "CSA-US", "US", "USD", "IM", 68e6),
        ("US-CSA-2", "CSA-US", "US", "USD", "VM", 55e6),
        ("US-CCP-1", "CCP-US", "US", "USD", "CCP", 72e6),
        ("US-REPO-1", "REPO-US", "US", "USD", "REPO", 46e6),
        ("EU-CSA-1", "CSA-EU", "EU", "EUR", "IM", 42e6),
        ("EU-CCP-1", "CCP-EU", "EU", "EUR", "CCP", 39e6),
        ("UK-CSA-1", "CSA-UK", "UK", "GBP", "VM", 51e6),
        ("UK-REPO-1", "REPO-UK", "UK", "GBP", "REPO", 36e6),
    )
    agreements = []
    for agreement_id, entity, kind in (
        ("CSA-US", "US", "CSA"), ("CCP-US", "US", "CCP"),
        ("REPO-US", "US", "REPO"), ("CSA-EU", "EU", "CSA"),
        ("CCP-EU", "EU", "CCP"), ("CSA-UK", "UK", "CSA"),
        ("REPO-UK", "UK", "REPO"),
    ):
        agreements.append(Agreement(agreement_id=agreement_id, legal_entity=entity,
                                    effective_from=AS_OF-timedelta(days=30),
                                    allowed_custodians=(f"SIM-CUST-{entity}", "SIM-TRIPARTY"),
                                    cross_currency_allowed=False,
                                    maximum_issuer_fraction=0.70,
                                    classes=_rules(kind)))
    calls = tuple(MarginCall(call_id=call_id, agreement_id=agreement_id,
                             legal_entity=entity, currency=currency,
                             margin_type=margin_type, counterparty=f"SIM-CP-{i+1:02d}",
                             required_value=amount, deadline_minutes=180,
                             observed_at=OBSERVED)
                  for i, (call_id, agreement_id, entity, currency, margin_type, amount)
                  in enumerate(call_definitions))

    assets: list[AssetLot] = []
    current: list[CurrentPledge] = []
    for index, call in enumerate(calls):
        # Two distinct, relatively expensive current holdings satisfy each call at
        # 105% haircut-adjusted coverage; no made-up savings are stored.
        agreement = next(a for a in agreements if a.agreement_id == call.agreement_id)
        for leg, asset_class, fraction, carry, credit in (
            ("A", "IG", 0.55, 128, 0.15),
            ("B", "SOVEREIGN", 0.50, 82, 0.90),
        ):
            asset_id = f"SIM-HELD-{index+1:02d}-{leg}"
            haircut = next(r.haircut for r in agreement.classes if r.asset_class == asset_class)
            assets.append(AssetLot(asset_id=asset_id, asset_class=asset_class,
                                   issuer=f"SIM-ISSUER-HELD-{index+1:02d}-{leg}",
                                   legal_entity=call.legal_entity,
                                   custodian=f"SIM-CUST-{call.legal_entity}",
                                   currency=call.currency, allocatable_value=95e6,
                                   annual_carry_bps=carry, liquidity_credit=credit,
                                   settlement_minutes=90, variable_move_bps=0.4,
                                   observed_at=OBSERVED))
            current.append(CurrentPledge(asset_id=asset_id, call_id=call.call_id,
                                         market_value=call.required_value * fraction / (1-haircut)))

    classes = ("CASH", "SOVEREIGN", "AGENCY", "IG", "EQUITY", "GOLD")
    carry = {"CASH": 39, "SOVEREIGN": 25, "AGENCY": 42,
             "IG": 55, "EQUITY": 90, "GOLD": 72}
    credit = {"CASH": 1, "SOVEREIGN": 0.90, "AGENCY": 0.65,
              "IG": 0.15, "EQUITY": 0, "GOLD": 0}
    lead = {"CASH": 10, "SOVEREIGN": 30, "AGENCY": 60,
            "IG": 75, "EQUITY": 120, "GOLD": 150}
    currencies = {"US": "USD", "EU": "EUR", "UK": "GBP"}
    for index in range(40):
        entity = ("US", "EU", "UK")[index % 3]
        # Vary class independently of entity so each desk has a genuine mix.
        asset_class = classes[(index // 3) % len(classes)]
        assets.append(AssetLot(
            asset_id=f"SIM-FREE-{index+1:02d}", asset_class=asset_class,
            issuer=f"SIM-ISSUER-FREE-{index+1:02d}", legal_entity=entity,
            custodian=f"SIM-CUST-{entity}" if index % 4 else "SIM-TRIPARTY",
            currency=currencies[entity], allocatable_value=(48 + 6*(index % 5))*1e6,
            annual_carry_bps=carry[asset_class] + index % 7,
            liquidity_credit=credit[asset_class], settlement_minutes=lead[asset_class],
            minimum_lot_value=5e6 if index % 7 == 0 else 0,
            fixed_activation_fee_usd=750 if index % 5 == 0 else 0,
            variable_move_bps=0.6, observed_at=OBSERVED))
    return Snapshot(book_id="SIM-COLL-20261015", source="SIM", as_of=AS_OF,
                    horizon_days=30, max_input_age_minutes=60,
                    minimum_liquidity_reserve_usd=550e6, fx=fx, assets=tuple(assets),
                    calls=calls, agreements=tuple(agreements),
                    current_pledges=tuple(current))


SCENARIOS = ("baseline", "margin_spike", "liquidity_scarcity",
             "cutoff_and_fees", "infeasible_stress")
SCENARIO_DESCRIPTIONS = {
    "baseline": "Reallocate a feasible but expensive current posting across the same eight calls.",
    "margin_spike": "A US CCP call rises 35%; the old posting no longer covers it.",
    "liquidity_scarcity": "A higher treasury reserve binds and preserves more liquid assets.",
    "cutoff_and_fees": "Calls are due in 25 minutes and activation fees rise; slower lots cannot be added.",
    "infeasible_stress": "An extreme US CCP call exceeds eligible capacity; show the shortfall only.",
}


def apply_demo_scenario(base: Snapshot, scenario_id: str) -> Snapshot:
    """Return a validated overlay; the caller's base Snapshot stays unchanged."""
    if scenario_id not in SCENARIOS:
        raise ValueError(f"unknown demo scenario: {scenario_id}")
    if scenario_id == "baseline":
        return base
    data = base.model_dump(mode="python")
    data["scenario_id"] = scenario_id
    data["parent_hash"] = base.canonical_hash()
    if scenario_id == "margin_spike":
        data["calls"] = tuple(c.model_copy(update={"required_value": c.required_value * 1.35})
                              if c.call_id == "US-CCP-1" else c for c in base.calls)
    elif scenario_id == "liquidity_scarcity":
        initial_credit = sum(a.allocatable_value
                             * next(q.usd_per_unit for q in base.fx if q.currency == a.currency)
                             * a.liquidity_credit for a in base.assets)
        data["minimum_liquidity_reserve_usd"] = initial_credit * 0.84
    elif scenario_id == "cutoff_and_fees":
        data["calls"] = tuple(c.model_copy(update={"deadline_minutes": 25}) for c in base.calls)
        data["assets"] = tuple(a.model_copy(update={"fixed_activation_fee_usd": 2400})
                               if a.fixed_activation_fee_usd > 0 else a for a in base.assets)
    elif scenario_id == "infeasible_stress":
        data["calls"] = tuple(c.model_copy(update={"required_value": 2500e6})
                              if c.call_id == "US-CCP-1" else c for c in base.calls)
        data["agreements"] = tuple(a.model_copy(update={
            "classes": tuple(r.model_copy(update={"haircut": 0.20})
                             if r.asset_class == "IG" else r for r in a.classes)})
                                   for a in base.agreements)
    return Snapshot.model_validate(data)
