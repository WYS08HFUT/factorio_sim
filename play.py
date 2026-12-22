"""Deploy on a disposable copy of the verified baseline. No reset or crafting."""

import hashlib, json, shutil, time
from pathlib import Path
from experiment_paths import RESULT, output
from capture import server, home, lua, state
from layout import plan

PLACE = """
local a=storage.agent_characters[1] local s=a.surface local inv=a.get_main_inventory()
local parts=helpers.json_to_table('PLAN')
local built={}
for i,p in ipairs(parts) do
  p.force=a.force
  if not s.can_place_entity(p) then error("blocked "..i.." "..p.name) end
  if inv.remove{name=p.name,count=1}~=1 then error("missing "..p.name) end
  local e=s.create_entity(p)
  if not e then error("failed "..i) end
  if p.coal>0 then
    if inv.remove{name="coal",count=p.coal}~=p.coal then error("fuel") end
    if e.get_fuel_inventory().insert{name="coal",count=p.coal}~=p.coal then error("fuel insert") end
  end
  if p.recipe then e.set_recipe(p.recipe) end
  built[i]=e
end
"""
BUILD = PLACE + """
for _,i in ipairs({2,4}) do
  local arm=built[i]
  if arm.pickup_position.y<arm.position.y or arm.drop_position.y>arm.position.y then error("arm direction") end
end
storage.phase3=built
game.speed=10
rcon.print("ok")
"""
READ = """
local b=storage.phase3
rcon.print(helpers.table_to_json{tick=game.tick,plates=b[5].get_item_count("iron-plate"),
smelted=b[3].products_finished,ore=b[3].get_item_count("iron-ore"),status={b[1].status,b[2].status,b[3].status,b[4].status}})
"""


def advance(c, ticks, read=READ):
    start = json.loads(lua(c, read))["tick"]
    response = lua(c, f"game.ticks_to_run={ticks}")
    if response:
        raise RuntimeError(response)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        time.sleep(0.15)
        row = json.loads(lua(c, read))
        if row["tick"] == start + ticks:
            return row
    raise RuntimeError(row)


def run():
    data = json.loads(Path("instance.json").read_text())
    src = Path(".lab/baseline.zip")
    if hashlib.sha256(src.read_bytes()).hexdigest() != data["sha256"]:
        raise ValueError("baseline")
    copy = home / "saves/phase3.zip"
    shutil.copyfile(src, copy)
    parts = plan(data)
    print(parts, flush=True)
    with server(copy, simulate=True) as c:
        if any(data[k] != v for k, v in state(c).items()):
            raise ValueError("initial state")
        answer = lua(c, BUILD.replace("PLAN", json.dumps(parts)))
        if answer != "ok":
            raise RuntimeError(answer)
        rows = [json.loads(lua(c, READ))]
        for i in range(4):
            row = advance(c, data["window"] * 60)
            row["produced"] = row["smelted"] - rows[-1]["smelted"]
            row["delivered"] = row["plates"] - rows[-1]["plates"]
            print(row, flush=True)
            rows.append(row)
    passed = all(min(r["produced"], r["delivered"]) >= data["quota"] for r in rows[2:])
    report = dict(
        task=data["task"],
        seed=data["seed"],
        snapshot=data["sha256"],
        layout=parts,
        quota=data["quota"],
        window=data["window"],
        warmup_windows=1,
        measurements=rows,
        passed=passed,
    )
    output(RESULT / "phase3.json").write_text(json.dumps(report, indent=2) + "\n")
    if not passed:
        raise RuntimeError("quota missed")


if __name__ == "__main__":
    run()
