"""Regression for the fixed-model proof; no third-party packages needed."""

import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from libs.yellow_certificate import certificate, earliest_starts, kiln_bound
from libs.yellow_model import CHECK, METHODS, jobs, span, validate
from scripts import yellow_report
from scripts.yellow_report import proof_note


class YellowCertificate(unittest.TestCase):
    def test_optimal_witness(self):
        result = certificate()
        j = jobs()
        self.assertEqual(result["jobs"], 27)
        validate(j, result["starts"])
        self.assertEqual(span(j, result["starts"]), 170292)
        self.assertEqual(result["iron_first_kiln_bound"], (20880, 136032, 13380))
        self.assertEqual(result["optimal_ticks"], 184692)
        self.assertEqual(result["optimal_ticks"], span(j, result["starts"]) + CHECK)

    def test_copper_first_lower_bound(self):
        j = jobs()
        bound = kiln_bound(j, ("coal", "copper", "iron"))
        self.assertEqual(bound, (26160, 136032, 13380))
        self.assertEqual(sum(bound) + CHECK, 189972)
        self.assertEqual(certificate()["copper_first_penalty_at_least_ticks"], 5280)

    def test_bad_resource_order(self):
        with self.assertRaises(ValueError):
            earliest_starts(jobs(), {"mine": ("coal", "iron", "iron")})

    def test_gantt_note_requires_matching_model(self):
        model = json.loads(json.dumps({k: asdict(v) for k, v in jobs().items()}))
        run = {
            "model": model,
            "setup_ticks": 170294,
            "makespan_ticks": 170294 + CHECK,
        }
        note = proof_note([run])
        self.assertIn("非实测", note)
        self.assertNotIn("<section", note)  # Playback iterates measured sections.
        self.assertIn("88 游戏秒", note)
        self.assertIn("184,692", note)
        self.assertEqual(proof_note([{**run, "model": {}}]), "")
        self.assertEqual(proof_note([{**run, "makespan_ticks": 0}]), "")

    def test_render_with_synthetic_reports(self):
        # Construct a model-only fixture for the renderer, not a game run.
        proof = certificate()
        j = jobs()
        starts = proof["starts"]
        run = {
            "model": {k: asdict(v) for k, v in j.items()},
            "actual": {
                k: {"start": starts[k], "end": starts[k] + v.ticks}
                for k, v in j.items()
            },
            "setup_ticks": proof["preparation_ticks"],
            "makespan_ticks": proof["optimal_ticks"],
            "measurements": [
                {"stored": i * 18, "stored_delta": 18} for i in range(5)
            ],
            "solve_seconds": 0,
            "native": 72,
        }
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            for method in METHODS:
                (out / f"{method}.json").write_text(json.dumps(run))
            with patch.object(yellow_report, "out", out):
                yellow_report.render()
            html = (out / "timeline.html").read_text()
        self.assertEqual(html.count("<section data-setup="), 3)
        self.assertIn("<aside class=proof>", html)
        self.assertIn("88 游戏秒", html)
