if not __package__:
    import _bootstrap

import hashlib
import json
import shutil

from libs.capture import home, task, scenario, verify, create
from libs.experiment_paths import BASELINE, INSTANCE

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = INSTANCE
    baseline = BASELINE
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
