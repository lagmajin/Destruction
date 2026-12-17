import math
import unittest

from dynamic_structure import DynamicFrame, dynamic_structure_playback


class DynamicStructureTests(unittest.TestCase):
    def test_equilibrium_before_trigger(self):
        for kind in ("building", "bridge", "wall"):
            sim = DynamicFrame(kind=kind, strength=3)
            initial = [p[:] for p in sim.pos]
            for _ in range(sim.trigger_tick - 1):
                sim.step()
            self.assertFalse(sim.events)
            self.assertLess(max(math.dist(a, b) for a, b in zip(initial, sim.pos)), .01)

    def test_progressive_failure_and_support(self):
        weak = DynamicFrame(strength=.52)
        strong = DynamicFrame(strength=2)
        support = DynamicFrame(kind="bridge", loss="support", strength=.67)
        for _ in range(4320):
            for sim in (weak, strong, support):
                sim.step()
        self.assertGreater(len(weak.removed), len(strong.removed))
        self.assertEqual(weak.events[0][0], weak.trigger_tick)
        self.assertTrue(support.released)
        for sim in (weak, strong, support):
            self.assertTrue(all(math.isfinite(v) for p in sim.pos + sim.vel for v in p))
            self.assertTrue(all(p[1] <= sim.floor for p in sim.pos))

    def test_playback_and_validation(self):
        data = dynamic_structure_playback(kind="wall")
        self.assertEqual(len(data["frames"]), 91)
        self.assertEqual(data["params"]["mode"], "dynamic")
        self.assertTrue(data["events"])
        for frame in data["frames"]:
            self.assertLess(frame["stage"], len(data["stages"]))
            self.assertEqual(len(frame["ratios"]), len(data["members"]))
        for kwargs in ({"strength": 0}, {"load_scale": math.nan}, {"loss": "unknown"}, {"kind": "unknown"}):
            with self.assertRaises(ValueError):
                DynamicFrame(**kwargs)
