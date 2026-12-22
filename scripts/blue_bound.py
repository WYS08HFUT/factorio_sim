"""Optimistic four-minute bound for fixed recipes, without equipment crafting."""

if not __package__:
    import _bootstrap

import json
from math import ceil

from libs.experiment_paths import INSTANCE, RESULT


def requirements(batches, seconds=240):
    # One batch yields 2 packs. Use inventory pipes, ignore all transport,
    # smelting, chemistry, startup delays, and electrical constraints.
    cycles = {
        "chemical-science-pack": (batches, 24),
        "engine-unit": (2 * batches, 10),
        "advanced-circuit": (3 * batches, 6),
        "iron-gear-wheel": (2 * batches, 0.5),
        "electronic-circuit": (6 * batches, 0.5),
        "copper-cable": (15 * batches, 0.5),
    }
    return {k: ceil(n / int(seconds * 0.75 / t)) for k, (n, t) in cycles.items()}


if __name__ == "__main__":
    report = json.loads((RESULT / "blue.json").read_text())
    stock = json.loads(INSTANCE.read_text())["inventory"]["assembling-machine-2"]
    target = ceil(3 * report["quota"] / 2)
    duration = (3 + report["warmup_windows"]) * report["window"]
    needed = requirements(target, duration)
    limit = max(
        n for n in range(target + 1) if sum(requirements(n, duration).values()) <= stock
    )
    print(needed)
    print(
        f"Target {target*2} packs requires >= {sum(needed.values())} fixed assemblers. With {stock} machines: <= {limit*2} packs."
    )
