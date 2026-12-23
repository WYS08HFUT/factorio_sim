# Factorio Factory Modeling and Production Scheduling

[中文](README.md) · English

How quickly can a factory deliver science packs if every run starts with the same map, equipment, and inventory? This project breaks the problem into **capacity planning, 2D layout, and production scheduling**. It uses OR-Tools to plan production, then runs the factory in Factorio to measure how many packs it produces and how many reach the output chest each minute.

[Results](#utility-science-pack-results) · [Quick start](#quick-start) · [Code and data](#code-and-data) · [References and acknowledgments](#references-and-acknowledgments)

Further reading in Chinese includes the [modeling notes](docs/modeling.md), [experiment and replay guide](docs/experiments.md), and [initial research](docs/RECOMMENDATIONS.md).

## Utility science pack results

All three methods start from the same baseline save of `default_lab_scenario` with surface seed `44340`. The objective is to minimize **makespan**, measured in game time from the start of the run through material preparation, a 60-second warm-up, and three consecutive 60-second evaluation windows. In each evaluation window, the factory must produce at least 16 utility science packs (yellow science) and the output chest must gain at least 16 packs.

| Method | Preparation (mm:ss.ss) | Makespan (mm:ss.ss) | Chest gains by window | Median offline modeling and solve time |
|---|---:|---:|---|---:|
| Greedy | 53:09.90 | 57:09.90 | 27 / 18 / 18 | 0.153 ms |
| MILP (SCIP) | 47:18.23 | 51:18.23 | 27 / 18 / 18 | 85.83 ms |
| CP-SAT | 47:18.23 | 51:18.23 | 27 / 18 / 18 | 554.72 ms |

MILP and CP-SAT each saved **351.67 seconds of game time (10.25%)** over Greedy. All three used the same final assembly line and delivered the same number of packs. The difference came from the order of upstream jobs. Both optimized schedules started electric engine units and processing units earlier, reducing the wait for the last batch of ingredients.

**Model insight:** mining iron before copper releases the shared kilns earlier. Under the fixed batch model, any copper-first schedule is at least 88 game seconds slower than the optimum. Run `python3 -m scripts.yellow_certificate` with only the Python standard library to verify the 184,692-tick optimum and the copper-first lower bound ([derivation](docs/modeling.md#采矿顺序为何影响最优值无需求解器的证书)). This is a model result, not an additional Factorio measurement.

Game times come from one complete Factorio run per method. Offline timings are medians of 10 additional runs per method. During preparation, scripts transfer items instantly and use unlimited intermediate storage. The factory runs automatically for the final four minutes. These results apply to the chosen batch sizes, equipment groups, and transfer assumptions. They establish neither long-term steady-state throughput nor a global optimum for the map.

## Quick start

### Run the offline models

The parent uv project declares Python 3.14, FLE, and OR-Tools as dependencies. For a new environment, run `uv sync` at the parent project's root. Then run the following commands from this directory. These steps work without a running game server.

```bash
uv run --no-sync python scripts/benchmark.py        # Iron plate capacity planning
uv run --no-sync python scripts/yellow_schedule.py  # All three yellow science schedules
uv run --no-sync python -m unittest -v
```

### Run the factory in Factorio

You need Factorio Headless 2.0.73 and a `.lab/baseline.zip` save matching [instance.json](instance.json). See the [experiment guide](docs/experiments.md) for initial setup. Creating a new baseline updates the experiment inputs. Use the same save for all methods in a comparison.

```bash
uv run --no-sync python scripts/capture.py --verify    # Verify the existing baseline
uv run --no-sync python scripts/yellow_run.py          # Run all three methods in sequence
uv run --no-sync python scripts/yellow_report.py       # Write result/yellow/timeline.html
uv run --no-sync python scripts/record_replay.py milp  # Record the tested MILP schedule
```

### Play a recording

The viewer reads rendering code from a local Factory Timelapse checkout. If `factorio/` is missing, fetch the revision used in the experiments.

```bash
git clone https://github.com/huzoc/factorio.git factorio
git -C factorio checkout 80d8d4385ca68e29b29d87d1509ca7c2246bc9f8
```

Start the development server with `npm run dev`. Open the [development viewer](http://127.0.0.1:8091/) or the [background service](http://127.0.0.1:8090/) if it is already running. Select a recording, choose a checkpoint, and click Play. Existing recordings work without a running Factorio server.

## Code and data

- [libs/](libs/) contains reusable models and game interfaces. [capacity.py](libs/capacity.py) solves the iron plate model. For yellow science, [yellow_schedule.py](libs/yellow_schedule.py) plans the jobs and [dispatch.py](libs/dispatch.py) executes them as resources become available in the game.
- [scripts/](scripts/) contains experiment entry points. Run them directly or as modules, for example, `uv run --no-sync python -m scripts.yellow_schedule`.
- [test/](test/) contains unit tests and regression checks for measured results. Run `uv run --no-sync python -m unittest discover -s test -v`. Checks that require missing local reports are skipped. Offline model tests still run.
- [replay/](replay/) contains the replay server, offline packaging tool, and frontend assets. Both systemd and npm use `replay/serve.py`.

| Files | Purpose |
|---|---|
| [capture.py](scripts/capture.py), [lab.py](scripts/lab.py), [instance.json](instance.json) | Initialize the environment, capture fixed inputs, and verify the save |
| [benchmark.py](scripts/benchmark.py), [layout.py](libs/layout.py), [play.py](scripts/play.py) | Plan iron plate capacity and layout, then validate in Factorio |
| [science.py](scripts/science.py), [green.py](scripts/green.py), [blue.py](scripts/blue.py), [blue_bound.py](scripts/blue_bound.py) | Run fixed red, green, and blue science lines and bound blue science capacity |
| [campaign.py](scripts/campaign.py), [verify_campaign.py](scripts/verify_campaign.py) | Stage material preparation and check native production statistics |
| [yellow_schedule.py](scripts/yellow_schedule.py), [yellow_run.py](scripts/yellow_run.py), [yellow_report.py](scripts/yellow_report.py) | Schedule yellow science, execute jobs, and plot measured Gantt charts |
| [record_replay.py](scripts/record_replay.py), [replay/](replay/) | Sample game state and display recordings on a Canvas map through a read-only server |
| [experiment_paths.py](libs/experiment_paths.py), [test/](test/) | Manage output paths and run regression checks |

Git tracks `instance.json` as the offline input and ignores the following local directories. When publishing results, retain the save hash, reports, and software versions together.

| Path | Contents |
|---|---|
| `result/` | Iron plate benchmarks, production line reports, staged runs in `campaign/`, schedules and charts in `yellow/`, frames and optional offline pages in `replay/`, and earlier trials in `archive/` |
| `logs/` | Experiment logs and the latest headless server's `factorio.log` |
| `.lab/` | Game installation, configuration, baseline save, working copies, and temporary files |
| `factorio/` | Separate checkout of Huzoc's repository, required only for playback |

## References and acknowledgments

- **Wube Software** developed [Factorio](https://factorio.com/). This project uses the 2.0.73 headless server, vanilla recipes, Lua interface, and production statistics. Factorio simulates mining, smelting, power consumption, chemical processing, and final assembly. Game binaries and assets are excluded from this repository.
- **Jack Hopkins, coauthors, and Factorio Learning Environment contributors** provided the [FLE](https://github.com/JackHopkins/factorio-learning-environment) 0.4.3 lab scenario, starting inventory, technology initialization, task definitions, and quotas. This project creates the baseline with `FactorioInstance`. See the [FLE paper](https://arxiv.org/abs/2503.09617) for background. The three-window evaluation is specific to this project. Its results are separate from official FLE leaderboard scores.
- **Huzoc** created [Factory Timelapse](https://github.com/huzoc/factorio/tree/80d8d4385ca68e29b29d87d1509ca7c2246bc9f8). [renderer.py](replay/renderer.py) reuses map drawing and coordinate conversion functions from the local upstream `viewer.js`. This project implements state sampling, recording selection, and checkpoint management.
- The [Google OR-Tools](https://github.com/google/or-tools) and [SCIP](https://www.scipopt.org/) teams provided the GLOP, SCIP, and CP-SAT solvers. The experiments used OR-Tools 9.15.6755.
