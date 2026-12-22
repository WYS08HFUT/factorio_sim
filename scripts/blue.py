if not __package__:
    import _bootstrap

import hashlib
import json
import shutil

from fle.eval.tasks.task_definitions.lab_play.throughput_tasks import (
    chemical_science_pack_throughput as task,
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
    tile("wooden-chest", -5, 78)
    tile("burner-inserter", -6, 78, E, 4)

    def pipe(x, y, u, v):
        for i in range(abs(u - x) + abs(v - y) + 1):
            tile("pipe", x + i * ((u > x) - (u < x)), y + i * ((v > y) - (v < y)))

    def arm(x, y, d):
        tile("inserter", x, y, d)

    def machine(x, y, r):
        tile("assembling-machine-2", x, y, recipe=r)

    # Oil to gas, water from the northern lake.
    tile("pumpjack", 17, 40)
    pipe(18, 38, 2, 38)
    pipe(2, 39, 2, 42)
    tile("oil-refinery", 3, 45, S, recipe="basic-oil-processing")
    pipe(1, 48, 1, 50)
    pipe(0, 50, 0, 50)
    pipe(2, 50, 6, 50)
    pipe(6, 51, 6, 53)
    tile("offshore-pump", -15, 21, N)
    pipe(-15, 22, -15, 52)
    pipe(-14, 52, 4, 52)
    tile("pipe", 4, 53)
    tile("pipe-to-ground", 0, 51, N)
    tile("pipe-to-ground", 0, 53, S)
    tile("chemical-plant", 1, 55, recipe="plastic-bar")
    tile("chemical-plant", 5, 55, recipe="sulfur")
    tile("wooden-chest", -2, 55)
    arm(-1, 55, W)
    arm(1, 57, N)
    arm(5, 57, N)
    # Direct smelting and two separate iron feeds.
    for x in [-51, -49, 15, 18, 21, 24]:
        put("burner-mining-drill", x + 1, 71, N, 19)
        put("stone-furnace", x + 1, 69, N, 10)
        tile("burner-inserter", x, 67, S, 6)
    line(-51, 66, -7, 66, E)
    line(-6, 66, -6, 59, N)
    line(21, 66, 1, 66, W)
    line(24, 66, 24, 60, N)
    line(24, 59, 16, 59, W)
    for y in [59, 63]:
        machine(-3, y, "copper-cable")
        arm(-5, y, W)
        arm(-1, y, W)
    machine(1, 63, "electronic-circuit")
    arm(1, 65, S)
    arm(1, 61, S)
    machine(1, 59, "advanced-circuit")
    arm(3, 59, W)
    machine(13, 59, "iron-gear-wheel")
    arm(15, 59, E)
    arm(11, 60, E)
    put("stone-furnace", 10, 64, N, 10)
    arm(9, 65, S)
    arm(9, 62, S)
    machine(9, 60, "engine-unit")
    tile("wooden-chest", 9, 57)
    arm(9, 58, N)
    arm(7, 60, E)
    machine(5, 59, "chemical-science-pack")
    arm(5, 61, N)
    tile("wooden-chest", 5, 62)
    for x, y in [
        (-5, 73),
        (-5, 65),
        (-5, 61),
        (-1, 61),
        (3, 61),
        (7, 62),
        (11, 62),
        (14, 61),
        (3, 65),
        (7, 65),
        (3, 57),
        (-1, 57),
        (7, 57),
        (11, 57),
        (3, 53),
        (7, 49),
        (7, 44),
        (13, 42),
        (15, 39),
    ]:
        tile("medium-electric-pole", x, y)
    return parts


# Only coal and pipes from the initial inventory may seed the supply chests.
SUPPLY = """
for _,e in ipairs(built) do
 if e.name=='wooden-chest' and (e.position.y<60 or e.position.y>75) then
  local stack=e.position.y>75 and {name='coal',count=65} or e.position.x<0 and {name='coal',count=60} or {name='pipe',count=60}
  if inv.remove(stack)~=stack.count or e.insert(stack)~=stack.count then error('supply') end
 end
end
"""

READ = """
local row={tick=game.tick,made=0,stored=0,details={}}
for _,e in ipairs(storage.science) do
 if e.name=='wooden-chest' then row.stored=row.stored+e.get_item_count('chemical-science-pack')
 elseif e.name=='boiler' then row.boiler_coal=e.get_fuel_inventory().get_item_count('coal')
 elseif e.type=='assembling-machine' or e.type=='furnace' then
 table.insert(row.details,{e.position.x,e.position.y,e.products_finished or 0,e.status})
 if e.get_recipe() and e.get_recipe().name=='chemical-science-pack' then row.made=row.made+2*e.products_finished end
 end end rcon.print(helpers.table_to_json(row))
"""


def run():
    data = json.loads(INSTANCE.read_text())
    src = BASELINE
    if hashlib.sha256(src.read_bytes()).hexdigest() != data["sha256"]:
        raise ValueError("baseline")
    p = home / "saves/blue.zip"
    shutil.copyfile(src, p)
    parts = layout()
    with server(p, simulate=True) as c:
        if any(data[k] != v for k, v in state(c).items()):
            raise ValueError("state")
        cmd = PLACE.replace("PLAN", json.dumps(parts, separators=(",", ":")))
        ans = lua(
            c, cmd + SUPPLY + ' storage.science=built game.speed=40 rcon.print("ok")'
        )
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
    output(RESULT / "blue.json").write_text(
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
