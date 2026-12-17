import importlib.util
import math
import unittest

from sphere3d import RADIUS, component_count, geodesic, sphere3d_playback, sphere_cells
from test_vessel3d import signed_volume


class SphereTests(unittest.TestCase):
    def test_closed_geodesic_cells_and_seams(self):
        for level, count in ((0, 20), (1, 80)):
            vertices, faces = geodesic(level)
            self.assertEqual(len(faces), count)
            self.assertTrue(all(abs(math.hypot(*v)-1) < 1e-9 for v in vertices))
            cells, edges, seams = sphere_cells(level)
            self.assertEqual(len(cells), count+1)
            self.assertEqual(len(edges), count*5//2)
            self.assertTrue(all(signed_volume(c) > 0 for c in cells))
            self.assertEqual(component_count(len(cells), edges, set()), 1)
            for edge, pair in zip(edges, seams):
                self.assertEqual(edge, tuple(c for c, _ in pair))
                points = []
                for c, f in pair:
                    points.append(sorted(tuple(round(cells[c].vertices[v][k] + cells[c].center[k], 8)
                                               for k in range(3)) for v in cells[c].faces[f]))
                self.assertEqual(points[0], points[1])
        for args in ((2, .6), (0, .1)):
            with self.assertRaises(ValueError):
                sphere_cells(*args)

    @unittest.skipUnless(importlib.util.find_spec("mujoco"), "optional MuJoCo is not installed")
    def test_drop_separates(self):
        data = sphere3d_playback()
        self.assertEqual(len(data["frames"]), 41)
        self.assertEqual(data["frames"][0]["groups"], 1)
        self.assertGreater(data["frames"][-1]["groups"], 1)
        for a, b in zip(data["frames"], data["frames"][1:]):
            self.assertLessEqual(set(a["broken"]), set(b["broken"]))
            self.assertTrue(all(math.isfinite(v) for p in b["poses"] for v in p))
        for kwargs in ({"height": 0}, {"speed": math.nan}, {"material": "unknown"}):
            with self.assertRaises(ValueError):
                sphere3d_playback(**kwargs)

    @unittest.skipUnless(importlib.util.find_spec("mujoco"), "optional MuJoCo is not installed")
    def test_free_fall_before_contact(self):
        data = sphere3d_playback(height=1.5, speed=2)
        frame = data["frames"][5]
        t, dt = 5 / data["fps"], .0005
        # MuJoCo's Euler position update includes one additional half step.
        expected = RADIUS + 1.5 - 2*t - .5*9.81*t*(t + dt)
        self.assertAlmostEqual(frame["poses"][0][2], expected, delta=3e-5)
        self.assertFalse(frame["broken"])

    @unittest.skipUnless(importlib.util.find_spec("mujoco"), "optional MuJoCo is not installed")
    def test_refined_drop(self):
        data = sphere3d_playback(level=1, height=1.5, speed=2, toughness=.5)
        self.assertEqual(len(data["cells"]), 81)
        self.assertEqual(len(data["frames"]), 41)
        self.assertGreater(data["frames"][-1]["groups"], 1)
        self.assertTrue(all(math.isfinite(v) for f in data["frames"] for p in f["poses"] for v in p))
