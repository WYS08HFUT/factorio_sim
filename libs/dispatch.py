"""Execute a scheduled batch plan against the game clock."""

import math

from libs.campaign import oil, special
from libs.yellow_schedule import groups, validate

RECIPE = "utility-science-pack"


def operation(lab, job):
    if job.group == "grid":
        lab.power(True)
        oil(lab, "yellow")
    elif job.group == "mine":
        yield from lab.mine_steps(job.recipe, job.qty)
    elif job.group == "kilns":
        yield from lab.smelt_steps(job.recipe, job.qty)
    else:
        yield from lab.batch_steps(job.recipe, job.qty, special.get(job.recipe))


def execute(lab, j, x):
    # Real durations may differ. Preserve the job shop resource order, remove slack.
    validate(j, x)
    deps = {k: set(v.after) for k, v in j.items()}
    for keys in groups(j).values():
        seq = sorted(keys, key=x.get)
        for a, b in zip(seq, seq[1:]):
            deps[b].add(a)
    active = {}
    done = set()
    trace = {}
    while len(done) < len(j):
        for k in sorted(j, key=x.get):
            if k not in trace and deps[k] <= done:
                trace[k] = {"start": lab.tick - lab.start}
                active[k] = (lab.tick, operation(lab, j[k]))
        if not active:
            raise RuntimeError("deadlock")
        due = min(t for t, _ in active.values())
        if due > lab.tick:
            lab.wait_ticks(due - lab.tick)
            if lab.tick != due:
                raise RuntimeError("tick rounding")
        for k, (t, op) in list(active.items()):
            if t != due:
                continue
            delay = next(op, None)
            if delay is None:
                done.add(k)
                del active[k]
                trace[k]["end"] = lab.tick - lab.start
            else:
                active[k] = (t + math.ceil(delay * 60), op)
    return trace
