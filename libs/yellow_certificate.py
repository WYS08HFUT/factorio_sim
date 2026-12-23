"""Solver-free optimality certificate for the fixed yellow-science model."""

from collections import defaultdict
from graphlib import TopologicalSorter

from libs.yellow_model import CHECK, groups, jobs, span, validate

# One feasible resource order attaining the workload lower bound.
RESOURCE_ORDERS = {
    "mine": ("coal", "iron", "copper"),
    "kilns": (
        "fe_chem", "fe_gear", "fe_frame", "steel_frame", "fe_body",
        "cu_wire", "cu_cell", "fe_board", "cu_body", "steel_body",
    ),
    "assembly": ("gear", "engine", "wire", "board", "red", "frame", "body"),
}


def earliest_starts(j, orders):
    """Compute earliest start ticks after adding resource-order edges."""
    deps = {key: set(job.after) for key, job in j.items()}
    for group, order in orders.items():
        if len(order) != len(set(order)) or set(order) != set(groups(j)[group]):
            raise ValueError(f"Incomplete or duplicate resource order: {group}")
        for left, right in zip(order, order[1:]):
            deps[right].add(left)
    starts = {}
    for key in TopologicalSorter(deps).static_order():
        starts[key] = max(
            (starts[p] + j[p].ticks for p in deps[key]), default=0
        )
    return starts


def kiln_bound(j, mining_order):
    """Return first release + workload + minimum downstream tail."""
    early = earliest_starts(j, {"mine": mining_order})
    kiln_jobs = groups(j)["kilns"]
    tail = defaultdict(int)
    deps = {key: job.after for key, job in j.items()}
    for key in reversed(tuple(TopologicalSorter(deps).static_order())):
        for parent in deps[key]:
            tail[parent] = max(tail[parent], j[key].ticks + tail[key])
    release = min(early[key] for key in kiln_jobs)
    workload = sum(j[key].ticks for key in kiln_jobs)
    min_tail = min(tail[key] for key in kiln_jobs)
    return release, workload, min_tail


def certificate():
    """Check an optimal schedule and bound any copper-first schedule."""
    j = jobs()
    if set(groups(j)["mine"]) != {"coal", "iron", "copper"} or not all(
        "coal" in j[ore].after for ore in ("iron", "copper")
    ):
        raise ValueError("Expected coal before both ore lots on one mining resource")
    orders = {**groups(j), **RESOURCE_ORDERS}
    starts = earliest_starts(j, orders)
    validate(j, starts)
    iron = kiln_bound(j, ("coal", "iron", "copper"))
    copper = kiln_bound(j, ("coal", "copper", "iron"))
    # Coal precedes both ore lots and all three share one mining resource.
    # These are the only two mining orders, so the smaller bound is global.
    lower_bound = min(sum(iron), sum(copper))
    witness = span(j, starts)
    if witness != lower_bound:
        raise ValueError("Resource-order witness does not attain the lower bound")
    return {
        "jobs": len(j),
        "iron_first_kiln_bound": iron,
        "copper_first_kiln_bound": copper,
        "preparation_ticks": witness,
        "check_ticks": CHECK,
        "optimal_ticks": witness + CHECK,
        "copper_first_lower_bound_ticks": sum(copper) + CHECK,
        "copper_first_penalty_at_least_ticks": sum(copper) - witness,
        "starts": starts,
    }
