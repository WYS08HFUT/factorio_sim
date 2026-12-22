"""Project-local experiment artifacts. Keep the input fixture versioned."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTANCE = ROOT / "instance.json"
LAB_DIR = ROOT / ".lab"
BASELINE = LAB_DIR / "baseline.zip"
RESULT = ROOT / "result"
CAMPAIGN = RESULT / "campaign"
YELLOW = RESULT / "yellow"
REPLAYS = RESULT / "replay"
LOGS = ROOT / "logs"


def output(path: Path) -> Path:
    """Create parent directories only for writers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
