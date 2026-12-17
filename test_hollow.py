import math
import unittest

from hollow import HollowSimulation, PROFILES, Ring, Vessel, hollow_playback
from pymunk import Vec2d as V


class RingTests(unittest.TestCase):
    def test_open_geometry_and_thickness(self):
        ring = Ring(100, 12, 36)
        for poly in ring.polygons():
            self.assertAlmostEqual(poly[0].length, 100)
            self.assertAlmostEqual(poly[2].length, 88)
        self.assertEqual(len(ring.polygons()), 36)
        with self.assertRaises(ValueError):
            Ring(100, 100)
        with self.assertRaises(ValueError):
            Ring(100, 0)

    def test_groups_wrap(self):
        ring = Ring(sectors=8)
        self.assertEqual(ring.groups([]), [tuple(range(8))])
        self.assertEqual(ring.groups([2, 5]), [(2, 3, 4), (5, 6, 7, 0, 1)])
        self.assertEqual(len(ring.groups(range(8))), 8)
        with self.assertRaises(ValueError):
            ring.groups([8])

    def test_wave_thickness_and_symmetry(self):
        thin = dict((i, (t, a)) for t, i, a in Ring(thickness=6).wave(0, 2))
        thick = Ring(thickness=24).wave(0, 2)
        self.assertTrue(thin)
        self.assertFalse(thick)
        for i, (tick, amplitude) in thin.items():
            self.assertEqual((tick, amplitude), thin[(-i) % 36])
        self.assertFalse(Ring().wave(0, 0))
        with self.assertRaises(ValueError):
            Ring().wave(math.nan, 2)

    def test_splits_conserve_mass_and_momentum(self):
        sim = HollowSimulation(floor=None, gravity=0, impulse=2)

        def totals():
            bodies = set(sim.bodies.values())
            mass = sum(b.mass for b in bodies)
            momentum = sum((b.velocity * b.mass for b in bodies), V(0, 0))
            angular = sum(b.moment * b.angular_velocity + b.position.cross(b.velocity * b.mass)
                          for b in bodies)
            return mass, momentum, angular

        mass, momentum, angular = totals()
        # Isolate splitting from the solver's collision position corrections.
        for tick in range(1, 61):
            sim.tick = tick
            sim._fail()
        new_mass, new_momentum, new_angular = totals()
        self.assertGreater(len(sim.groups), 1)
        self.assertAlmostEqual(new_mass / mass, 1, places=10)
        self.assertLess((new_momentum - momentum).length / momentum.length, 1e-9)
        self.assertAlmostEqual(new_angular / (mass * 100), angular / (mass * 100), places=8)

    def test_free_motion_keeps_momentum(self):
        sim = HollowSimulation(floor=None, gravity=0, impulse=2)
        momentum = lambda: sum((b.velocity * b.mass for b in set(sim.bodies.values())), V(0, 0))
        initial = momentum()
        for _ in range(60):
            sim.step()
        self.assertLess((momentum() - initial).length / initial.length, 1e-9)

    def test_thick_ring_stays_connected(self):
        sim = HollowSimulation(Ring(thickness=24), impulse=2, floor=None, gravity=0)
        for _ in range(100):
            sim.step()
        self.assertFalse(sim.broken)
        self.assertEqual(len(sim.groups), 1)

    def test_playback_and_validation(self):
        data = hollow_playback(thickness=12, impulse=2, angle=90)
        self.assertEqual(len(data["frames"]), 61)
        self.assertEqual(data["fps"], 30)
        self.assertEqual(len(data["frames"][0]["polygons"]), 36)
        self.assertGreater(data["frames"][-1]["groups"], 1)
        for args in ({"thickness": 0}, {"impulse": math.nan}, {"angle": 181}, {"kind": "unknown"}):
            with self.assertRaises(ValueError):
                hollow_playback(**args)

    def test_vessel_sections(self):
        for kind in PROFILES:
            for thickness in (4, 12, 30):
                vessel = Vessel(kind, thickness)
                polygons = vessel.polygons()
                self.assertEqual(len(polygons), vessel.sectors)
                for poly in polygons:
                    turns = [(poly[(i + 1) % 4] - poly[i]).cross(
                        poly[(i + 2) % 4] - poly[(i + 1) % 4]) for i in range(4)]
                    self.assertTrue(all(t < 0 for t in turns))
                self.assertEqual(vessel.groups([2, 5])[1], (2, 3, 4))
                with self.assertRaises(ValueError):
                    vessel.groups([0])
            sim = HollowSimulation(Vessel(kind), floor=None, gravity=0)
            for _ in range(60):
                sim.step()
            self.assertGreater(len(sim.groups), 1)
            self.assertTrue(all(b.mass > 0 and b.moment > 0 for b in sim.bodies.values()))

    def test_vessel_contact_at_rims_and_base(self):
        vessel = Vessel("bottle")
        left, _ = vessel.contact(-math.pi)
        right, _ = vessel.contact(math.pi)
        base, normal = vessel.contact(0)
        self.assertLess(left.x, 0)
        self.assertGreater(right.x, 0)
        self.assertAlmostEqual(left.y, right.y)
        self.assertGreater(base.y, 98)
        self.assertGreater(normal.y, .9)
