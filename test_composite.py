import math
import unittest
from collections import Counter

from composite import CompositeBeam, LAYUPS, composite_playback


class CompositeTests(unittest.TestCase):
    def test_bond_layout(self):
        for layup in LAYUPS:
            sim = CompositeBeam(layup=layup, columns=12)
            self.assertEqual(len(sim.cells), 36)
            self.assertEqual(Counter(b.kind for b in sim.bonds), {"ply": 33, "interface": 24})
            self.assertTrue(all(b.force > 0 and b.moment > 0 for b in sim.bonds))

    def test_weight_and_impact(self):
        for layup in LAYUPS:
            resting = CompositeBeam(layup=layup)
            resting.ball.position = (0, -10000)
            for _ in range(240):
                resting.step()
            self.assertFalse(resting.failures, layup)
            hit = CompositeBeam(layup=layup)
            for _ in range(400):
                hit.step()
            self.assertTrue(hit.failures, layup)
            self.assertGreater(min(f[0] for f in hit.failures), 200)

    def test_interface_strength(self):
        counts = []
        for strength in (.2, 4):
            sim = CompositeBeam(interface=strength)
            for _ in range(400):
                sim.step()
            counts.append(sum(f[3] == "interface" for f in sim.failures))
        self.assertGreater(counts[0], counts[1])

    def test_playback_and_validation(self):
        data = composite_playback(layup="plywood")
        self.assertEqual(len(data["frames"]), 61)
        self.assertTrue(data["frames"][-1]["broken"])
        for args in ({"layup": "unknown"}, {"mass": math.nan}, {"interface": 0}):
            with self.assertRaises(ValueError):
                composite_playback(**args)
