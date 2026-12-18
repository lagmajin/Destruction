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

    def test_blast_loading(self):
        low = failure_playback("blast", charge=.3)
        high = failure_playback("blast", charge=2.5)
        self.assertEqual(low["mode"], "blast")
        self.assertGreaterEqual(len(high["frames"][-1]["broken"]),
                                len(low["frames"][-1]["broken"]))
        for data in (low, high):
            for a, b in zip(data["frames"], data["frames"][1:]):
                self.assertLessEqual(set(a["broken"]), set(b["broken"]))
                self.assertTrue(all(math.isfinite(v) for p in b["positions"] for v in p))
            self.assertTrue(all(f["wave"][2] >= 0 for f in data["frames"]))
        weak = failure_playback("blast", charge=1.6, strength=.5)
        strong = failure_playback("blast", charge=1.6, strength=2.)
        self.assertGreaterEqual(len(weak["frames"][-1]["broken"]),
                                len(strong["frames"][-1]["broken"]))
        self.assertEqual(failure_playback("blast", charge=1.2, seed=3)["frames"],
                         failure_playback("blast", charge=1.2, seed=3)["frames"])

    def test_blast_invalid(self):
        for params in ({"charge": -1}, {"charge": 9}, {"strength": 0}, {"seed": 1.5},
                       {"columns": 7}, {"unexpected": 1}):
            with self.assertRaises(ValueError):
                failure_playback("blast", **params)

    def test_penetration_progress_and_perforation(self):
        slow = failure_playback("penetration", speed=10, seed=7)
        fast = failure_playback("penetration", speed=34, seed=7)
        self.assertEqual(fast["mode"], "penetration")
        fs, ff = slow["frames"], fast["frames"]
        for a, b in zip(ff, ff[1:]):
            self.assertLessEqual(set(a["broken"]), set(b["broken"]))
            self.assertTrue(all(math.isfinite(v) for p in b["positions"] for v in p))
            self.assertIn(b["tool"][4], (0, 1, 2))
        self.assertEqual(ff[-1]["tool"][4], 1)  # high speed exits the back face
        self.assertGreater(ff[-1]["tool"][3], 0)  # residual speed after perforation
        self.assertGreaterEqual(ff[-1]["tool"][0], fs[-1]["tool"][0])
        self.assertGreaterEqual(len(ff[-1]["broken"]), len(fs[-1]["broken"]))
        weak = failure_playback("penetration", speed=24, strength=.5)
        tough = failure_playback("penetration", speed=24, strength=2.)
        self.assertGreaterEqual(len(weak["frames"][-1]["broken"]),
                                len(tough["frames"][-1]["broken"]))
        self.assertGreaterEqual(weak["frames"][-1]["tool"][3], tough["frames"][-1]["tool"][3])
        self.assertEqual(failure_playback("penetration", speed=24, seed=3)["frames"],
                         failure_playback("penetration", speed=24, seed=3)["frames"])

    def test_penetration_invalid(self):
        for params in ({"speed": 5}, {"speed": 50}, {"strength": 0}, {"seed": 1.5},
                       {"columns": 7}, {"unexpected": 1}):
            with self.assertRaises(ValueError):
                failure_playback("penetration", **params)

    def test_terrain_penetration_and_arrest(self):
        shallow = failure_playback("terrain", speed=10, seed=7)
        deep = failure_playback("terrain", speed=34, seed=7)
        self.assertEqual(deep["mode"], "terrain")
        for data in (shallow, deep):
            frames = data["frames"]
            for a, b in zip(frames, frames[1:]):
                self.assertLessEqual(set(a["broken"]), set(b["broken"]))
                self.assertTrue(all(math.isfinite(v) for v in b["projectile"]))
                self.assertTrue(all(math.isfinite(h) for h in b["surface"]))
            self.assertEqual(frames[-1]["projectile"][4], 1)  # arrested in the bed
        self.assertGreaterEqual(deep["frames"][-1]["projectile"][1],
                                shallow["frames"][-1]["projectile"][1])
        weak = failure_playback("terrain", speed=30, strength=.5)
        strong = failure_playback("terrain", speed=30, strength=2.)
        self.assertGreaterEqual(weak["frames"][-1]["projectile"][1],
                                strong["frames"][-1]["projectile"][1])
        self.assertEqual(failure_playback("terrain", speed=24, seed=3)["frames"],
                         failure_playback("terrain", speed=24, seed=3)["frames"])

    def test_terrain_invalid(self):
        for params in ({"speed": 5}, {"speed": 50}, {"strength": 0}, {"seed": 1.5},
                       {"unexpected": 1}):
            with self.assertRaises(ValueError):
                failure_playback("terrain", **params)

    def test_flow_entrainment(self):
        low = failure_playback("flow", speed=10, seed=7)
        high = failure_playback("flow", speed=34, seed=7)
        self.assertEqual(high["mode"], "flow")

        def drift(d):
            last, rest = d["frames"][-1], d["rest"]
            return sum(p[0]-r[0] for p, r in zip(last["positions"], rest))/len(rest)

        for data in (low, high):
            frames = data["frames"]
            for a, b in zip(frames, frames[1:]):
                self.assertLessEqual(set(a["broken"]), set(b["broken"]))
                self.assertTrue(all(math.isfinite(v) for p in b["positions"] for v in p))
        self.assertGreater(drift(high), drift(low))
        weak = failure_playback("flow", speed=24, strength=.5)
        strong = failure_playback("flow", speed=24, strength=2.)
        self.assertGreaterEqual(drift(strong), drift(weak))
        self.assertEqual(failure_playback("flow", speed=24, seed=3)["frames"],
                         failure_playback("flow", speed=24, seed=3)["frames"])

    def test_flow_invalid(self):
        for params in ({"speed": 5}, {"speed": 50}, {"strength": 0}, {"seed": 1.5},
                       {"columns": 7}, {"unexpected": 1}):
            with self.assertRaises(ValueError):
                failure_playback("flow", **params)

    def test_seismic_shake_table(self):
        quiet = failure_playback("seismic", amplitude=.3, seed=7)
        strong = failure_playback("seismic", amplitude=2.5, seed=7)
        self.assertEqual(strong["mode"], "seismic")
        for data in (quiet, strong):
            frames = data["frames"]
            prev = set()
            for a, b in zip(frames, frames[1:]):
                self.assertLessEqual(set(a["broken"]), set(b["broken"]))
                self.assertTrue(all(math.isfinite(v) for p in b["positions"] for v in p))
                self.assertTrue(all(math.isfinite(x) for bx in b["boxes"] for x in bx))
            self.assertEqual(frames[-1]["broken"], sorted(frames[-1]["broken"]))
        self.assertEqual(len(quiet["frames"][-1]["broken"]), 0)
        self.assertGreater(len(strong["frames"][-1]["broken"]), 0)
        self.assertEqual(failure_playback("seismic", amplitude=1.2, seed=3)["frames"],
                         failure_playback("seismic", amplitude=1.2, seed=3)["frames"])

    def test_seismic_invalid(self):
        for params in ({"amplitude": .05}, {"amplitude": 9}, {"freq": 0},
                       {"seed": 1.5}, {"unexpected": 1}):
            with self.assertRaises(ValueError):
                failure_playback("seismic", **params)

    def test_invalid_inputs(self):
        for mode, params in (("unknown", {}), ("compression", {"strain": -1}),
                             ("torsion", {"turns": math.nan}), ("thermal", {"rate": 0}),
                             ("combustion", {"side": "unknown"}), ("thermal", {"bad": 1})):
            with self.assertRaises(ValueError):
                failure_playback(mode, **params)
