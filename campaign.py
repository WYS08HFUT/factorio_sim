"""Staged lab production. RCON is a stock-conserving logistics layer during setup only."""

import hashlib, json, math, shutil, sys, time
from collections import Counter
from pathlib import Path
from experiment_paths import CAMPAIGN, output
from capture import home, server, state, lua
from fle.eval.tasks.task_definitions.lab_play import throughput_tasks as tasks

levels = {
    "gray": ("military", 2, 18),
    "blue": ("chemical", 5, 7),
    "purple": ("production", 3, 8),
    "yellow": ("utility", 3, 8),
}
N, E, S, W = 0, 4, 8, 12
PREFIX = """
local a=storage.agent_characters[1] local s=a.surface local f=a.force
local b=storage.bank local m=storage.cells
local function take(n,q) if q<0 or (b[n] or 0)<q then error('short '..n..' '..(b[n] or 0)..' need '..q) end b[n]=b[n]-q end
local function add(n,q) b[n]=(b[n] or 0)+q end
local function put(inv,n,q) if q>0 then take(n,q) if inv.insert{name=n,count=q}~=q then error('full '..n..' '..q) end end end
local function empty(inv) if inv then for _,v in pairs(inv.get_contents()) do add(v.name,inv.remove(v)) end end end
local function build(k,n,x,y,d)
 local p={name=n,position={x,y},force=f,direction=d}
 if m[k] or not s.can_place_entity(p) then error('blocked '..k..' '..x..' '..y) end
 take(n,1) local e=s.create_entity(p) m[k]=e return e
end
local function scrap(k)
 local e=m[k] empty(e.get_fuel_inventory())
 if e.type=='container' then empty(e.get_inventory(defines.inventory.chest)) end
 add(e.name,1) e.destroy() m[k]=nil
end
"""


class Lab:
    def __init__(self, c):
        self.c = c
        self.events = []
        self.start = self.tick = int(lua(c, "rcon.print(game.tick)"))
        self.cmd(
            """storage.cells={} storage.bank={} local inv=a.get_main_inventory()
    for _,v in pairs(inv.get_contents()) do storage.bank[v.name]=inv.remove(v) end game.speed=1000"""
        )

    def cmd(self, code, result="true"):
        raw = lua(
            self.c,
            PREFIX + code + " rcon.print(helpers.table_to_json({v=" + result + "}))",
        )
        if not raw or not raw.startswith("{"):
            raise RuntimeError(raw)
        return json.loads(raw)["v"]

    def wait(self, seconds):
        self.wait_ticks(math.ceil(seconds * 60))

    def wait_ticks(self, ticks):
        self.tick += ticks
        ans = lua(self.c, "game.ticks_to_run=" + str(ticks))
        if ans:
            raise RuntimeError(ans)
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            time.sleep(0.04)
            if int(lua(self.c, "rcon.print(game.tick)")) == self.tick:
                return
        raise TimeoutError(self.tick)

    def stock(self):
        return self.cmd("", "b")

    def log(self, name):
        print(self.tick, name, flush=True)
        self.events.append(dict(tick=self.tick, stage=name, stock=self.stock()))

    def mine(self, n, qty):
        for delay in self.mine_steps(n, qty):
            self.wait(delay)

    def mine_steps(self, n, qty):
        if qty <= 0:
            return
        x, y = {
            "coal": (18, 0),
            "stone": (-68, 0),
            "copper-ore": (-68, 74),
            "iron-ore": (18, 74),
        }[n]
        self.cmd(
            f"""for i=0,9 do local x={x}+6*(i%4) local y={y}+6*math.floor(i/4)
    build('c'..i,'wooden-chest',x+.5,y+.5,0)
    for j,p in ipairs({{{{1,2,0}},{{-1,1,4}},{{0,-1,8}},{{2,0,12}}}}) do
    local d=build('d'..i..j,'burner-mining-drill',x+p[1],y+p[2],p[3])
    if math.floor(d.drop_position.x)~=x or math.floor(d.drop_position.y)~=y then error('drop') end end end"""
        )
        left = qty
        while left > 0:
            t = min(170, math.ceil(left / 14) + 6)
            self.cmd(
                f"""for i=0,9 do for j=1,4 do local fuel=m['d'..i..j].get_fuel_inventory() put(fuel,'coal',math.max(0,{math.ceil(t*.0375)+1}-fuel.get_item_count('coal'))) end end"""
            )
            yield (t)
            got = self.cmd(
                """local total=0 for i=0,9 do local v=m['c'..i].get_inventory(defines.inventory.chest) total=total+v.get_item_count('"""
                + n
                + """') empty(v) end""",
                "total",
            )
            if not got:
                raise RuntimeError(n)
            left -= got
        self.cmd("for i=0,9 do for j=1,4 do scrap('d'..i..j) end scrap('c'..i) end")
        self.log(n)

    def smelt(self, n, q):
        for delay in self.smelt_steps(n, q):
            self.wait(delay)

    def smelt_steps(self, n, q):
        src, mult, t = {
            "iron-plate": ("iron-ore", 1, 3.2),
            "copper-plate": ("copper-ore", 1, 3.2),
            "stone-brick": ("stone", 2, 3.2),
            "steel-plate": ("iron-plate", 5, 16),
        }[n]
        self.cmd("for i=1,10 do build('f'..i,'stone-furnace',i*3,30,0) end")
        while q:
            count = min(q, 10 * (50 // mult))
            self.cmd(
                f"""for i=1,10 do local e=m['f'..i] local k=math.floor(({count}+10-i)/10)
        put(e.get_fuel_inventory(),'coal',math.max(0,5-e.get_fuel_inventory().get_item_count('coal')))
        put(e.get_inventory(defines.inventory.furnace_source),'{src}',k*{mult}) end"""
            )
            yield (math.ceil(count / 10) * t + 2)
            got = self.cmd(
                "local total=0 for i=1,10 do local v=m['f'..i].get_output_inventory() total=total+v.get_item_count('"
                + n
                + "') empty(v) end",
                "total",
            )
            if got != count:
                raise RuntimeError((n, count, got))
            q -= count
        self.cmd("for i=1,10 do scrap('f'..i) end")
        self.log(n)

    def build(self, parts):
        for i in range(0, len(parts), 30):
            self.cmd(
                "for _,p in ipairs(helpers.json_to_table('"
                + json.dumps(parts[i : i + 30])
                + "')) do local e=build(p[1],p[2],p[3],p[4],p[5]) if p[6] then e.set_recipe(p[6]) end end"
            )

    def power(self, long_run=False):
        parts = []

        def tile(k, n, x, y, d=0):
            parts.append([k, n, x + 0.5, y + 0.5, d])

        tile("pump", "offshore-pump", -10, 78, W)
        parts.append(["boiler", "boiler", -7.5, 78, N])
        tile("e1", "steam-engine", -8, 74)
        tile("e2", "steam-engine", -8, 69)
        tile("fuel", "wooden-chest", -5, 78)
        tile("feed", "burner-inserter", -6, 78, E)
        for i, (x, y) in enumerate(
            [
                (-5, 73),
                (-5, 66),
                (-5, 61),
                (-4, 55),
                (-5, 48),
                (-5, 41),
                (1, 41),
                (8, 44),
                (14, 42),
                (0, 47),
                (4, 53),
                (9, 53),
                (-10, 53),
                (-15, 53),
            ]
            + [(x + 1, 65) for x in range(0, 40, 4)]
        ):
            tile("p" + str(i), "medium-electric-pole", x, y)
        for i in range(10):
            tile("a" + str(i), "assembling-machine-2", 4 * i, 62)
        self.build(parts)
        self.cmd(
            "put(m.boiler.get_fuel_inventory(),'coal',50) put(m.feed.get_fuel_inventory(),'coal',40) put(m.fuel.get_inventory(defines.inventory.chest),'coal',"
            + ("600" if long_run else "240")
            + ")"
        )

    def batch(self, n, q, keys=None):
        for delay in self.batch_steps(n, q, keys):
            self.wait(delay)

    def batch_steps(self, n, q, keys=None):
        keys = keys or ["a" + str(i) for i in range(getattr(self, "width", 10))]
        if n == "sulfuric-acid":
            self.cmd(
                f"put(m.acid.get_inventory(defines.inventory.assembling_machine_input),'iron-plate',{q})"
            )
            # Meter sulfur in lots no larger than the input stack.
            while q:
                k = min(q, 10)
                self.cmd(
                    f"put(m.acid.get_inventory(defines.inventory.assembling_machine_input),'sulfur',{k*5})"
                )
                yield (k + 5)
                q -= k
            return self.log(n)
        if n == "sulfur":
            for _ in range(30):
                self.cmd("empty(m.sulfur.get_output_inventory())")
                if self.stock().get(n, 0) >= 2 * q:
                    return self.log(n)
                yield (10)
            raise RuntimeError(n)
        while q > 0:
            done, duration = self.cmd(
                """local r=f.recipes['"""
                + n
                + """'] local limit=math.floor(prototypes.item[r.products[1].name].stack_size/r.products[1].amount)
        for _,v in pairs(r.ingredients) do if v.type=='item' then limit=math.min(limit,math.floor(prototypes.item[v.name].stack_size/v.amount)) end end
        local keys=helpers.json_to_table('"""
                + json.dumps(keys)
                + """') local total=math.min("""
                + str(q)
                + """,limit*#keys)
        for i,k in ipairs(keys) do local e=m[k] local cycles=math.floor((total+#keys-i)/#keys)
        if not e.get_recipe() or e.get_recipe().name~=r.name then e.set_recipe(r.name) end
        for _,v in pairs(r.ingredients) do if v.type=='item' then put(e.get_inventory(defines.inventory.assembling_machine_input),v.name,cycles*v.amount) end end end
        """,
                "{total,math.ceil(total/#keys)*r.energy/m[keys[1]].crafting_speed}",
            )
            for attempt in range(45):
                yield (duration + 1 if not attempt else 10)
                result = self.cmd(
                    """local r=f.recipes['"""
                    + n
                    + """'] local total=0 local info={}
            for _,k in ipairs(helpers.json_to_table('"""
                    + json.dumps(keys)
                    + """')) do local e=m[k] total=total+e.get_output_inventory().get_item_count(r.name) table.insert(info,{k,e.status}) end
            if total=="""
                    + str(done)
                    + """*r.products[1].amount then for _,v in pairs(info) do empty(m[v[1]].get_output_inventory()) end end""",
                    "{total/r.products[1].amount,info}",
                )
                if result[0] == done:
                    break
            else:
                raise RuntimeError((n, result, done))
            q -= done
        self.log(n)

    def finish(self, recipe, count, cycles):
        # The four measured minutes use only ordinary powered inserters and chests.
        self.cmd(
            """scrap('feed') scrap('fuel') local fuel=m.boiler.get_fuel_inventory() put(fuel,'coal',50-fuel.get_item_count('coal'))
    local r=f.recipes['"""
            + recipe
            + """']
    for i=0,"""
            + str(count - 1)
            + """ do local e=m['a'..i] e.set_recipe(r.name)
    local x=4*i+.5 local c=build('in'..i,'wooden-chest',x,59.5,0)
    build('pole'..i,'medium-electric-pole',x+1,60.5,0)
    build('take'..i,'inserter',x,60.5,0)
    build('drop'..i,'inserter',x,64.5,0)
    build('out'..i,'wooden-chest',x,65.5,0)
    for _,v in pairs(r.ingredients) do put(c.get_inventory(defines.inventory.chest),v.name,v.amount*"""
            + str(cycles)
            + """) end end"""
        )
        self.log("ready")
        rows = []
        for i in range(5):
            if i:
                self.wait(60)
            made, stored = self.cmd(
                """local r=f.recipes['"""
                + recipe
                + """'] local made,stored=0,0
        for i=0,"""
                + str(count - 1)
                + """ do made=made+m['a'..i].products_finished*r.products[1].amount stored=stored+m['out'..i].get_item_count(r.name) end""",
                "{made,stored}",
            )
            if not i:
                offset = made
            made -= offset
            rows.append(
                dict(
                    tick=self.tick,
                    made=made,
                    stored=stored,
                    made_delta=made - rows[-1]["made"] if i else 0,
                    stored_delta=stored - rows[-1]["stored"] if i else 0,
                )
            )
            print(rows[-1], flush=True)
        return rows


def plan(l, recipe, cycles):
    # Expand actual recipe counts, sharing surplus from multi-output batches.
    work = Counter()
    raw = Counter()
    stock = Counter({"pipe": 200, "electric-furnace": 10})
    recipes = {}

    def need(n, q):
        used = min(q, stock[n])
        q -= used
        stock[n] -= used
        if not q:
            return
        if n in ["iron-ore", "coal", "stone", "copper-ore"]:
            raw[n] += q
            return
        if n not in recipes:
            recipes[n] = l.cmd(
                "local r=f.recipes['" + n + "']", "{r.products[1].amount,r.ingredients}"
            )
        units, inputs = recipes[n]
        k = math.ceil(q / units)
        for item in inputs:
            if item["type"] == "item":
                need(item["name"], item["amount"] * k)
        work[n] += k
        stock[n] += k * units - q

    for item in l.cmd("", "f.recipes['" + recipe + "'].ingredients"):
        need(item["name"], cycles * item["amount"])
    if "processing-unit" in work:
        need("sulfuric-acid", work["processing-unit"] * 5 + work["battery"] * 20 + 100)
    return raw, work


def run(level):
    label, count, cycles = levels[level]
    task = getattr(tasks, label + "_science_pack_throughput")
    recipe = label + "-science-pack"
    data = json.loads(Path("instance.json").read_text())
    src = Path(".lab/baseline.zip")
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
    output(CAMPAIGN / f"staged-{level}.json").write_text(json.dumps(report, indent=2) + "\n")
    if not ok:
        raise RuntimeError("quota")


special = {
    "plastic-bar": ["plastic"],
    "battery": ["battery"],
    "sulfuric-acid": ["acid"],
    "processing-unit": ["cpu1", "cpu2"],
    "electric-engine-unit": ["motor"],
}


def oil(l, level):
    parts = []

    def tile(k, n, x, y, d=0, r=None):
        parts.append([k, n, x + 0.5, y + 0.5, d] + ([r] if r else []))

    def pipe(x, y, u, v):
        for i in range(abs(u - x) + abs(v - y) + 1):
            tile(
                "tube" + str(len(parts)),
                "pipe",
                x + i * ((u > x) - (u < x)),
                y + i * ((v > y) - (v < y)),
            )

    tile("jack", "pumpjack", 17, 40)
    pipe(18, 38, 3, 38)
    pipe(3, 39, 3, 42)
    tile("ref", "oil-refinery", 4, 45, S, "advanced-oil-processing")
    tile("water", "offshore-pump", -15, 21, N)
    pipe(-15, 22, -15, 49)
    pipe(-14, 36, 5, 36)
    tile("down", "pipe-to-ground", 5, 37, N)
    tile("up", "pipe-to-ground", 5, 39, S)
    pipe(5, 40, 5, 42)
    pipe(6, 48, 12, 48)
    tile("heavy", "storage-tank", 13, 50, S)
    tile("lightpipe", "pipe", 4, 48)
    tile("light", "storage-tank", 5, 50, S)
    pipe(2, 48, -1, 48)
    tile("gas", "pipe", 1, 49)
    tile("plastic", "chemical-plant", 2, 51, N, "plastic-bar")
    if level != "purple":
        pipe(-14, 49, -3, 49)
        tile("gas2", "pipe", -1, 49)
        tile("sulfur", "chemical-plant", -2, 51, N, "sulfur")
    if level == "yellow":
        tile("acid", "chemical-plant", -8, 51, N, "sulfuric-acid")
        tile("battery", "chemical-plant", -6, 56, N, "battery")
        pipe(-7, 53, -7, 53)
        pipe(-7, 54, -19, 54)
        tile("acid_buffer", "storage-tank", -18, 56, S)
        for i, x in enumerate([-11, -15]):
            tile(
                "cpu" + str(i + 1), "assembling-machine-2", x, 56, S, "processing-unit"
            )
        tile("h", "pipe", 10, 49)
        tile("lube", "chemical-plant", 9, 51, N, "lubricant")
        pipe(10, 53, 10, 54)
        tile("motor", "assembling-machine-2", 10, 56, S, "electric-engine-unit")
    if level == "yellow":
        l.cmd("for i=7,9 do scrap('a'..i) end")
        l.width = 7
    l.build(parts)


if __name__ == "__main__":
    run(sys.argv[1])
