"""Execute each resource's planned sequence as early as actual supplies permit."""

if not __package__:
    import _bootstrap

import hashlib
import json
import shutil
import sys
from collections import Counter
from dataclasses import asdict

from fle.eval.tasks.task_definitions.lab_play import throughput_tasks as tasks

from libs.campaign import Lab, plan
from libs.capture import server, state, home, lua
from libs.dispatch import execute, RECIPE
from libs.experiment_paths import BASELINE, INSTANCE, YELLOW
from libs.yellow_schedule import jobs, solve, METHODS, CHECK


def run(method):
    YELLOW.mkdir(parents=True, exist_ok=True)
    solution = solve(method)
    print(solution, flush=True)
    j = jobs()
    data = json.loads(INSTANCE.read_text())
    src = BASELINE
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
    (YELLOW / f"{method}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(method, passed, elapsed / 60, flush=True)
    if not passed:
        raise RuntimeError("failed evaluation")


if __name__ == "__main__":
    for method in sys.argv[1:] or METHODS:
        if method not in METHODS:
            raise ValueError(method)
        run(method)
