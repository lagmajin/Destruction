import math
import unittest

from hollow import Ring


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
