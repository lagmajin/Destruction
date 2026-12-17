import math
import unittest

from failure_modes import combustion, compression, diffuse_temperature, failure_playback, thermal, torsion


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

    def test_compression_material_and_reaction(self):
        concrete = compression(material="concrete")
        stone = compression(material="stone")
        self.assertNotEqual(concrete["frames"], stone["frames"])
        for data in (concrete, stone):
            self.assertGreater(max(f["load"] for f in data["frames"]), 0)
            self.assertTrue(all(f["load"] >= 0 for f in data["frames"]))

    def test_torsion_radius_profile(self):
        straight, narrowed = torsion(), torsion(waist=.55)
        self.assertEqual(straight["radii"], [1.] * 25)
        self.assertAlmostEqual(narrowed["radii"][12], .55)
        self.assertAlmostEqual(narrowed["radii"][0], narrowed["radii"][-1])
        self.assertNotEqual(straight["events"], narrowed["events"])
        with self.assertRaises(ValueError):
            torsion(waist=0)

    def test_thermal_gradient_and_arrest(self):
        slow, fast = thermal(rate=.2), thermal(rate=3)
        self.assertGreater(len(fast["frames"][-1]["broken"]), len(slow["frames"][-1]["broken"]))
        for a, b in zip(fast["frames"], fast["frames"][1:]):
            self.assertLessEqual(set(a["broken"]), set(b["broken"]))
            self.assertTrue(all(0 <= t <= 1 for t in b["temperature"]))
        self.assertEqual(thermal(seed=2), thermal(seed=2))

    def test_thermal_insulation_and_direction(self):
        edges = [(0, 1, 1), (1, 2, 1)]
        values = diffuse_temperature([1., 0., 0.], edges, {0}, .18)
        self.assertEqual(values, [1., 0., 0.])
        values = diffuse_temperature([1., .3, 0.], edges, set(), .18)
        self.assertAlmostEqual(sum(values), 1.3)
        hot = thermal(direction="heat", surface="left")["frames"]
        cold = thermal(direction="cool", surface="left")["frames"]
        self.assertEqual(hot[0]["temperature"][0], 0)
        self.assertEqual(cold[0]["temperature"][0], 1)
        self.assertGreater(hot[1]["temperature"][0], 0)
        self.assertLess(cold[1]["temperature"][0], 1)
        self.assertTrue(hot[-1]["broken"])
        self.assertTrue(all(0 <= t <= 1 for f in hot for t in f["temperature"]))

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

    def test_combustion_layers(self):
        paper, wood = (combustion(material=m)["frames"] for m in ("paper", "wood"))
        self.assertEqual(len(wood[0]["layers"]), 6)
        self.assertLess(sum(s["char"] for s in wood[-1]["segments"]),
                        sum(s["char"] for s in paper[-1]["segments"]))
        for frames in (paper, wood):
            for a, b in zip(frames, frames[1:]):
                for old, new in zip(a["layers"], b["layers"]):
                    for (c0, a0), (c1, a1) in zip(old, new):
                        self.assertTrue(0 <= a0 <= a1 <= c1 <= 1 and c0 <= c1)

    def test_invalid_inputs(self):
        for mode, params in (("unknown", {}), ("compression", {"strain": -1}),
                             ("torsion", {"turns": math.nan}), ("thermal", {"rate": 0}),
                             ("combustion", {"side": "unknown"}), ("thermal", {"bad": 1})):
            with self.assertRaises(ValueError):
                failure_playback(mode, **params)
