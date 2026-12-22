"""Regression checks for the recorded headless runs (no server required)."""

import json
import unittest
from pathlib import Path
from experiment_paths import CAMPAIGN

ROOT = Path(__file__).resolve().parent


class CampaignReports(unittest.TestCase):
    def test_windows(self):
        baseline = json.loads((ROOT / "instance.json").read_text())
        for level in ["gray", "blue", "purple", "yellow"]:
            with self.subTest(level=level):
                path = CAMPAIGN / f"staged-{level}.json"
                if not path.exists():
                    self.skipTest(f"run campaign.py {level} to generate the report")
                r = json.loads(path.read_text())
                self.assertEqual(r["snapshot"], baseline["sha256"])
                self.assertEqual(r["seed"], 44340)
                self.assertEqual(
                    (r["window"], r["quota"], r["warmup_windows"]), (60, 16, 1)
                )
                rows = r["measurements"]
                self.assertEqual(len(rows), 5)
                self.assertAlmostEqual(
                    (rows[0]["tick"] - baseline["tick"]) / 60, r["setup_seconds"]
                )
                self.assertEqual(r["mode"], "staged")
                self.assertEqual((rows[0]["made"], rows[0]["stored"]), (0, 0))
                for i, (a, b) in enumerate(zip(rows, rows[1:])):
                    self.assertEqual(b["tick"] - a["tick"], 3600)
                    self.assertGreaterEqual(b["made"], b["stored"])
                    for field in ["made", "stored"]:
                        self.assertEqual(b[field] - a[field], b[field + "_delta"])
                        if i:
                            self.assertGreaterEqual(b[field + "_delta"], 16)
                self.assertTrue(r["passed"])
                for stage in r["stages"]:
                    self.assertTrue(all(x >= 0 for x in stage["stock"].values()))
                    self.assertFalse(
                        any(
                            k.endswith("-science-pack") and v
                            for k, v in stage["stock"].items()
                        )
                    )

    def test_yellow_components(self):
        path = CAMPAIGN / "staged-yellow.json"
        if not path.exists():
            self.skipTest("run campaign.py yellow to generate the report")
        r = json.loads(path.read_text())
        before = r["stages"][-2]["stock"]
        after = r["stages"][-1]["stock"]
        for item, count in [
            ("processing-unit", 48),
            ("flying-robot-frame", 24),
            ("low-density-structure", 72),
        ]:
            self.assertEqual(before[item] - after[item], count)
