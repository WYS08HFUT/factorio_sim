"""Cross-check solver certificates, actual dispatch, and native counters."""

import json
from pathlib import Path
from experiment_paths import YELLOW
import unittest
from yellow_schedule import (
    METHODS,
    CHECK,
    jobs,
    groups,
    solve,
    span,
    validate,
    workload_bound,
)

ROOT = Path(__file__).resolve().parent


class Yellow(unittest.TestCase):
    def test_solvers(self):
        j = jobs()
        for method in METHODS:
            result = solve(method)
            validate(j, result["starts"])
            length = span(j, result["starts"])
            self.assertGreaterEqual(length, workload_bound(j))
            if method != "greedy":
                self.assertEqual(length + CHECK, result["bound_ticks"])
                self.assertEqual(length, workload_bound(j))

    def test_runs(self):
        base = json.loads((ROOT / "instance.json").read_text())
        j = jobs()
        for method in METHODS:
            with self.subTest(method=method):
                path = YELLOW / f"{method}.json"
                if not path.exists():
                    self.skipTest(f"run yellow_run.py {method} to generate the report")
                r = json.loads(path.read_text())
                self.assertEqual(r["snapshot"], base["sha256"])
                self.assertEqual(r["initial_tick"], base["tick"])
                validate(j, r["starts"])
                a = r["actual"]
                self.assertEqual(set(a), set(j))
                for k, v in j.items():
                    self.assertLessEqual(a[k]["start"], a[k]["end"])
                    for p in v.after:
                        self.assertLessEqual(a[p]["end"], a[k]["start"])
                for keys in groups(j).values():
                    order = sorted(keys, key=r["starts"].get)
                    for left, right in zip(order, order[1:]):
                        self.assertLessEqual(a[left]["end"], a[right]["start"])
                rows = r["measurements"]
                self.assertEqual(len(rows), 5)
                self.assertEqual(
                    rows[0]["tick"] - base["tick"], max(op["end"] for op in a.values())
                )
                self.assertEqual(r["makespan_ticks"], rows[-1]["tick"] - base["tick"])
                self.assertEqual(r["makespan_ticks"], r["setup_ticks"] + CHECK)
                self.assertEqual((rows[0]["made"], rows[0]["stored"]), (0, 0))
                for i, (left, right) in enumerate(zip(rows, rows[1:])):
                    self.assertEqual(right["tick"] - left["tick"], 3600)
                    if i:
                        for k in ("made", "stored"):
                            self.assertGreaterEqual(right[k] - left[k], 16)
                self.assertEqual((rows[-1]["stored"], r["native"]), (72, 72))
                self.assertTrue(r["passed"])
