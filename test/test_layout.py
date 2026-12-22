import json
import unittest

from libs.experiment_paths import INSTANCE
from libs.layout import plan, candidate, footprint, drill, oven, belt, arm, S, steps

data = json.loads(INSTANCE.read_text())


class LayoutTests(unittest.TestCase):
    def test_geometry(self):
        parts = plan(data)
        ore = {(int(x), int(y)) for x, y, _ in data["iron"]}
        used = set()
        for p in parts:
            x, y = p["position"]
            cells = (
                footprint(x - 1, y - 1)
                if p["name"] in (drill, oven)
                else {(int(x), int(y))}
            )
            if p["name"] == drill:
                self.assertTrue(cells <= ore)
            if p["name"] == arm:
                self.assertEqual(p["direction"], S)
            self.assertFalse(used & cells)
            used.update(cells)
        self.assertEqual(sum(p["coal"] for p in parts), 42)
        self.assertEqual(parts, plan(data))

    def test_obstacle(self):
        parts = candidate(15, 70, 15, 64, {(15, 68)}, 10)
        belts = [p for p in parts if p["name"] == belt]
        self.assertGreater(len(belts), 3)
        for a, b in zip(belts, belts[1:] + [parts[1]]):
            x, y = a["position"]
            u, v = b["position"]
            self.assertNotEqual((x, y), (15.5, 68.5))
            self.assertEqual(a["direction"], steps[u - x, v - y])
        self.assertIsNone(candidate(15, 70, 15, 64, {(15, 68)}, 3))
        self.assertIsNone(candidate(15, 70, 15, 69, set(), 10))
        self.assertNotEqual(plan(data, {(15, 70)})[0], plan(data)[0])

    def test_shortage(self):
        for item, n in [(belt, 2), (arm, 1), ("coal", 41)]:
            with self.assertRaises(ValueError):
                plan(dict(data, inventory={**data["inventory"], item: n}))
