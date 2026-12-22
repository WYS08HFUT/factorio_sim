"""Single-line CP-SAT site selection with shortest-path belt routing."""

from collections import Counter, deque
from math import floor

from ortools.sat.python import cp_model

N, E, S, W = 0, 4, 8, 12
steps = {(0, -1): N, (1, 0): E, (0, 1): S, (-1, 0): W}
drill = "burner-mining-drill"
arm = "burner-inserter"
belt = "transport-belt"
oven = "stone-furnace"
box = "wooden-chest"


def footprint(x, y):
    return {(x + i, y + j) for i in range(2) for j in range(2)}


def route(start, end, blocked, limit):
    queue = deque([[start]])
    seen = {start}
    if start in blocked:
        return None
    while queue:
        path = queue.popleft()
        x, y = path[-1]
        if (x, y) == end:
            return path
        if len(path) >= limit:
            continue
        for dx, dy in steps:
            p = x + dx, y + dy
            if p not in seen and p not in blocked:
                seen.add(p)
                queue.append(path + [p])


def candidate(x, y, u, v, blocked, limit):
    # Coordinates denote tile indices. Both arms pick up from the south.
    parts = [
        (drill, x, y, N, 16),
        (arm, u, v + 2, S, 8),
        (oven, u, v, N, 10),
        (arm, u, v - 1, S, 8),
        (box, u, v - 2, N, 0),
    ]
    occupied = set(blocked)
    for name, a, b, _, _ in parts:
        cells = footprint(a, b) if name in (drill, oven) else {(a, b)}
        if occupied & cells:
            return None
        occupied.update(cells)
    path = route((x, y - 1), (u, v + 3), occupied, limit)
    if not path:
        return None
    for (a, b), (c, d) in zip(path, path[1:] + [(u, v + 2)]):
        parts.append((belt, a, b, steps[c - a, d - b], 0))
    result = []
    for name, a, b, d, coal in parts:
        offset = 1 if name in (drill, oven) else 0.5
        result.append(
            dict(name=name, position=[a + offset, b + offset], direction=d, coal=coal)
        )
    return result


def plan(data, blocked=()):
    ore = {(floor(x), floor(y)) for x, y, n in data["iron"] if n >= 100}
    inv = data["inventory"]
    if (
        inv["coal"] < 42
        or inv[arm] < 2
        or min(inv[k] for k in [box, oven, drill, belt]) < 1
    ):
        raise ValueError("insufficient inventory")
    # Enumerate compact workcells on the northern edge to avoid covering ore.
    choices = []
    for x, y in sorted(ore):
        if not footprint(x, y) <= ore or (x, y - 1) in ore:
            continue
        for dx in (0, -2, 2):
            for distance in (6, 7, 8):
                parts = candidate(
                    x, y, x + dx, y - distance, blocked, min(inv[belt], 10)
                )
                if parts:
                    choices.append((abs(x) + abs(y), parts))
    if not choices:
        raise ValueError("no routable site")
    model = cp_model.CpModel()
    selected = [model.new_bool_var(str(i)) for i in range(len(choices))]
    model.add_exactly_one(selected)
    for item in [drill, oven, arm, box, belt]:
        model.add(
            sum(
                z * Counter(p["name"] for p in parts)[item]
                for z, (_, parts) in zip(selected, choices)
            )
            <= inv[item]
        )
    model.minimize(
        sum(
            z * (1000 * len(parts) + dist)
            for z, (dist, parts) in zip(selected, choices)
        )
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    if solver.solve(model) != cp_model.OPTIMAL:
        raise ValueError("no feasible layout")
    return next(parts for z, (_, parts) in zip(selected, choices) if solver.value(z))
