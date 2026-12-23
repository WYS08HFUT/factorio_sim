"""Print the fixed-model optimality certificate without OR-Tools or Factorio."""

if not __package__:
    import _bootstrap

import json

from libs.yellow_certificate import certificate

if __name__ == "__main__":
    print(json.dumps(certificate(), indent=2))
