if not __package__:
    import _bootstrap

import hashlib
import json
import shutil
import sys

from fle.eval.tasks.task_definitions.lab_play import throughput_tasks as tasks

from libs.campaign import Lab, levels, plan, oil, special
from libs.capture import home, server, state
from libs.experiment_paths import BASELINE, CAMPAIGN, INSTANCE, output


def run(level):
    label, count, cycles = levels[level]
    task = getattr(tasks, label + "_science_pack_throughput")
    recipe = label + "-science-pack"
    data = json.loads(INSTANCE.read_text())
    src = BASELINE
    if hashlib.sha256(src.read_bytes()).hexdigest() != data["sha256"]:
        raise ValueError("snapshot")
    p = home / f"saves/staged-{level}.zip"
    shutil.copyfile(src, p)
    with server(p, simulate=True) as c:
        if any(data[k] != v for k, v in state(c).items()):
            raise ValueError("state mismatch")
        l = Lab(c)
        raw, work = plan(l, recipe, count * cycles)
        print(level, raw, work, flush=True)
        l.mine("coal", raw["coal"] + (2000 if level == "yellow" else 1200))
        for n in ["stone", "iron-ore", "copper-ore"]:
            l.mine(n, raw[n])
        for n in ["stone-brick", "iron-plate", "copper-plate", "steel-plate"]:
            if work[n]:
                l.smelt(n, work[n])
        l.power(level == "yellow")
        if level != "gray":
            oil(l, level)
        for n in [
            "plastic-bar",
            "sulfur",
            "sulfuric-acid",
            "battery",
            "copper-cable",
            "electronic-circuit",
            "advanced-circuit",
            "iron-stick",
            "rail",
            "productivity-module",
            "electric-furnace",
            "iron-gear-wheel",
            "engine-unit",
            "electric-engine-unit",
            "processing-unit",
            "flying-robot-frame",
            "low-density-structure",
            "firearm-magazine",
            "piercing-rounds-magazine",
            "grenade",
            "stone-wall",
        ]:
            if work[n]:
                l.batch(n, work[n], special.get(n))
        rows = l.finish(recipe, count, cycles)
    ok = all(min(r["made_delta"], r["stored_delta"]) >= task.quota for r in rows[2:])
    report = dict(
        task=task.task_key,
        seed=data["seed"],
        snapshot=data["sha256"],
        mode="staged",
        quota=task.quota,
        setup_seconds=(rows[0]["tick"] - l.start) / 60,
        window=60,
        warmup_windows=1,
        raw=raw,
        work=work,
        stages=l.events,
        measurements=rows,
        passed=ok,
    )
    output(CAMPAIGN / f"staged-{level}.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    if not ok:
        raise RuntimeError("quota")


if __name__ == "__main__":
    run(sys.argv[1])
