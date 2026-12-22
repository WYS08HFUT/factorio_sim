"""Independently reopen finished saves and audit game-native production counters."""

if not __package__:
    import _bootstrap

import json
import shutil

from libs.campaign import levels
from libs.capture import home, lua, server
from libs.experiment_paths import CAMPAIGN, output


def verify(level):
    report = json.loads((CAMPAIGN / f"staged-{level}.json").read_text())
    recipe = levels[level][0] + "-science-pack"
    last = report["measurements"][-1]
    saves = home / "saves"
    replay = saves / "audit-stage.zip"
    shutil.copyfile(saves / f"staged-{level}.zip", replay)
    with server(replay) as c:
        raw = lua(
            c,
            """
        local s=game.surfaces[1]
        local f=storage.agent_characters[1].force
        local key='PACK'
        local amount=0
        for _,e in pairs(s.find_entities_filtered{type='container',force=f}) do
            amount=amount+e.get_item_count(key)
        end
        local stats=f.get_item_production_statistics(s)
        rcon.print(helpers.table_to_json{tick=game.tick, seed=s.map_gen_settings.seed,
            made=stats.get_input_count(key), stored=amount})
        """.replace("PACK", recipe),
        )
        if not raw or not raw.startswith("{"):
            raise RuntimeError(raw)
        actual = json.loads(raw)
    expected = {k: last[k] for k in ("tick", "made", "stored")}
    expected["seed"] = report["seed"]
    if actual != expected:
        raise ValueError((level, actual, expected))
    print(level, actual, flush=True)
    return actual


if __name__ == "__main__":
    results = {level: verify(level) for level in levels}
    output(CAMPAIGN / "campaign-audit.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )
