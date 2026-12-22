if not __package__:
    import _bootstrap

import hashlib
import json
import shutil

from fle.eval.tasks.task_definitions.lab_play.throughput_tasks import (
    automation_science_pack_throughput as task,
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
    for x, y in [(-5, 73), (-5, 65), (-2, 59), (4, 59), (10, 59), (16, 59), (20, 61)]:
        tile("medium-electric-pole", x, y)
    for x in [-53, -49, 20, 24, 28]:
        put("burner-mining-drill", x + 1, 71, N, 20)
        put("stone-furnace", x + 1, 69, N, 12)
        tile("burner-inserter", x, 67, S, 8)
    line(-53, 66, -45, 66, E)
    line(-44, 66, -44, 64, N)
    line(-44, 63, 12, 63, E)
    line(28, 66, 19, 66, W)
    line(18, 66, 18, 64, N)
    line(18, 63, 17, 63, W)
    tile("assembling-machine-2", 18, 60, recipe="iron-gear-wheel")
    for x in [17, 18]:
        tile("inserter", x, 62, S)
    tile("inserter", 18, 58, S)
    line(18, 57, 0, 57, W)
    for x in [0, 6, 12]:
        tile("assembling-machine-2", x, 60, recipe="automation-science-pack")
        tile("inserter", x, 58, N)
        tile("inserter", x, 62, S)
        tile("inserter", x + 2, 60, W)
        tile("wooden-chest", x + 3, 60)
    return parts


READ = """
local row={tick=game.tick,made=0,stored=0,details={}}
for _,e in ipairs(storage.science) do
 if e.name=='wooden-chest' then row.stored=row.stored+e.get_item_count('automation-science-pack')
 elseif e.type=='assembling-machine' or e.type=='furnace' then
 table.insert(row.details,{e.position.x,e.products_finished,e.status})
 if e.get_recipe() and e.get_recipe().name=='automation-science-pack' then row.made=row.made+e.products_finished end
 end end rcon.print(helpers.table_to_json(row))
"""


def run():
    data = json.loads(INSTANCE.read_text())
    src = BASELINE
    if hashlib.sha256(src.read_bytes()).hexdigest() != data["sha256"]:
        raise ValueError("baseline")
    p = home / "saves/science.zip"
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
    output(RESULT / "science.json").write_text(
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
