if not __package__:
    import _bootstrap

import hashlib
import json
import shutil

from fle.eval.tasks.task_definitions.lab_play.throughput_tasks import (
    logistics_science_pack_throughput as task,
)

from libs.capture import server, home, lua, state
from libs.deployment import advance, PLACE
from libs.experiment_paths import BASELINE, INSTANCE, RESULT, output

N, E, S, W = 0, 4, 8, 12


def layout():
    parts = []

    def put(name, x, y, d=N, coal=0, recipe=None):
        parts.append(dict(name=name, position=[x, y], direction=d, coal=coal))
        if recipe:
            parts[-1]["recipe"] = recipe

    def tile(name, x, y, *args, **kw):
        put(name, x + 0.5, y + 0.5, *args, **kw)

    def line(x, y, u, v, d):
        for i in range(abs(u - x) + abs(v - y) + 1):
            tile(
                "transport-belt",
                x + i * ((u > x) - (u < x)),
                y + i * ((v > y) - (v < y)),
                d,
            )

    tile("offshore-pump", -10, 78, W)
    put("boiler", -7.5, 78, N, 50)
    tile("steam-engine", -8, 74)
    tile("steam-engine", -8, 69)
    # Power backbone and local coverage on both sides of the assembly row.
    for x, y in [
        (-5, 73),
        (-5, 65),
        (2, 65),
        (9, 65),
        (15, 61),
        (19, 61),
        (23, 61),
        (27, 61),
        (31, 61),
        (25, 59),
        (25, 53),
        (25, 47),
        (24, 42),
        (15, 65),
        (19, 65),
        (23, 65),
        (27, 65),
        (31, 65),
    ]:
        tile("medium-electric-pole", x, y)
    # Two copper and eight iron smelting cells.
    for x in [-51, -49, 17, 19, 21, 23, 25, 27, 29, 32]:
        put("burner-mining-drill", x + 1, 71, N, 20)
        put("stone-furnace", x + 1, 69, N, 12)
        tile("burner-inserter", x, 67, S, 8)
    line(-51, 66, 13, 66, E)
    # Reserve three furnaces for circuit and inserter inputs.
    line(21, 66, 17, 66, W)
    line(23, 66, 24, 66, E)
    line(29, 66, 25, 66, W)
    line(32, 66, 30, 66, W)
    for x, r in zip(
        [13, 17, 21, 25, 29],
        [
            "copper-cable",
            "electronic-circuit",
            "inserter",
            "iron-gear-wheel",
            "transport-belt",
        ],
    ):
        tile("assembling-machine-2", x, 63, recipe=r)
        tile("inserter", x if x != 29 else 30, 65, S)
    for x in [15, 19, 27]:
        tile("inserter", x, 63, W)
    tile("inserter", 23, 63, E)
    tile("inserter", 24, 65, S)
    tile("inserter", 26, 65, S)
    for x in [22, 28]:
        tile("inserter", x, 61, S)
        line(x, 60, x, 45, N)
    for y in [57, 51, 45]:
        tile("assembling-machine-2", 25, y, recipe="logistic-science-pack")
        tile("inserter", 23, y, W)
        tile("inserter", 27, y, E)
        tile("inserter", 25, y - 2, S)
        tile("wooden-chest", 25, y - 3)
    return parts


READ = """
local row={tick=game.tick,made=0,stored=0,details={}}
for _,e in ipairs(storage.science) do
 if e.name=='wooden-chest' then row.stored=row.stored+e.get_item_count('logistic-science-pack')
 elseif e.type=='assembling-machine' or e.type=='furnace' then
 table.insert(row.details,{e.position.x,e.position.y,e.products_finished,e.status})
 if e.get_recipe() and e.get_recipe().name=='logistic-science-pack' then row.made=row.made+e.products_finished end
 end end rcon.print(helpers.table_to_json(row))
"""


def run():
    data = json.loads(INSTANCE.read_text())
    src = BASELINE
    if hashlib.sha256(src.read_bytes()).hexdigest() != data["sha256"]:
        raise ValueError("baseline")
    p = home / "saves/green.zip"
    shutil.copyfile(src, p)
    parts = layout()
    with server(p, simulate=True) as c:
        if any(data[k] != v for k, v in state(c).items()):
            raise ValueError("state")
        cmd = PLACE.replace("PLAN", json.dumps(parts, separators=(",", ":")))
        ans = lua(c, cmd + ' storage.science=built game.speed=40 rcon.print("ok")')
        if ans != "ok":
            raise RuntimeError(ans)
        rows = [json.loads(lua(c, READ))]
        for _ in range(4):
            row = advance(c, task.holdout_wait_period * 60, READ)
            for k in ["made", "stored"]:
                row[k + "_delta"] = row[k] - rows[-1][k]
            print(row, flush=True)
            rows.append(row)
    passed = all(
        min(r["made_delta"], r["stored_delta"]) >= task.quota for r in rows[2:]
    )
    output(RESULT / "green.json").write_text(
        json.dumps(
            dict(
                task=task.task_key,
                quota=task.quota,
                window=task.holdout_wait_period,
                warmup_windows=1,
                seed=data["seed"],
                snapshot=data["sha256"],
                layout=parts,
                measurements=rows,
                passed=passed,
            ),
            indent=2,
        )
    )
    if not passed:
        raise RuntimeError("quota")


if __name__ == "__main__":
    run()
