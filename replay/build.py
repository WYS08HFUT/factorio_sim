"""Bundle real checkpoints with the supplied Factory Timelapse Canvas renderer."""

import json
import sys
from pathlib import Path

from renderer import REPLAYS, engine

here = Path(__file__).resolve().parent

method = sys.argv[1] if len(sys.argv) > 1 else "milp"
if method not in ("milp", "cp_sat", "greedy"):
    raise ValueError(method)
raw = json.loads((REPLAYS / f"{method}.json").read_text())
# Intern repeated entity snapshots to keep the offline file small.
pool = {}
for frame in raw["frames"]:
    for key, unit in frame["units"].items():
        token = json.dumps(unit, separators=(",", ":"))
        frame["units"][key] = pool.setdefault(token, len(pool))
raw["pool"] = [json.loads(token) for token in pool]

page = (here / "template.html").read_text()
payload = json.dumps(raw, separators=(",", ":")).replace("</", "<\\/")
page = page.replace(
    '<script src="/engine.js"></script>', "<script>" + engine() + "</script>"
)
page = page.replace(
    '<script src="/player.js"></script>',
    "<script>window.offlineReplay="
    + payload
    + ";\n"
    + (here / "player.js").read_text()
    + "</script>",
)
(REPLAYS / f"{method}.html").write_text(page)
