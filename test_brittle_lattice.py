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
