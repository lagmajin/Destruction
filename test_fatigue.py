import math
import unittest

from fatigue import RepeatedImpact, fatigue_playback


class FatigueTests(unittest.TestCase):
    def test_repeated_subcritical_impacts(self):
        for enabled in (False, True):
            sim = RepeatedImpact(speed=180, cycles=5, fatigue=enabled)
            for _ in range(sim.cycles * sim.period):
                sim.step()
            self.assertEqual(bool(sim.system.splits), enabled)
            self.assertEqual(len(sim.contacts), 3 if enabled else 5)
            if enabled:
                events = sim.system.damage_events
                self.assertEqual(len(events), 3)
                self.assertLess(events[0]["damage"], 1)
                self.assertGreaterEqual(events[-1]["damage"], 1)
                self.assertGreaterEqual(sim.system.splits[0]["ratio"], 1)
            self.assertAlmostEqual(sum(s.area for s in sim.system.live), 3200, places=5)

    def test_single_strong_and_validation(self):
        sim = RepeatedImpact(speed=400, cycles=1, fatigue=False)
        for _ in range(sim.period):
            sim.step()
        self.assertTrue(sim.system.splits)
        for kwargs in ({"speed": 0}, {"speed": math.nan}, {"cycles": 11},
                       {"cycles": 1.5}, {"fatigue": 1}, {"material": "unknown"}):
            with self.assertRaises(ValueError):
                RepeatedImpact(**kwargs)

    def test_playback_times_and_material(self):
        result = fatigue_playback(material="wood", cycles=1)
        ticks = [f["tick"] for f in result["frames"]]
        self.assertEqual(ticks, sorted(set(ticks)))
        self.assertEqual(ticks[-1], RepeatedImpact.period + result["hz"])
        self.assertEqual(result["params"]["material"], "wood")
