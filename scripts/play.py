"""Deploy on a disposable copy of the verified baseline. No reset or crafting."""

if not __package__:
    import _bootstrap

import hashlib
import json
import shutil

from libs.capture import server, home, lua, state
from libs.deployment import PLACE, advance
from libs.experiment_paths import BASELINE, INSTANCE, RESULT, output
from libs.layout import plan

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


def run():
    data = json.loads(INSTANCE.read_text())
    src = BASELINE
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
            row = advance(c, data["window"] * 60, READ)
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
