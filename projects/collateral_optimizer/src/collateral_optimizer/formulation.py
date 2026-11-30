"""Named sparse LP/MIP built from explicit agreement eligibility."""

from __future__ import annotations

from dataclasses import dataclass
from math import inf

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix

from collateral_optimizer.domain import Snapshot


@dataclass(frozen=True)
class Edge:
    asset_id: str
    call_id: str
    haircut: float
    fx: float
    upper: float
    current: float


@dataclass(frozen=True)
class Row:
    name: str
    coefficients: dict[int, float]
    lower: float = -inf
    upper: float = inf


@dataclass(frozen=True)
class Compiled:
    c: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    integrality: np.ndarray
    matrix: csr_matrix
    row_lower: np.ndarray
    row_upper: np.ndarray
    row_names: tuple[str, ...]
    edges: tuple[Edge, ...]
    x_index: dict[tuple[str, str], int]
    objective_constant: float

    @property
    def formulation(self) -> str:
        return "MIP" if self.integrality.any() else "LP"


def eligible_edges(snapshot: Snapshot) -> tuple[Edge, ...]:
    agreements = {a.agreement_id: a for a in snapshot.agreements}
    quotes = {q.currency: q.usd_per_unit for q in snapshot.fx}
    current = {(p.asset_id, p.call_id): p.market_value for p in snapshot.current_pledges}
    edges: list[Edge] = []
    for call in snapshot.calls:
        agreement = agreements[call.agreement_id]
        rules = {r.asset_class: r for r in agreement.classes}
        for asset in snapshot.assets:
            if asset.legal_entity != call.legal_entity:
                continue
            if asset.custodian not in agreement.allowed_custodians:
                continue
            if asset.currency != call.currency and not agreement.cross_currency_allowed:
                continue
            if asset.issuer in agreement.denied_issuers or asset.asset_class not in rules:
                continue
            existing = current.get((asset.asset_id, call.call_id), 0.0)
            upper = asset.allocatable_value
            if asset.settlement_minutes > call.deadline_minutes:
                upper = existing  # an existing pledge can stay, but cannot grow after cutoff
            if upper <= 0:
                continue
            edges.append(Edge(asset.asset_id, call.call_id,
                              rules[asset.asset_class].haircut,
                              quotes[asset.currency], upper, existing))
    return tuple(edges)


def compile_problem(snapshot: Snapshot) -> Compiled:
    assets = {a.asset_id: a for a in snapshot.assets}
    agreements = {a.agreement_id: a for a in snapshot.agreements}
    quotes = {q.currency: q.usd_per_unit for q in snapshot.fx}
    edges = eligible_edges(snapshot)
    c: list[float] = []
    lb: list[float] = []
    ub: list[float] = []
    integrality: list[int] = []
    rows: list[Row] = []
    x_index: dict[tuple[str, str], int] = {}
    by_asset: dict[str, list[tuple[int, Edge]]] = {a.asset_id: [] for a in snapshot.assets}
    by_call: dict[str, list[tuple[int, Edge]]] = {call.call_id: [] for call in snapshot.calls}

    def variable(cost: float, lower: float, upper: float, integer: int = 0) -> int:
        index = len(c)
        c.append(cost)
        lb.append(lower)
        ub.append(upper)
        integrality.append(integer)
        return index

    for edge in edges:
        asset = assets[edge.asset_id]
        pair = (edge.asset_id, edge.call_id)
        annual_cost = asset.annual_carry_bps / 10000 * snapshot.horizon_days / 365
        move_cost = asset.variable_move_bps / 10000 * edge.fx
        # A new route has |x-0|=x. Existing routes need two deviation variables.
        direct_move = move_cost if edge.current == 0 else 0
        x = variable(edge.fx * annual_cost + direct_move, 0, edge.upper)
        x_index[pair] = x
        by_asset[edge.asset_id].append((x, edge))
        by_call[edge.call_id].append((x, edge))
        if edge.current > 0 and move_cost > 0:
            increase = variable(move_cost, 0, inf)
            decrease = variable(move_cost, 0, inf)
            rows.append(Row(f"movement:{edge.asset_id}:{edge.call_id}",
                            {x: 1, increase: -1, decrease: 1},
                            edge.current, edge.current))
        if asset.minimum_lot_value > 0 or (edge.current == 0 and asset.fixed_activation_fee_usd > 0):
            fixed_cost = asset.fixed_activation_fee_usd if edge.current == 0 else 0
            active = variable(fixed_cost, 0, 1, 1)
            rows.append(Row(f"activation-max:{edge.asset_id}:{edge.call_id}",
                            {x: 1, active: -edge.upper}, upper=0))
            if asset.minimum_lot_value > 0:
                rows.append(Row(f"activation-min:{edge.asset_id}:{edge.call_id}",
                                {x: -1, active: asset.minimum_lot_value}, upper=0))

    for asset in snapshot.assets:
        rows.append(Row(f"supply:{asset.asset_id}",
                        {i: 1 for i, _ in by_asset[asset.asset_id]},
                        upper=asset.allocatable_value))

    for call in snapshot.calls:
        required_usd = call.required_value * quotes[call.currency]
        call_edges = by_call[call.call_id]
        rows.append(Row(f"coverage:{call.call_id}",
                        {i: edge.fx * (1 - edge.haircut) for i, edge in call_edges},
                        lower=required_usd))
        agreement = agreements[call.agreement_id]
        for issuer in sorted({assets[edge.asset_id].issuer for _, edge in call_edges}):
            rows.append(Row(f"issuer:{call.call_id}:{issuer}",
                            {i: edge.fx * (1 - edge.haircut)
                             for i, edge in call_edges if assets[edge.asset_id].issuer == issuer},
                            upper=required_usd * agreement.maximum_issuer_fraction))

    initial_credit = sum(a.allocatable_value * quotes[a.currency] * a.liquidity_credit
                         for a in snapshot.assets)
    edge_by_pair = {(edge.asset_id, edge.call_id): edge for edge in edges}
    rows.append(Row("reserve:liquidity",
                    {i: edge_by_pair[pair].fx * assets[pair[0]].liquidity_credit
                     for pair, i in x_index.items()},
                    upper=initial_credit - snapshot.minimum_liquidity_reserve_usd))

    # Current routes excluded by an agreement change must be released; their variable
    # movement charge is a constant. They cannot re-enter as an invalid candidate.
    edge_pairs = set(x_index)
    objective_constant = sum(
        p.market_value * quotes[assets[p.asset_id].currency]
        * assets[p.asset_id].variable_move_bps / 10000
        for p in snapshot.current_pledges if (p.asset_id, p.call_id) not in edge_pairs
    )
    rr: list[int] = []
    cc: list[int] = []
    vv: list[float] = []
    for row_number, row in enumerate(rows):
        for col, value in row.coefficients.items():
            rr.append(row_number)
            cc.append(col)
            vv.append(value)
    matrix = coo_matrix((vv, (rr, cc)), shape=(len(rows), len(c))).tocsr()
    return Compiled(np.array(c), np.array(lb), np.array(ub), np.array(integrality),
                    matrix, np.array([r.lower for r in rows]),
                    np.array([r.upper for r in rows]),
                    tuple(r.name for r in rows), edges, x_index, objective_constant)
