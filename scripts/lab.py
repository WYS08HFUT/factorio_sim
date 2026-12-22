if not __package__:
    import _bootstrap

import argparse
from pathlib import Path

from libs.lab import generate

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=44340)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    print(generate(args.seed, args.snapshot))
