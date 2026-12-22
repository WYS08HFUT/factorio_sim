"""Generate an isolated FLE lab Compose file for creation or replay."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZipFile

import yaml
from fle.cluster import run_envs


def generate(seed, snapshot=None):
    if not 0 <= seed < 2**32:
        raise ValueError("Expected an unsigned 32-bit seed")
    root = Path(".lab").resolve() / str(seed)
    config = root / "config"
    package = Path(run_envs.__file__).parent
    shutil.copytree(package / "config", config, dirs_exist_ok=True)
    settings = config / "map-gen-settings.json"
    data = json.loads(settings.read_text())
    data["seed"] = seed
    settings.write_text(json.dumps(data, indent=2))
    saves = root / "saves"
    saves.mkdir(exist_ok=True)
    save = None
    if snapshot:
        with ZipFile(snapshot) as archive:
            if not any(Path(p).name == "level.dat" for p in archive.namelist()):
                raise ValueError("Missing level.dat")
        digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        save = saves / f"{digest}.zip"
        if snapshot.resolve() != save:
            shutil.copyfile(snapshot, save)
        print("Baseline SHA-256", digest)
    generator = run_envs.ComposeGenerator(
        scenario="default_lab_scenario",
        state_dir=root,
        work_dir=root,
        pkg_config_dir=config,
        save_file=save,
    )
    compose = generator.compose_dict(1)
    service = compose["services"]["factorio_0"]
    service["ports"] = ["127.0.0.1:" + p for p in service["ports"]]
    if save:
        service["command"] = service["command"].replace(
            f"--start-server {save.name}",
            f"--start-server /opt/factorio/saves/{save.name}",
        )
    else:
        service["command"] = service["command"].replace(
            "--map-gen-settings", f"--map-gen-seed {seed} --map-gen-settings"
        )
        service["volumes"].append(generator._save_volume())
    output = root / "compose.yaml"
    output.write_text(yaml.safe_dump(compose, sort_keys=False))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=44340)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    print(generate(args.seed, args.snapshot))
