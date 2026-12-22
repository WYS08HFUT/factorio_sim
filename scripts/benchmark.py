if not __package__:
    import _bootstrap

import json
import statistics
import time

from libs.capacity import solve, SOLVERS
from libs.experiment_paths import INSTANCE, RESULT, output


def main():
    data = json.loads(INSTANCE.read_text())
    rows = []
    for quota in [data["quota"], 19, 32, 60, 120, 188]:
        for name in SOLVERS:
            case = dict(data, quota=quota)
            plan = solve(case, name)
            timings = []
            for _ in range(30):
                start = time.perf_counter_ns()
                repeat = solve(case, name)
                timings.append((time.perf_counter_ns() - start) / 1e6)
                if repeat != plan:
                    raise RuntimeError("non-repeatable result")
            row = dict(
                quota=quota,
                solver=name,
                median_ms=round(statistics.median(timings), 5),
                **plan
            )
            rows.append(row)
            print(row)
    output(RESULT / "benchmark.json").write_text(
        json.dumps(dict(snapshot=data["sha256"], repeats=30, rows=rows), indent=2)
        + "\n"
    )


if __name__ == "__main__":
    main()
