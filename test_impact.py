import unittest

from fracture import MATERIALS
from impact import HZ, Impact


def run(sim, ticks=400):
    for _ in range(ticks):
        sim.step()
    return sim


class FractureTests(unittest.TestCase):
    def test_panels(self):
        for material in MATERIALS:
            for x in (320, 640, 940):
                sim = Impact(x=x, material=material)
                self.assertEqual(sim.ball.position.x, x)
                self.assertAlmostEqual(sum(p.area for p in sim.parts), 832 * 68)
                self.assertEqual(sim.panel.unsupported(set()), set())
                self.assertEqual(len(sim.panel.distances((x, 306))), len(sim.parts))

    def test_mass_response(self):
        small, medium, large = [run(Impact(mass=m)) for m in (12, 18, 36)]
        self.assertFalse(small.broken)
        self.assertTrue(small.detached < medium.detached < large.detached)
        self.assertEqual(len(large.detached), len(large.parts))
        self.assertGreater(len({t for t, _, _ in large.events}), 10)
        self.assertEqual(len(large.events), len(large.parts))

    def test_impact_origin(self):
        for x in (380, 890):
            sim = run(Impact(x=x), 220)
            self.assertFalse(sim.events)
            run(sim, 120)
            tick, index, _ = sim.events[0]
            self.assertEqual(tick, sim.contact)
            self.assertLess(abs(sim.panel.centers[index].x - x), 60)

    def test_support_loss(self):
        sim = Impact()
        self.assertEqual(
            sim.panel.unsupported(sim.panel.supports),
            set(range(len(sim.parts))) - sim.panel.supports,
        )

    def test_reproducible(self):
        self.assertEqual(run(Impact(seed=10)).events, run(Impact(seed=10)).events)

    def test_material_response(self):
        counts = [len(run(Impact(material=m)).detached) for m in MATERIALS]
        self.assertEqual(len(set(counts)), 3)

    def test_settling(self):
        sim = run(Impact(), 3 * HZ)
        self.assertGreater(sum(p.body.position.y > 550 for p in sim.secondary.live), 50)
        self.assertTrue(550 < sim.ball.position.y < 600)

    def test_limits(self):
        for kwargs in [{"x": 230}, {"mass": 0}, {"threshold": 0}, {"velocity": -1}]:
            with self.assertRaises(ValueError):
                Impact(**kwargs)

    def test_arrested_cracks(self):
        weak = run(Impact(mass=9))
        cracked = run(Impact(mass=12))
        self.assertFalse(weak.cracks)
        self.assertGreater(len(cracked.cracks), 5)
        self.assertFalse(cracked.detached)
        seen = {cracked.cracks[0][2]}
        for start, end, a, b, i, j in cracked.cracks:
            self.assertIn(a, seen)
            seen.add(b)
            self.assertIn(j, cracked.panel.neighbors[i])
            self.assertGreater(end, start)
            self.assertGreaterEqual(start, cracked.contact)

    def test_rebound_damage(self):
        intact, chipped = [run(Impact(seed=1, mass=m), 3 * HZ) for m in (12, 14)]
        for sim in (intact, chipped):
            self.assertEqual(len(sim.hits), 1)
            self.assertEqual(len(sim.returns), 1)
            contact = sim.returns[0]
            self.assertGreater(contact["tick"], sim.contact + 100)
            self.assertLess(contact["energy"], sim.hits[0]["energy"])
            self.assertGreater(contact["speed"], 0)
        self.assertFalse(intact.returns[0]["failed"])
        self.assertFalse(intact.events)
        self.assertEqual(chipped.returns[0]["first"], 1)
        self.assertTrue(chipped.returns[0]["failed"])
        self.assertEqual(chipped.events[1][0], chipped.returns[0]["tick"])
        self.assertEqual(len(chipped.events), 5)
        self.assertEqual(len(chipped.detached), 5)

    def test_no_ghost_contacts(self):
        through = run(Impact(mass=36), 3 * HZ)
        self.assertEqual(through.returns, [])
        resting = Impact(mass=9)
        resting.ball.position = (640, 258)
        run(resting, 2 * HZ)
        self.assertFalse(resting.returns)
        self.assertFalse(resting.events)

    def test_repeated_load(self):
        sim = run(Impact(mass=12, drops=8), 3 * HZ)
        self.assertEqual(len(sim.hits), 2)
        self.assertEqual(sim.duration, 4 * HZ)
        self.assertTrue(sim.hits[0]["ratio"] < sim.hits[1]["ratio"] < 1)
        self.assertEqual([h["failed"] for h in sim.returns], [False, True])
        self.assertEqual(sim.events[0][0], sim.returns[-1]["tick"])
        self.assertEqual(len({c[2:4] for c in sim.cracks}), len(sim.cracks))
        run(sim, 4 * HZ)
        self.assertEqual(len(sim.hits), 2)

    def test_json(self):
        from lab import settings, simulate

        playback = simulate(settings("mass=12&drops=8"))
        self.assertEqual(playback["frames"][-1][0], 4 * HZ)
        self.assertEqual(playback["markers"], [255, 419, 735, 899])
        for row in playback["frames"]:
            self.assertEqual(
                len(row), 3 + 3 * sum(tick < row[0] for tick, *_ in playback["events"])
            )
        with self.assertRaises(ValueError):
            settings("material=unknown")
        with self.assertRaises(ValueError):
            simulate(settings("drops=9"))

    def test_stack_replay(self):
        from lab import settings, simulate

        replay = simulate(settings("stack=45&mass=36&secondary=0"))
        self.assertEqual(len(replay["levels"]), 3)
        self.assertEqual(len(replay["markers"]), 3)
        starts = [l["start"] for l in replay["levels"]]
        self.assertEqual(starts, [0, 108, 179])
        self.assertEqual(len(replay["events"]), 233)
        self.assertEqual(len(replay["frames"][-1]), 702)
        self.assertEqual(len({e[1] for e in replay["events"]}), 233)

    def test_invalid_settings(self):
        from lab import settings

        for q in ["seed=-2", "stack=12", "stack=45&drops=2", "x=foo", "missing=0"]:
            with self.assertRaises(ValueError):
                settings(q)

    def test_domino_trigger(self):
        from domino import Domino

        sim = Domino()
        run(sim, HZ)
        self.assertGreater(sim.toppled(), 0)
        self.assertLess(sim.toppled(), 10)
        self.assertAlmostEqual(sim.ball.position.x, 532)
        self.assertFalse(sim.events)
        run(sim, 2 * HZ)
        self.assertEqual(sim.toppled(), 10)
        self.assertGreater(sim.hit_x, 600)
        self.assertGreater(sim.contact, 2 * HZ)
        self.assertTrue(sim.broken)


class BeamTests(unittest.TestCase):
    def test_residual_deflection(self):
        from lab import settings, simulate

        for material in ("elastic", "plastic"):
            data = simulate(settings("material=" + material))
            self.assertLess(data["contact"], data["unload"])
            self.assertEqual(len(data["frames"]), len(data["profiles"]))
            displacements = [
                p[13][1] - data["profiles"][0][13][1] for p in data["profiles"]
            ]
            self.assertGreater(max(displacements), 100)
            if material == "elastic":
                self.assertLess(abs(displacements[-1]), 2)
            else:
                self.assertGreater(displacements[-1], 90)

    def test_invalid_beam(self):
        from lab import settings

        for options in ("mass=99", "x=300", "stack=45", "drops=2", "gap=36"):
            with self.assertRaises(ValueError):
                settings("material=plastic&" + options)


class BallSurfaceTests(unittest.TestCase):
    def test_rebound_extends_crack(self):
        sim = run(Impact(mass=12), 255)
        self.assertFalse(sim.surface.cracks)
        run(sim, 300)
        first, second = sim.surface.cracks
        self.assertGreater(second["tick"], first["tick"])
        self.assertEqual(second["lines"][0][0], first["lines"][0][-1])
        for hit in sim.surface.cracks:
            for line in hit["lines"]:
                self.assertTrue(all(x * x + y * y < 48**2 for x, y in line))

    def test_ball_track(self):
        from lab import settings, simulate

        for query in ("mass=14&secondary=0", "material=elastic"):
            replay = simulate(settings(query))
            self.assertEqual(len(replay["frames"]), len(replay["ballAngles"]))
            self.assertGreaterEqual(replay["ballCracks"][0]["tick"], replay["contact"])
