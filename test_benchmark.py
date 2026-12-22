import hashlib
import json
import math
import unittest
from pathlib import Path
from experiment_paths import RESULT
from benchmark import solve, SOLVERS

data = json.loads(Path("instance.json").read_text())


class CapacityTests(unittest.TestCase):
    def test_instance(self):
        self.assertEqual(
            (
                data["scenario"],
                data["seed"],
                data["task"],
                data["quota"],
                data["window"],
            ),
            ("default_lab_scenario", 44340, "iron_plate_throughput", 16, 60),
        )
        self.assertEqual(sum(p[2] for p in data["iron"]), data["resources"]["iron-ore"])
        self.assertEqual(data["replays"], 10)

    def test_saved_benchmark(self):
        path = RESULT / "benchmark.json"
        if not path.exists():
            self.skipTest("run benchmark.py to generate the report")
        self.assertEqual(json.loads(path.read_text())["snapshot"], data["sha256"])

    def test_snapshot(self):
        path = Path(".lab/baseline.zip")
        if not path.exists():
            self.skipTest("local snapshot absent")
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), data["sha256"])

    def test_boundary(self):
        for q in (1, 16, 18.75, 19, 21, 22, 32, 60, 120, 187.5):
            case = dict(data, quota=q)
            for solver in ["Greedy", "MILP"]:
                plan = solve(case, solver)
                self.assertEqual(
                    (plan["drills"], plan["furnaces"]),
                    (math.ceil(q / 21), math.ceil(q / 18.75)),
                )
            self.assertAlmostEqual(solve(case, "LP")["machines"], q / 21 + q / 18.75)

    def test_infeasible(self):
        for case in [dict(data, quota=188), dict(data, iron=[[0, 0, 63]])] + [
            dict(data, inventory={**data["inventory"], k: 0})
            for k in ["coal", "stone-furnace", "burner-mining-drill"]
        ]:
            for name in SOLVERS:
                self.assertEqual(solve(case, name)["status"], "INFEASIBLE")

    def test_bonus(self):
        for name in ["Greedy", "MILP"]:
            self.assertEqual(solve(dict(data, bonus=0), name)["drills"], 2)

    def test_fuel(self):
        for name in SOLVERS:
            for coal, ok in [(11, False), (12, True)]:
                case = dict(data, inventory=dict(data["inventory"], coal=coal))
                self.assertEqual("machines" in solve(case, name), ok)
