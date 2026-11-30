"""SciPy HiGHS adapter. Solver claims are checked again in verify.py."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import inf, isfinite

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import hstack, lil_matrix

from collateral_optimizer.formulation import Compiled


@dataclass(frozen=True)
class SolveOutcome:
    status: str
    message: str
    values: np.ndarray | None = None
    objective: float | None = None
    mip_gap: float | None = None
    lp_duals: dict[str, float] = field(default_factory=dict)


def solve(problem: Compiled, *, time_limit: float = 20) -> SolveOutcome:
    if len(problem.c) == 0:
        return SolveOutcome("infeasible", "No eligible collateral routes")
    if problem.formulation == "MIP":
        result = milp(problem.c, integrality=problem.integrality,
                      bounds=Bounds(problem.lower, problem.upper),
                      constraints=LinearConstraint(problem.matrix,
                                                   problem.row_lower, problem.row_upper),
                      options={"time_limit": time_limit, "mip_rel_gap": 1e-8})
        status = {0: "optimal", 1: "error", 2: "infeasible", 3: "error"}.get(result.status, "error")
        if status != "optimal" or result.x is None:
            return SolveOutcome(status, str(result.message))
        gap = getattr(result, "mip_gap", None)
        return SolveOutcome(status, str(result.message), np.asarray(result.x),
                            float(result.fun) + problem.objective_constant,
                            float(gap) if gap is not None else None)

    a_ub, b_ub, a_eq, b_eq, labels = _lp_rows(problem)
    result = linprog(problem.c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq,
                     bounds=list(zip(problem.lower, problem.upper)), method="highs",
                     options={"time_limit": time_limit})
    status = {0: "optimal", 1: "error", 2: "infeasible", 3: "error"}.get(result.status, "error")
    if status != "optimal" or result.x is None:
        return SolveOutcome(status, str(result.message))
    duals: dict[str, float] = {}
    # The derivative is with respect to the named row's original bound in USD or
    # native market-value units. An LP dual is local and is never emitted for MIP.
    if result.ineqlin is not None:
        for (name, direction), marginal in zip(labels, result.ineqlin.marginals):
            duals[f"{name}:{direction}"] = round(float(marginal) *
                                                  (-1 if direction == "lower" else 1), 10)
    return SolveOutcome(status, str(result.message), np.asarray(result.x),
                        float(result.fun) + problem.objective_constant,
                        lp_duals=duals)


def _lp_rows(problem: Compiled):
    inequalities = []
    inequality_bounds = []
    equalities = []
    equality_bounds = []
    labels = []
    for i, name in enumerate(problem.row_names):
        row = problem.matrix.getrow(i)
        lower, upper = problem.row_lower[i], problem.row_upper[i]
        if isfinite(lower) and isfinite(upper) and abs(lower - upper) < 1e-10:
            equalities.append(row)
            equality_bounds.append(upper)
        else:
            if isfinite(upper):
                inequalities.append(row)
                inequality_bounds.append(upper)
                labels.append((name, "upper"))
            if isfinite(lower):
                inequalities.append(-row)
                inequality_bounds.append(-lower)
                labels.append((name, "lower"))
    from scipy.sparse import vstack

    return (vstack(inequalities).tocsr() if inequalities else None,
            np.array(inequality_bounds) if inequalities else None,
            vstack(equalities).tocsr() if equalities else None,
            np.array(equality_bounds) if equalities else None, labels)


def diagnose_call_shortfall(problem: Compiled, *, time_limit: float = 20) -> dict[str, float]:
    """Minimize call coverage slack in a separate solve; never repair the main result."""
    call_rows = [(i, name.split(":", 1)[1]) for i, name in enumerate(problem.row_names)
                 if name.startswith("coverage:")]
    if not call_rows:
        return {}
    n = len(problem.c)
    extra = lil_matrix((problem.matrix.shape[0], len(call_rows)))
    for slack_index, (row_index, _) in enumerate(call_rows):
        extra[row_index, slack_index] = 1
    matrix = hstack((problem.matrix, extra.tocsr()), format="csr")
    cost = np.concatenate((np.zeros(n), np.ones(len(call_rows))))
    lower = np.concatenate((problem.lower, np.zeros(len(call_rows))))
    upper = np.concatenate((problem.upper, np.full(len(call_rows), inf)))
    integrality = np.concatenate((problem.integrality, np.zeros(len(call_rows), dtype=int)))
    if n == 0:
        # A call with no routes has an exact shortfall equal to its requirement.
        return {name: float(problem.row_lower[i]) for i, name in call_rows}
    result = milp(cost, integrality=integrality, bounds=Bounds(lower, upper),
                  constraints=LinearConstraint(matrix, problem.row_lower, problem.row_upper),
                  options={"time_limit": time_limit})
    if result.status != 0 or result.x is None:
        return {}
    return {name: round(float(result.x[n + j]), 6) for j, (_, name) in enumerate(call_rows)
            if result.x[n + j] > 1e-6}
