"""Strict, immutable point-in-time inputs and canonical result contracts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Hashable, Sequence
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class FxQuote(Record):
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    usd_per_unit: float = Field(gt=0)
    observed_at: AwareDatetime


class AssetLot(Record):
    asset_id: str = Field(min_length=1)
    asset_class: str = Field(min_length=1)
    issuer: str = Field(min_length=1)
    legal_entity: str = Field(min_length=1)
    custodian: str = Field(min_length=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    allocatable_value: float = Field(gt=0, description="Native-currency market value")
    annual_carry_bps: float = Field(ge=0)
    liquidity_credit: float = Field(ge=0, le=1)
    settlement_minutes: int = Field(ge=0)
    minimum_lot_value: float = Field(ge=0, default=0)
    fixed_activation_fee_usd: float = Field(ge=0, default=0)
    variable_move_bps: float = Field(ge=0, default=0)
    observed_at: AwareDatetime


class MarginCall(Record):
    call_id: str = Field(min_length=1)
    agreement_id: str = Field(min_length=1)
    margin_type: Literal["IM", "VM", "CCP", "REPO"]
    counterparty: str = Field(min_length=1)
    legal_entity: str = Field(min_length=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    required_value: float = Field(gt=0, description="Native-currency call amount")
    deadline_minutes: int = Field(ge=0)
    observed_at: AwareDatetime


class ClassRule(Record):
    asset_class: str = Field(min_length=1)
    haircut: float = Field(ge=0, lt=1)


class Agreement(Record):
    agreement_id: str = Field(min_length=1)
    legal_entity: str = Field(min_length=1)
    effective_from: AwareDatetime
    effective_until: AwareDatetime | None = None
    allowed_custodians: tuple[str, ...] = Field(min_length=1)
    cross_currency_allowed: bool = False
    maximum_issuer_fraction: float = Field(gt=0, le=1)
    classes: tuple[ClassRule, ...] = Field(min_length=1)
    denied_issuers: tuple[str, ...] = ()

    @model_validator(mode="after")
    def unique_classes(self) -> Agreement:
        names = [r.asset_class for r in self.classes]
        if len(names) != len(set(names)):
            raise ValueError("duplicate agreement asset class")
        if self.effective_until is not None and self.effective_until <= self.effective_from:
            raise ValueError("agreement effective interval is empty")
        return self


class CurrentPledge(Record):
    asset_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    market_value: float = Field(gt=0, description="Asset native-currency market value")


class Snapshot(Record):
    schema_version: Literal["1.0"] = "1.0"
    book_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    as_of: AwareDatetime
    horizon_days: int = Field(gt=0, le=365)
    max_input_age_minutes: int = Field(gt=0, le=525600)
    minimum_liquidity_reserve_usd: float = Field(ge=0)
    fx: tuple[FxQuote, ...] = Field(min_length=1)
    assets: tuple[AssetLot, ...] = Field(min_length=1)
    calls: tuple[MarginCall, ...] = Field(min_length=1)
    agreements: tuple[Agreement, ...] = Field(min_length=1)
    current_pledges: tuple[CurrentPledge, ...] = ()
    scenario_id: str | None = None
    parent_hash: str | None = None

    @model_validator(mode="after")
    def validate_book(self) -> Snapshot:
        def unique(values: Sequence[Hashable], label: str) -> None:
            if len(values) != len(set(values)):
                raise ValueError(f"duplicate {label}")

        unique([a.asset_id for a in self.assets], "asset_id")
        unique([c.call_id for c in self.calls], "call_id")
        unique([a.agreement_id for a in self.agreements], "agreement_id")
        unique([q.currency for q in self.fx], "FX currency")
        unique([(p.asset_id, p.call_id) for p in self.current_pledges],
               "current pledge pair")
        quotes = {q.currency: q for q in self.fx}
        if "USD" not in quotes or abs(quotes["USD"].usd_per_unit - 1) > 1e-12:
            raise ValueError("USD FX quote must equal 1")
        agreement_by_id = {a.agreement_id: a for a in self.agreements}
        asset_by_id = {a.asset_id: a for a in self.assets}
        call_by_id = {c.call_id: c for c in self.calls}
        for value in (*self.assets, *self.calls):
            if value.currency not in quotes:
                raise ValueError(f"missing FX quote for {value.currency}")
            self._check_time(value.observed_at, value.__class__.__name__)
        for quote in self.fx:
            self._check_time(quote.observed_at, f"FX {quote.currency}")
        for call in self.calls:
            agreement = agreement_by_id.get(call.agreement_id)
            if agreement is None or agreement.legal_entity != call.legal_entity:
                raise ValueError(f"missing or wrong-entity agreement for {call.call_id}")
            if not (agreement.effective_from <= self.as_of and
                    (agreement.effective_until is None or self.as_of < agreement.effective_until)):
                raise ValueError(f"agreement not effective for {call.call_id}")
        pledged: dict[str, float] = {}
        for pledge in self.current_pledges:
            if pledge.asset_id not in asset_by_id or pledge.call_id not in call_by_id:
                raise ValueError("current pledge references unknown asset or call")
            pledged[pledge.asset_id] = pledged.get(pledge.asset_id, 0) + pledge.market_value
        for asset_id, amount in pledged.items():
            if amount > asset_by_id[asset_id].allocatable_value + 1e-7:
                raise ValueError(f"current pledges exceed asset capacity: {asset_id}")
        return self

    def _check_time(self, observed: datetime, label: str) -> None:
        age = (self.as_of - observed).total_seconds() / 60
        if age < 0 or age > self.max_input_age_minutes:
            raise ValueError(f"{label} is future-dated or stale")

    def canonical_hash(self) -> str:
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True,
                             separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(payload.encode()).hexdigest()


class Allocation(Record):
    asset_id: str
    call_id: str
    asset_class: str
    currency: str
    issuer: str
    market_value: float
    haircut: float
    covered_usd: float
    carry_usd: float
    variable_move_usd: float
    activation_fee_usd: float


class Movement(Record):
    asset_id: str
    call_id: str
    previous_value: float
    target_value: float
    delta_value: float
    variable_move_usd: float


class Coverage(Record):
    call_id: str
    required_usd: float
    covered_usd: float


class Cost(Record):
    carry_usd: float
    variable_move_usd: float
    fixed_activation_usd: float
    total_usd: float
    current_cost_usd: float | None
    savings_usd: float | None


class Diagnostics(Record):
    solver_backend: Literal["scipy-highs"] = "scipy-highs"
    solver_version: str
    solver_status: str
    message: str
    variable_count: int
    row_count: int
    mip_gap: float | None = None
    lp_duals_usd_per_unit: dict[str, float] = Field(default_factory=dict)
    binding_constraints: tuple[str, ...] = ()
    call_shortfall_usd: dict[str, float] = Field(default_factory=dict)
    incumbent_violations: tuple[str, ...] = ()
    verification_errors: tuple[str, ...] = ()


class OptimizationResult(Record):
    result_version: Literal["1.0"] = "1.0"
    engine_version: str
    book_id: str
    source: str
    input_hash: str
    parent_hash: str | None
    scenario_id: str | None
    status: Literal["optimal", "infeasible", "error", "unverified"]
    verified: bool
    formulation: Literal["LP", "MIP"]
    allocations: tuple[Allocation, ...] = ()
    movements: tuple[Movement, ...] = ()
    coverage: tuple[Coverage, ...] = ()
    residual_liquidity_usd: float | None = None
    cost: Cost | None = None
    diagnostics: Diagnostics
