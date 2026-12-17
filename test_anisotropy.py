import math
import unittest

from pymunk import Vec2d as V

from fracture import Panel
from impact import Impact
from lab import settings


class AnisotropyTests(unittest.TestCase):
    def test_directional_travel_rotates(self):
        horizontal = Panel(7, "wood", 640)
        vertical = Panel(7, "wood", 640, 90)
        self.assertLess(horizontal.travel(V(100, 0)), horizontal.travel(V(0, 100)))
        self.assertAlmostEqual(horizontal.travel(V(100, 0)), vertical.travel(V(0, 100)))
        self.assertAlmostEqual(horizontal.travel(V(0, 100)), vertical.travel(V(100, 0)))

    def test_rotated_cells_remain_connected(self):
        for angle in (-90, -45, 0, 45, 90):
            panel = Panel(7, "wood", 640, angle)
            self.assertFalse(panel.unsupported(set()))
            self.assertEqual(len(panel.distances((640, 306))), len(panel.polys))
            self.assertAlmostEqual(sum(abs(sum(a.cross(b) for a, b in
                zip(poly, poly[1:] + poly[:1]))) / 2 for poly in panel.polys), 832 * 68)
        self.assertNotEqual(Panel(7, "wood", 640, 45).polys, Panel(7, "wood", 640).polys)

    def test_settings_and_simulation(self):
        params = settings("material=wood&grain_angle=45")
        self.assertEqual(params["grain_angle"], 45)
        self.assertAlmostEqual(Impact(material="wood", grain_angle=45).panel.grain_angle, math.pi / 4)
        self.assertNotIn("grain_angle", settings("grain_angle=0"))
        for query in ("material=glass&grain_angle=45", "material=wood&grain_angle=91",
                      "material=wood&grain_angle=45&stack=45"):
            with self.assertRaises(ValueError):
                settings(query)

    def test_full_query_and_grain_line(self):
        from render import grain_line

        query = ("material=wood&x=640&mass=24&velocity=0&seed=7&drops=1&stack=0"
                 "&gap=0&secondary=1&trial=0&grain_angle=45")
        self.assertEqual(settings(query)["grain_angle"], 45)
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        a, b = grain_line(square, math.pi / 2)
        self.assertAlmostEqual(a[0], 5)
        self.assertAlmostEqual(b[0], 5)
        self.assertAlmostEqual(abs(a[1] - b[1]), 10)
