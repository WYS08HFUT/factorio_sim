"""Capture FLE lab state with the standalone headless server."""

import json, time, shutil, subprocess, hashlib
from pathlib import Path
from experiment_paths import LOGS, output as output_path
from contextlib import contextmanager
from factorio_rcon import RCONClient
from fle.env import FactorioInstance
from fle.eval.tasks.throughput_task import (
    LAB_PLAY_POPULATED_STARTING_INVENTORY as inventory,
)
from fle.eval.tasks.task_definitions.lab_play.throughput_tasks import (
    iron_plate_throughput as task,
)
from lab import generate, run_envs

seed = 44340
home = Path(".lab/factorio").resolve()
cluster = Path(run_envs.__file__).parent
scenario = "default_lab_scenario"
port = 27091


@contextmanager
def server(save=None, *, simulate=False):
    config = generate(seed).parent / "config"
    settings = json.loads((config / "server-settings.json").read_text())
    settings.update(
        auto_pause=bool(save) and not simulate, visibility=dict(public=False, lan=False)
    )
    (home / "local.json").write_text(json.dumps(settings))
    shutil.copytree(
        cluster / "scenarios" / scenario,
        home / "scenarios" / scenario,
        dirs_exist_ok=True,
    )
    (home / "mods").mkdir(exist_ok=True)
    mods = ["base", "space-age", "quality", "elevated-rails"]
    (home / "mods/mod-list.json").write_text(
        json.dumps({"mods": [dict(name=m, enabled=m == "base") for m in mods]})
    )
    args = (
        ["--start-server", str(save)]
        if save
        else [
            "--start-server-load-scenario",
            scenario,
            "--map-gen-seed",
            str(seed),
            "--map-gen-settings",
            str(config / "map-gen-settings.json"),
            "--map-settings",
            str(config / "map-settings.json"),
        ]
    )
    logfile = output_path(LOGS / "factorio.log")
    with logfile.open("w") as log:
        p = subprocess.Popen(
            [
                home / "bin/x64/factorio",
                *args,
                "--server-settings",
                home / "local.json",
                "--bind",
                "127.0.0.1:34291",
                "--rcon-bind",
                f"127.0.0.1:{port}",
                "--rcon-password",
                run_envs.RCON_PASSWORD,
            ],
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(600):
                if p.poll() is not None:
                    raise RuntimeError(logfile.read_text()[-700:])
                if "Starting RCON interface" in logfile.read_text():
                    break
                time.sleep(0.1)
            time.sleep(0.2)
            client = RCONClient("127.0.0.1", port, run_envs.RCON_PASSWORD)
            client.connect()
            yield client
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=30)
            if "Saving progress: 100" not in logfile.read_text():
                raise RuntimeError("Save failed, inspect logs/factorio.log")


def lua(c, code):
    return c.send_command("/sc " + " ".join(code.splitlines()))


def state(c):
    raw = lua(
        c,
        """
    local s=game.surfaces[1] local a=storage.agent_characters[1]
    local inv={} for _,v in pairs(a.get_main_inventory().get_contents()) do inv[v.name]=v.count end
    local r=a.force.recipes['iron-plate'] local tech=0
    for _,t in pairs(a.force.technologies) do if t.researched then tech=tech+1 end end
    local ore={} local positions={}
    for _,e in pairs(s.find_entities_filtered{type='resource',area={{-128,-128},{128,128}}}) do
      ore[e.name]=(ore[e.name] or 0)+e.amount
      if e.name=='iron-ore' then table.insert(positions,{e.position.x,e.position.y,e.amount}) end end
    local d=prototypes.entity['burner-mining-drill'] local f=prototypes.entity['stone-furnace']
    rcon.print(helpers.table_to_json{seed=s.map_gen_settings.seed,tick=game.tick,inventory=inv,
    bonus=a.force.mining_drill_productivity_bonus,position=a.position,tech=tech,resources=ore,iron=positions,recipe={seconds=r.energy,ingredients=r.ingredients,products=r.products},
    drill_speed=d.mining_speed,ore_time=prototypes.entity['iron-ore'].mineable_properties.mining_time,
    furnace_speed=f.get_crafting_speed(),coal_j=prototypes.item.coal.fuel_value,
    drill_w=d.get_max_energy_usage()*60,furnace_w=f.get_max_energy_usage()*60})
    """,
    )
    if not raw or not raw.startswith("{"):
        raise ValueError(raw)
    data = json.loads(raw)
    data["iron"] = sorted(data["iron"])
    return data


def create():
    with server() as c:
        print(
            lua(
                c,
                "local s=game.surfaces[1] local g=s.map_gen_settings g.seed=44340 s.map_gen_settings=g rcon.print(s.map_gen_settings.seed)",
            )
        )
        instance = FactorioInstance(
            address="127.0.0.1", tcp_port=port, inventory=inventory, reset_speed=1
        )
        print(
            lua(
                c,
                """game.tick_paused=true local seen={} local function clean(t)
        if seen[t] then return end seen[t]=true for k,v in pairs(t) do
        if type(v)=='function' then t[k]=nil elseif type(v)=='table' and not v.object_name then clean(v) end end end clean(storage)""",
            )
        )
        data = state(c)
        print({k: v for k, v in data.items() if k != "iron"})
        if data["seed"] != seed or data["inventory"] != inventory:
            raise ValueError("state mismatch")
    return data


def verify(expected, source, count):
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    for i in range(count):
        replay = source.with_name("replay.zip")
        shutil.copyfile(source, replay)
        with server(replay) as c:
            actual = state(c)
            if actual != expected:
                raise ValueError(
                    [
                        (k, str(expected[k])[:80], str(actual[k])[:80])
                        for k in expected
                        if expected[k] != actual[k]
                    ]
                )
        print("replay", i + 1, flush=True)
    return digest


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = Path("instance.json")
    baseline = Path(".lab/baseline.zip").resolve()
    if args.verify:
        recorded = json.loads(output.read_text())
        if hashlib.sha256(baseline.read_bytes()).hexdigest() != recorded["sha256"]:
            raise ValueError("snapshot hash mismatch")
        for k in ["task", "quota", "window", "scenario", "sha256", "replays"]:
            recorded.pop(k)
        verify(recorded, baseline, 10)
    else:
        expected = create()
        source = home / "saves/default_lab_scenario.zip"
        digest = verify(expected, source, 10)
        expected.update(
            task=task.task_key,
            quota=task.quota,
            window=task.holdout_wait_period,
            scenario=scenario,
            sha256=digest,
            replays=10,
        )
        shutil.copyfile(source, baseline)
        output.write_text(json.dumps(expected, sort_keys=True) + "\n")
