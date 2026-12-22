"""Get only the drawing functions from the local Factory Timelapse checkout."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
REPLAYS = HERE.parent / "result" / "replay"


def engine():
    src = (HERE.parent / "factorio/timelapse-viewer/viewer.js").read_text()
    return (
        src[: src.index("function resizeCanvas()")]
        + src[src.index("function worldToScreen(") : src.index("// ── UI ──")]
    )
