import math
import unittest

from brittle_lattice import BrittleLattice, brittle_playback
from crack_network import crack_network


class BrittleLatticeTests(unittest.TestCase):
    def test_rest_and_notches(self):
        sim = BrittleLattice(speed=0, twin=True)
        initial = sim.frame()["broken"]
        self.assertGreater(len(initial), 0)
        for _ in range(100):
            sim.step()
        self.assertEqual(initial, sim.frame()["broken"])
        self.assertEqual(sim.pos, [list(p) for p in sim.rest])
        self.assertFalse(any(b.broken_at == 0 for b in BrittleLattice(notch=0).bonds))

    def test_growth_and_topology(self):
        sim = BrittleLattice(load_time=1.6)
        previous = set(sim.frame()["broken"])
        for _ in range(800):
            sim.step()
            current = set(sim.frame()["broken"])
            self.assertLessEqual(previous, current)
            previous = current
        cracks = [(max(0, b.broken_at - 1), b.broken_at, *b.seam, b.a, b.b)
                  for b in sim.bonds if b.broken_at is not None]
        network = crack_network(cracks)
        self.assertTrue(network["junctions"])
        self.assertTrue(network["joins"])
        self.assertTrue(all(math.isfinite(x) for p in sim.pos for x in p))

    def test_dual_seam_nodes_and_seed(self):
        a, b = BrittleLattice(seed=3), BrittleLattice(seed=3)
        self.assertEqual(a.bonds, b.bonds)
        for bond in a.bonds:
            for nodes, point in zip(bond.seam_nodes, bond.seam):
                for k in (0, 1):
                    self.assertAlmostEqual(sum(a.rest[i][k] for i in nodes) / len(nodes), point[k])
        self.assertNotEqual(a.bonds[0].limit, BrittleLattice(seed=4).bonds[0].limit)

    def test_directional_stiffness_and_failure(self):
        uniform = BrittleLattice(disorder=0)
        wood = BrittleLattice(disorder=0, grain_angle=0, strength_ratio=3, stiffness_ratio=4)
        rotated = BrittleLattice(disorder=0, grain_angle=90, strength_ratio=3, stiffness_ratio=4)
        opposite = BrittleLattice(disorder=0, grain_angle=180, strength_ratio=3, stiffness_ratio=4)
        self.assertAlmostEqual(sum(b.stiffness for b in wood.bonds) / len(wood.bonds),
                               uniform.stiffness, delta=15)
        for i, bond in enumerate(wood.bonds):
            self.assertAlmostEqual(bond.limit, opposite.bonds[i].limit)
            self.assertAlmostEqual(bond.stiffness, opposite.bonds[i].stiffness)
        horizontal = next(i for i, b in enumerate(wood.bonds)
                          if wood.rest[b.a][1] == wood.rest[b.b][1])
        self.assertGreater(wood.bonds[horizontal].limit, rotated.bonds[horizontal].limit)
        self.assertGreater(wood.bonds[horizontal].stiffness, rotated.bonds[horizontal].stiffness)
        for kwargs in ({"grain_angle": 181}, {"strength_ratio": 0}, {"stiffness_ratio": 5}):
            with self.assertRaises(ValueError):
                BrittleLattice(**kwargs)

    def test_validation(self):
        for kwargs in ({"speed": math.nan}, {"notch": .5}, {"strength": 0},
                       {"load_time": 0}, {"rows": 4}):
            with self.assertRaises(ValueError):
                BrittleLattice(**kwargs)
        for kwargs in ({"seed": -1}, {"seed": 1.5}, {"twin": 1}):
            with self.assertRaises(ValueError):
                brittle_playback(**kwargs)

    def test_playback(self):
        data = brittle_playback(speed=0)
        self.assertEqual(len(data["frames"]), 51)
        self.assertEqual(data["frames"][0]["broken"], data["frames"][-1]["broken"])
        self.assertEqual(data["events"]["joins"], [])

    def test_paper_tear_preset(self):
        # Edge notch + slow grip + paper-like toughness gives a controlled
        # progressive tear from the slit tip, not glass-like shattering.
        data = brittle_playback(notch=.22, speed=.30, strength=.075, disorder=.15,
                                load_time=1.4, seed=7)
        frames = data["frames"]
        self.assertEqual(len(frames), 51)
        initial = set(frames[0]["broken"])
        self.assertTrue(initial)
        previous = initial
        for frame in frames[1:]:
            current = set(frame["broken"])
            self.assertLessEqual(previous, current)
            self.assertTrue(all(math.isfinite(v) for p in frame["positions"] for v in p))
            previous = current
        final = frames[-1]["broken"]
        self.assertGreater(len(final), len(initial))  # tear advances from the notch
        self.assertLess(len(final), 80)              # single tear path, not shatter

    def test_local_pulse_momentum_and_sampling(self):
        sim = BrittleLattice(loading="pulse", pulse=12, pulse_x=.28)
        self.assertFalse(sim.boundary)
        self.assertAlmostEqual(sum(v[0] for v in sim.vel), 0)
        self.assertAlmostEqual(sum(v[1] for v in sim.vel), 0)
        for _ in range(200):
            sim.step()
        self.assertAlmostEqual(sum(v[1] for v in sim.vel), 0, places=8)
        self.assertTrue(any(b.broken_at and b.broken_at > 0 for b in sim.bonds))
        data = brittle_playback(loading="pulse", pulse=0)
        times = [f["time"] for f in data["frames"]]
        self.assertGreater(len(times), 51)
        self.assertEqual(times, sorted(set(times)))
        self.assertEqual(times[-1], 1.6)
        with self.assertRaises(ValueError):
            BrittleLattice(loading="unknown")
        with self.assertRaises(ValueError):
            BrittleLattice(pulse_x=1.1)
