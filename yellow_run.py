"""Execute each resource's planned sequence as early as actual supplies permit."""

import hashlib, json, math, shutil, sys
from collections import Counter
from pathlib import Path
from experiment_paths import YELLOW
from dataclasses import asdict
from campaign import Lab, oil, plan, special, server, state, home, lua, tasks
from yellow_schedule import jobs, groups, solve, METHODS, CHECK, validate

RECIPE = "utility-science-pack"
OUT = YELLOW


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


def run(method):
    OUT.mkdir(parents=True, exist_ok=True)
    solution = solve(method)
    print(solution, flush=True)
    j = jobs()
    data = json.loads(Path("instance.json").read_text())
    src = Path(".lab/baseline.zip")
    if hashlib.sha256(src.read_bytes()).hexdigest() != data["sha256"]:
        raise ValueError("baseline")
    save = home / f"saves/yellow-{method}.zip"
    shutil.copyfile(src, save)
    task = tasks.utility_science_pack_throughput
    if (task.quota, task.holdout_wait_period) != (16, 60):
        raise ValueError("unexpected task")
    with server(save, simulate=True) as c:
        if any(data[k] != v for k, v in state(c).items()):
            raise ValueError("state mismatch")
        lab = Lab(c)
        raw, work = plan(lab, RECIPE, 24)
        totals = Counter()
        for v in j.values():
            if v.group != "grid":
                totals[v.recipe] += v.qty
        if totals != raw + work + Counter(coal=2000):
            raise ValueError("recipe mismatch")
        trace = execute(lab, j, solution["starts"])
        rows = lab.finish(RECIPE, 3, 8)
        native = int(
            lua(
                c,
                "local a=storage.agent_characters[1] rcon.print(a.force.get_item_production_statistics(a.surface).get_input_count('utility-science-pack'))",
            )
        )
        if native != rows[-1]["made"]:
            raise ValueError("production counter")
    passed = all(
        min(r["stored_delta"], r["made_delta"]) >= task.quota for r in rows[2:]
    )
    elapsed = rows[-1]["tick"] - data["tick"]
    report = dict(
        **solution,
        seed=data["seed"],
        snapshot=data["sha256"],
        initial_tick=data["tick"],
        task=task.task_key,
        quota=task.quota,
        window=60,
        warmup_windows=1,
        model={k: asdict(v) for k, v in j.items()},
        actual=trace,
        setup_ticks=elapsed - CHECK,
        makespan_ticks=elapsed,
        measurements=rows,
        native=native,
        passed=passed,
        stages=lab.events,
    )
    (OUT / f"{method}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(method, passed, elapsed / 60, flush=True)
    if not passed:
        raise RuntimeError("failed evaluation")


if __name__ == "__main__":
    for method in sys.argv[1:] or METHODS:
        if method not in METHODS:
            raise ValueError(method)
        run(method)
