"""Finite-capacity job-shop schedules for a fixed 24-cycle yellow order."""

from collections import defaultdict
from itertools import combinations
from time import perf_counter

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

# Re-export the existing model API for callers of yellow_schedule.
from libs.yellow_model import (
    CHECK,
    METHODS,
    Job,
    critical_bounds,
    groups,
    jobs,
    span,
    validate,
    workload_bound,
)


def greedy(j):
    # Non-delay list scheduling, longest ready operation first.
    starts = {}
    free = defaultdict(int)
    while len(starts) < len(j):
        candidates = []
        for k, v in j.items():
            if k in starts or not all(p in starts for p in v.after):
                continue
            t = max([free[v.group]] + [starts[p] + j[p].ticks for p in v.after])
            candidates.append((t, -v.ticks, k))
        t, _, k = min(candidates)
        starts[k] = t
        free[j[k].group] = t + j[k].ticks
    return starts


def milp(j, horizon):
    solver = pywraplp.Solver.CreateSolver("SCIP")
    solver.SetNumThreads(1)
    solver.SetTimeLimit(30000)
    solver.SetSolverSpecificParametersAsString("randomization/randomseedshift = 42")
    early = critical_bounds(j)
    x = {k: solver.NumVar(early[k], horizon - v.ticks, k) for k, v in j.items()}
    end = solver.NumVar(workload_bound(j), horizon, "end")
    for k, v in j.items():
        solver.Add(end >= x[k] + v.ticks)
        for p in v.after:
            solver.Add(x[k] >= x[p] + j[p].ticks)
    for keys in groups(j).values():
        solver.Add(end >= min(early[k] for k in keys) + sum(j[k].ticks for k in keys))
        for a, b in combinations(keys, 2):
            z = solver.BoolVar(a + "_before_" + b)
            solver.Add(x[b] >= x[a] + j[a].ticks - horizon * (1 - z))
            solver.Add(x[a] >= x[b] + j[b].ticks - horizon * z)
    solver.Minimize(end)
    status = solver.Solve()
    if status not in (solver.OPTIMAL, solver.FEASIBLE):
        raise RuntimeError(status)
    return (
        {k: round(v.solution_value()) for k, v in x.items()},
        "OPTIMAL" if status == solver.OPTIMAL else "FEASIBLE",
        solver.Objective().BestBound(),
    )


def cp_sat(j, horizon):
    model = cp_model.CpModel()
    early = critical_bounds(j)
    x = {k: model.new_int_var(early[k], horizon - v.ticks, k) for k, v in j.items()}
    end = model.new_int_var(workload_bound(j), horizon, "end")
    for k, v in j.items():
        model.add(end >= x[k] + v.ticks)
        for p in v.after:
            model.add(x[k] >= x[p] + j[p].ticks)
    for keys in groups(j).values():
        model.add_no_overlap(
            [model.new_fixed_size_interval_var(x[k], j[k].ticks, k) for k in keys]
        )
    model.minimize(end)
    s = cp_model.CpSolver()
    s.parameters.num_search_workers = 1
    s.parameters.random_seed = 42
    s.parameters.max_time_in_seconds = 30
    status = s.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(status)
    return (
        {k: s.value(v) for k, v in x.items()},
        s.status_name(status),
        s.best_objective_bound,
    )


def solve(method):
    start = perf_counter()
    j = jobs()
    x = greedy(j)
    status, bound = "HEURISTIC", None
    if method != "greedy":
        x, status, bound = {"milp": milp, "cp_sat": cp_sat}[method](j, span(j, x))
    elapsed = perf_counter() - start
    validate(j, x)
    return dict(
        method=method,
        solve_seconds=elapsed,
        status=status,
        starts=x,
        predicted_ticks=span(j, x) + CHECK,
        bound_ticks=None if bound is None else round(bound) + CHECK,
    )
