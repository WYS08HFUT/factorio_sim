"""Re-execute one recorded yellow schedule on a disposable copy. No game mod."""

if not __package__:
    import _bootstrap

import hashlib
import json
import shutil
import sys

from libs.campaign import Lab
from libs.capture import home, lua, server, state
from libs.dispatch import execute, RECIPE
from libs.experiment_paths import BASELINE, INSTANCE, REPLAYS, YELLOW, output
from libs.yellow_schedule import jobs, METHODS

SAMPLE = """
local row={tick=game.tick,stock=b,units={},stored=0}
row.made=f.get_item_production_statistics(s).get_input_count('utility-science-pack')
for k,e in pairs(m) do
 local t=e.type local p=e.position
 local v={e.name,p.x,p.y,e.direction,e.status}
 if t=='assembling-machine' or t=='furnace' then
   local r=e.get_recipe() v[6]=r and r.name or '' v[7]=e.products_finished v[8]=math.floor(e.crafting_progress*100)
 elseif t=='container' then
   local items={} for _,i in pairs(e.get_inventory(defines.inventory.chest).get_contents()) do items[i.name]=i.count end
   v[6]=items row.stored=row.stored+(items['utility-science-pack'] or 0)
 elseif t=='storage-tank' then v[6]=e.get_fluid_contents()
 end
 row.units[k]=v
end
"""


class RecordingLab(Lab):
    def __init__(self, c):
        super().__init__(c)
        self.frames = []
        self.step = 600

    def sample(self):
        frame = self.cmd(SAMPLE, "row")
        if frame["tick"] != self.tick:
            raise RuntimeError("sample tick")
        self.frames.append(frame)

    def wait_ticks(self, ticks):
        end = self.tick + ticks
        while self.tick < end:
            self.sample()
            super().wait_ticks(min(self.step, end - self.tick))


def record(method):
    report = json.loads((YELLOW / f"{method}.json").read_text())
    base = BASELINE
    if hashlib.sha256(base.read_bytes()).hexdigest() != report["snapshot"]:
        raise ValueError("snapshot")
    save = home / "saves/recording.zip"
    shutil.copyfile(base, save)
    with server(save, simulate=True) as c:
        original = json.loads(INSTANCE.read_text())
        if any(original[k] != v for k, v in state(c).items()):
            raise ValueError("initial state")
        l = RecordingLab(c)
        terrain = l.cmd(
            """local map={water={},resources={},status={}}
        for k,v in pairs(defines.entity_status) do map.status[tostring(v)]=k end
        local box={{-76,-10},{46,101}}
        for _,e in pairs(s.find_entities_filtered{type='resource',area=box}) do
        local n=e.name map.resources[n]=map.resources[n] or {}
        table.insert(map.resources[n],{e.position.x,e.position.y}) end
        for _,e in pairs(s.find_tiles_filtered{name='water',area=box}) do table.insert(map.water,{e.position.x,e.position.y}) end""",
            "map",
        )
        actual = execute(l, jobs(), report["starts"])
        l.step = 60
        rows = l.finish(RECIPE, 3, 8)
        l.sample()
        if actual != report["actual"] or rows != report["measurements"]:
            raise ValueError("timing or yield changed")
        by_tick = {r["tick"]: r for r in l.frames}
        for r in rows:
            if any(r[k] != by_tick[r["tick"]][k] for k in ["made", "stored"]):
                raise ValueError("native totals")
        result = dict(
            method=method,
            seed=report["seed"],
            snapshot=report["snapshot"],
            terrain=terrain,
            frames=l.frames,
            actual=actual,
            measurements=rows,
        )
        target = output(REPLAYS / f"{method}.json")
        pending = target.with_suffix(".tmp")
        pending.write_text(json.dumps(result, separators=(",", ":")))
        pending.replace(target)
        print("Verified", len(l.frames), "frames", flush=True)


if __name__ == "__main__":
    method = sys.argv[1] if len(sys.argv) > 1 else "milp"
    if method not in METHODS:
        raise ValueError(method)
    record(method)
