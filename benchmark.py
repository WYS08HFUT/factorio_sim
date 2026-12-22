"""Steady-state iron plate capacity bound for the burner production chain."""

import json
import statistics
import time
from pathlib import Path
from experiment_paths import RESULT, output
from ortools.linear_solver import pywraplp

SOLVERS = {"Greedy": None, "LP": "GLOP", "MILP": "SCIP"}


def parameters(data):
    recipe = data["recipe"]
    if [
        (v["name"], v["amount"]) for v in recipe["ingredients"] + recipe["products"]
    ] != [("iron-ore", 1), ("iron-plate", 1)]:
        raise ValueError("Expected 1:1 iron plate recipe")
    t = data["window"]
    inv = data["inventory"]
    # Average productivity including the researched mining bonus.
    rates = [
        t * data["drill_speed"] * (1 + data["bonus"]) / data["ore_time"],
        t * data["furnace_speed"] / recipe["seconds"],
    ]
    limits = [min(inv["burner-mining-drill"], len(data["iron"])), inv["stone-furnace"]]
    fuel = [t * data[key] / data["coal_j"] for key in ["drill_w", "furnace_w"]]
    return rates, limits, fuel


def solve(data, name):
    rates, limits, fuel = parameters(data)
    q = data["quota"]
    if q <= 0:
        raise ValueError("quota must be positive")
    windows = 4
    supply = sum(row[2] for row in data["iron"])
    coal = data["inventory"]["coal"]
    fail = {"status": "INFEASIBLE"}
    backend = SOLVERS[name]
    if not backend:
        # Add whole machines upstream and downstream until demand is covered.
        counts = [0, 0]
        for i in range(2):
            while counts[i] * rates[i] + 1e-9 < q:
                counts[i] += 1
                if counts[i] > limits[i]:
                    return fail
        if (
            windows * q > supply
            or windows * sum(q * f / r for f, r in zip(fuel, rates)) > coal + 1e-9
        ):
            return fail
        status = "FEASIBLE"
    else:
        s = pywraplp.Solver.CreateSolver(backend)
        if s is None:
            raise RuntimeError(backend + " unavailable")
        s.SetTimeLimit(60000)
        if backend == "SCIP":
            s.SetNumThreads(1)
            s.SetSolverSpecificParametersAsString("randomization/randomseedshift = 42")
        var = s.NumVar if name == "LP" else s.IntVar
        counts = [var(0, n, key) for n, key in zip(limits, ["drills", "furnaces"])]
        ore = s.NumVar(0, supply / windows, "ore")
        plates = s.NumVar(q, s.infinity(), "plates")
        s.Add(ore == plates)
        for flow, n, r in zip([ore, plates], counts, rates):
            s.Add(flow <= n * r)
        s.Add(
            windows * (ore * fuel[0] / rates[0] + plates * fuel[1] / rates[1]) <= coal
        )
        s.Minimize(sum(counts))
        result = s.Solve()
        if result == s.INFEASIBLE:
            return fail
        if result not in [s.OPTIMAL, s.FEASIBLE]:
            return {"status": "UNSOLVED"}
        status = "OPTIMAL" if result == s.OPTIMAL else "FEASIBLE"
        counts = [v.solution_value() for v in counts]
        if name == "MILP":
            counts = list(map(round, counts))
    capacity = min(
        *(n * r for n, r in zip(counts, rates)),
        supply / windows,
        coal / windows / sum(f / r for f, r in zip(fuel, rates))
    )
    if capacity + 1e-7 < q:
        raise ArithmeticError("invalid plan")
    return dict(
        status=status,
        drills=counts[0],
        furnaces=counts[1],
        machines=sum(counts),
        capacity_per_window=capacity,
        coal_at_quota_240s=windows * sum(q * f / r for f, r in zip(fuel, rates)),
    )


def main():
    data = json.loads(Path("instance.json").read_text())
    rows = []
    for quota in [data["quota"], 19, 32, 60, 120, 188]:
        for name in SOLVERS:
            case = dict(data, quota=quota)
            plan = solve(case, name)
            timings = []
            for _ in range(30):
                start = time.perf_counter_ns()
                repeat = solve(case, name)
                timings.append((time.perf_counter_ns() - start) / 1e6)
                if repeat != plan:
                    raise RuntimeError("non-repeatable result")
            row = dict(
                quota=quota,
                solver=name,
                median_ms=round(statistics.median(timings), 5),
                **plan
            )
            rows.append(row)
            print(row)
    output(RESULT / "benchmark.json").write_text(
        json.dumps(dict(snapshot=data["sha256"], repeats=30, rows=rows), indent=2)
        + "\n"
    )


if __name__ == "__main__":
    main()
