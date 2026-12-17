import math
import unittest

from ductile import DuctilePlate, ductile_playback


class DuctileTests(unittest.TestCase):
    def test_self_weight(self):
        sim = DuctilePlate()
        sim.ball.position = (0, -10000)
        for _ in range(480):
            sim.step()
        self.assertFalse(sim.failures)
        self.assertLess(sum(l.plastic + l.turn for l in sim.links), .01)

    def test_impact_leaves_plastic_deformation(self):
        sim = DuctilePlate()
        for _ in range(720):
            sim.step()
        self.assertTrue(sim.unloaded)
        self.assertGreater(sum(l.plastic + l.turn for l in sim.links), 1)
        self.assertTrue(sim.failures)
        self.assertTrue(all(l.spring.rest_length > 0 for l in sim.links))

    def test_playback_and_validation(self):
        data = ductile_playback(yield_strain=.15)
        self.assertEqual(len(data["frames"]), 61)
        self.assertIsNone(data["frames"][-1]["ball"])
        self.assertTrue(any(data["frames"][-1]["plastic"]))
        for args in ({"mass": 0}, {"tear": 0}, {"yield_strain": math.nan}):
            with self.assertRaises(ValueError):
                ductile_playback(**args)
