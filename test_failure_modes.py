import math
import unittest

from failure_modes import combustion, compression, failure_playback, thermal, torsion


class FailureModeTests(unittest.TestCase):
    def test_compression_and_confinement(self):
        low = compression(strain=.03)
        high = compression(strain=.22)
        confined = compression(strain=.22, confinement=True)
        self.assertFalse(low["frames"][-1]["broken"])
        self.assertTrue(high["frames"][-1]["broken"])
        self.assertNotEqual(high["frames"][-1]["broken"], confined["frames"][-1]["broken"])
        for a, b in zip(high["frames"], high["frames"][1:]):
            self.assertLessEqual(set(a["broken"]), set(b["broken"]))
            self.assertTrue(all(math.isfinite(v) for p in b["positions"] for v in p))

    def test_torsion_and_plasticity(self):
        low, brittle, ductile = torsion(turns=.1), torsion(), torsion(material="ductile")
        self.assertFalse(low["events"])
        self.assertTrue(brittle["events"])
        self.assertTrue(ductile["events"])
        self.assertGreater(max(max(f["plastic"]) for f in ductile["frames"]), 0)
        self.assertEqual(max(max(f["plastic"]) for f in brittle["frames"]), 0)

    def test_thermal_gradient_and_arrest(self):
        slow, fast = thermal(rate=.2), thermal(rate=3)
        self.assertGreater(len(fast["frames"][-1]["broken"]), len(slow["frames"][-1]["broken"]))
        for a, b in zip(fast["frames"], fast["frames"][1:]):
            self.assertLessEqual(set(a["broken"]), set(b["broken"]))
            self.assertTrue(all(0 <= t <= 1 for t in b["temperature"]))
        self.assertEqual(thermal(seed=2), thermal(seed=2))

    def test_combustion_shrink_and_ash(self):
        data = combustion()
        first, last = data["frames"][0], data["frames"][-1]
        self.assertTrue(last["particles"] or any(f["particles"] for f in data["frames"]))
        self.assertLess(sum(math.dist(s["a"], s["b"]) for s in last["segments"]), 32)
        for frame in data["frames"]:
            for s in frame["segments"]:
                self.assertTrue(0 <= s["ash"] <= s["char"] <= 1)
        top, bottom = combustion(side="top"), combustion(side="bottom")
        def bend(d):
            return max((s["angle"] for f in d["frames"] for s in f["segments"]), default=0), min(
                (s["angle"] for f in d["frames"] for s in f["segments"]), default=0)
        self.assertGreater(bend(top)[0], 0)
        self.assertLess(bend(bottom)[1], 0)

    def test_invalid_inputs(self):
        for mode, params in (("unknown", {}), ("compression", {"strain": -1}),
                             ("torsion", {"turns": math.nan}), ("thermal", {"rate": 0}),
                             ("combustion", {"side": "unknown"}), ("thermal", {"bad": 1})):
            with self.assertRaises(ValueError):
                failure_playback(mode, **params)
