"""Independent domain-level verification; does not read compiled solver rows."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from collateral_optimizer.domain import Snapshot


@dataclass(frozen=True)
class Assessment:
    errors: tuple[str, ...]
    covered_usd: dict[str, float]
    residual_liquidity_usd: float
    carry_usd: float
    variable_move_usd: float
    fixed_activation_usd: float
    binding_constraints: tuple[str, ...]

    @property
    def total_cost_usd(self) -> float:
        return self.carry_usd + self.variable_move_usd + self.fixed_activation_usd


def assess(snapshot: Snapshot, target: dict[tuple[str, str], float]) -> Assessment:
    assets = {asset.asset_id: asset for asset in snapshot.assets}
    calls = {call.call_id: call for call in snapshot.calls}
    agreements = {agreement.agreement_id: agreement for agreement in snapshot.agreements}
    fx = {quote.currency: quote.usd_per_unit for quote in snapshot.fx}
    current = {(p.asset_id, p.call_id): p.market_value for p in snapshot.current_pledges}
    errors: list[str] = []
    binding: list[str] = []
    coverage = {call.call_id: 0.0 for call in snapshot.calls}
    issuer_coverage: dict[tuple[str, str], float] = {}
    used = {asset.asset_id: 0.0 for asset in snapshot.assets}
    carry = variable_move = fixed = 0.0

    for (asset_id, call_id), value in sorted(target.items()):
        if asset_id not in assets or call_id not in calls:
            errors.append(f"unknown route:{asset_id}:{call_id}")
            continue
        asset, call = assets[asset_id], calls[call_id]
        if not isfinite(value):
            errors.append(f"nonfinite allocation:{asset_id}:{call_id}")
            continue
        if value < -1e-6:
            errors.append(f"negative allocation:{asset_id}:{call_id}")
            continue
        if value <= 1e-6:
            continue
        agreement = agreements[call.agreement_id]
        rule = next((r for r in agreement.classes if r.asset_class == asset.asset_class), None)
        if rule is None or asset.issuer in agreement.denied_issuers:
            errors.append(f"ineligible class or issuer:{asset_id}:{call_id}")
        if asset.legal_entity != call.legal_entity:
            errors.append(f"wrong legal entity:{asset_id}:{call_id}")
        if asset.custodian not in agreement.allowed_custodians:
            errors.append(f"wrong custodian:{asset_id}:{call_id}")
        if asset.currency != call.currency and not agreement.cross_currency_allowed:
            errors.append(f"cross-currency denied:{asset_id}:{call_id}")
        previous = current.get((asset_id, call_id), 0.0)
        if asset.settlement_minutes > call.deadline_minutes and value > previous + 1e-5:
            errors.append(f"delivery cutoff:{asset_id}:{call_id}")
        if asset.minimum_lot_value > 0 and value < asset.minimum_lot_value - 1e-5:
            errors.append(f"below minimum lot:{asset_id}:{call_id}")
        used[asset_id] += value
        if rule is not None:
            contribution = value * fx[asset.currency] * (1 - rule.haircut)
            coverage[call_id] += contribution
            issuer_coverage[(call_id, asset.issuer)] = (
                issuer_coverage.get((call_id, asset.issuer), 0) + contribution)
        carry += value * fx[asset.currency] * asset.annual_carry_bps / 10000 * (
            snapshot.horizon_days / 365)
        if previous == 0:
            fixed += asset.fixed_activation_fee_usd

    for asset_id, asset in assets.items():
        if used[asset_id] > asset.allocatable_value + max(1e-5, asset.allocatable_value * 1e-8):
            errors.append(f"capacity:{asset_id}")
        elif abs(used[asset_id] - asset.allocatable_value) <= max(
            1e-5, asset.allocatable_value * 1e-8):
            binding.append(f"supply:{asset_id}")
    for call_id, call in calls.items():
        required = call.required_value * fx[call.currency]
        tolerance = max(1e-5, required * 1e-8)
        if coverage[call_id] < required - tolerance:
            errors.append(f"undercovered:{call_id}")
        elif abs(coverage[call_id] - required) <= tolerance:
            binding.append(f"coverage:{call_id}")
        cap = agreements[call.agreement_id].maximum_issuer_fraction * required
        for (covered_call, issuer), amount in issuer_coverage.items():
            if covered_call == call_id and amount > cap + tolerance:
                errors.append(f"issuer cap:{call_id}:{issuer}")
            elif covered_call == call_id and abs(amount - cap) <= tolerance:
                binding.append(f"issuer:{call_id}:{issuer}")

    residual = sum((asset.allocatable_value - used[asset.asset_id])
                   * fx[asset.currency] * asset.liquidity_credit for asset in snapshot.assets)
    if residual < snapshot.minimum_liquidity_reserve_usd - max(
        1e-5, snapshot.minimum_liquidity_reserve_usd * 1e-8):
        errors.append("liquidity reserve")
    elif abs(residual - snapshot.minimum_liquidity_reserve_usd) <= max(
        1e-5, snapshot.minimum_liquidity_reserve_usd * 1e-8):
        binding.append("reserve:liquidity")

    for pair in set(target) | set(current):
        asset_id, _ = pair
        if asset_id not in assets:
            continue
        if not isfinite(target.get(pair, 0.0)):
            continue
        asset = assets[asset_id]
        variable_move += abs(target.get(pair, 0.0) - current.get(pair, 0.0)) * (
            fx[asset.currency] * asset.variable_move_bps / 10000)
    return Assessment(tuple(errors), coverage, residual, carry, variable_move, fixed,
                      tuple(sorted(set(binding))))
