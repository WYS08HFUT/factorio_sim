"""Finite-capacity job-shop schedules for a fixed 24-cycle yellow order."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from math import ceil
from time import perf_counter

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

CHECK = 240 * 60
METHODS = ("greedy", "milp", "cp_sat")


@dataclass(frozen=True)
class Job:
    group: str
    recipe: str
    qty: int
    ticks: int
    after: tuple[str, ...]


def jobs():
    # Resource groups match Lab's batch handlers. Each lot releases only when
    # all machines have yielded their outputs. Times are in game ticks.
    j = {}

    def put(key, group, n, q, ticks, *deps):
        j[key] = Job(group, n, q, ticks, deps)

    # Mining estimates include the drill startup margin and chest emptying.
    put("coal", "mine", "coal", 2276, 169 * 60)
    put("iron", "mine", "iron-ore", 2354, 179 * 60, "coal")
    put("copper", "mine", "copper-ore", 3588, 267 * 60, "coal")
    # The boiler needs a chest, so the power grid waits for both ore campaigns.
    put("grid", "grid", "grid", 1, 0, "iron", "copper")

    def furnace(k, n, q, dep):
        steel = n == "steel-plate"
        ticks = ceil(q / 10) * (960 if steel else 192) + 120 * ceil(
            q / (100 if steel else 500)
        )
        put(k, "kilns", n, q, ticks, dep)

    furnace("cu_wire", "copper-plate", 2100, "copper")
    furnace("cu_body", "copper-plate", 1440, "copper")
    furnace("cu_cell", "copper-plate", 48, "copper")
    furnace("fe_board", "iron-plate", 1272, "iron")
    furnace("fe_chem", "iron-plate", 74, "iron")
    furnace("fe_gear", "iron-plate", 48, "iron")
    for k, q in [("frame", 48), ("body", 144)]:
        furnace("fe_" + k, "iron-plate", 5 * q, "iron")
        furnace("steel_" + k, "steel-plate", q, "fe_" + k)
    # Shared gas supply: keep the calibrated plastic -> sulfur order.
    put("plastic", "gas", "plastic-bar", 276, 852 * 60, "grid")
    put("sulfur", "gas", "sulfur", 65, 160 * 60, "plastic")
    put("acid", "acid", "sulfuric-acid", 26, 41 * 60, "sulfur", "fe_chem")
    put("cell", "battery", "battery", 48, 193 * 60, "acid", "cu_cell")

    def asm(k, n, q, seconds, limit, *deps):
        # 7 generic machines at speed .75. Stack limits bound each transfer.
        ticks = ceil(q / 7) * int(seconds * 80) + 60 * ceil(q / (7 * limit))
        put(k, "assembly", n, q, ticks, "grid", *deps)

    asm("wire", "copper-cable", 2100, 0.5, 100, "cu_wire")
    asm("board", "electronic-circuit", 1272, 0.5, 66, "wire", "fe_board")
    asm("red", "advanced-circuit", 96, 6, 50, "board", "plastic")
    asm("gear", "iron-gear-wheel", 24, 0.5, 50, "fe_gear")
    asm("engine", "engine-unit", 24, 10, 50, "gear", "steel_frame")
    put("motor", "motor", "electric-engine-unit", 24, 321 * 60, "engine", "board")
    put("cpu", "processors", "processing-unit", 48, 324 * 60, "red", "acid")
    asm("frame", "flying-robot-frame", 24, 20, 33, "motor", "cell")
    asm("body", "low-density-structure", 72, 15, 5, "steel_body", "cu_body", "plastic")
    return j


def groups(j):
    g = defaultdict(list)
    for k, v in j.items():
        g[v.group].append(k)
    return g


def critical_bounds(j):
    early = {}
    for k, v in j.items():
        early[k] = max((early[p] + j[p].ticks for p in v.after), default=0)
    return early


def workload_bound(j):
    # Even the first job on each resource waits for its release. The last
    # still has to finish a downstream path, regardless of the chosen order.
    early = critical_bounds(j)
    tail = defaultdict(int)
    for k in reversed(j):
        for p in j[k].after:
            tail[p] = max(tail[p], j[k].ticks + tail[k])
    return max(
        min(early[k] for k in keys)
        + sum(j[k].ticks for k in keys)
        + min(tail[k] for k in keys)
        for keys in groups(j).values()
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


def span(j, x):
    return max(x[k] + v.ticks for k, v in j.items())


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


def validate(j, x):
    if set(j) != set(x):
        raise ValueError("incomplete plan")
    for k, v in j.items():
        if x[k] < 0 or any(x[p] + j[p].ticks > x[k] for p in v.after):
            raise ValueError(k)
    for keys in groups(j).values():
        seq = sorted(keys, key=x.get)
        for a, b in zip(seq, seq[1:]):
            if x[a] + j[a].ticks > x[b]:
                raise ValueError((a, b))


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


if __name__ == "__main__":
    for method in METHODS:
        print(solve(method), flush=True)
