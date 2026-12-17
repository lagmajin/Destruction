import importlib.util
import math
import unittest

from vessel3d import PROFILES, VesselSimulation, seam_faces, vessel_mesh, wave_edges


def signed_volume(cell):
    def triple(a, b, c):
        return (a[0] * (b[1] * c[2] - b[2] * c[1])
                + a[1] * (b[2] * c[0] - b[0] * c[2])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return sum(triple(cell.vertices[f[0]], cell.vertices[f[k]], cell.vertices[f[k + 1]]) / 6
               for f in cell.faces for k in range(1, len(f) - 1))


class VesselMeshTests(unittest.TestCase):
    def test_closed_cells_and_connected_graph(self):
        for kind in PROFILES:
            cells, edges = vessel_mesh(kind)
            self.assertEqual(len(cells), 60)
            self.assertTrue(all(signed_volume(c) > 0 for c in cells))
            self.assertEqual(len(edges), len(set(tuple(sorted(e)) for e in edges)))
            self.assertEqual(len(wave_edges(cells, edges, 0, 1)), 0)
            weak = wave_edges(cells, edges, 0, 2)
            strong = wave_edges(cells, edges, 0, 10)
            self.assertTrue(set(i for _, i in weak) < set(i for _, i in strong))
        for args in (("unknown", .009), ("cup", 0), ("cup", math.nan)):
            with self.assertRaises(ValueError):
                vessel_mesh(*args)

    def test_seam_faces_reference_neighboring_cells(self):
        cells, edges = vessel_mesh()
        seams = seam_faces(edges)
        self.assertEqual(len(seams), len(edges))
        for edge, pair in zip(edges, seams):
            self.assertEqual(edge, tuple(cell for cell, _ in pair))
            for cell, face in pair:
                self.assertLess(face, len(cells[cell].faces))
        with self.assertRaises(ValueError):
            seam_faces([(0, 7)])

    @unittest.skipUnless(importlib.util.find_spec("mujoco"), "optional MuJoCo is not installed")
    def test_impact_direction_and_height(self):
        for height in (.04, .12, .20):
            for angle in (0, 90, 180, 270, 360):
                sim = VesselSimulation(kind="bottle", height=height, azimuth=angle)
                joint = sim.mj.mj_name2id(sim.model, sim.mj.mjtObj.mjOBJ_JOINT, "balljoint")
                start = sim.model.jnt_qposadr[joint]
                velocity = sim.model.jnt_dofadr[joint]
                x, y, z = sim.data.qpos[start:start + 3]
                vx, vy = sim.data.qvel[velocity:velocity + 2]
                self.assertAlmostEqual(z, height)
                self.assertLess(x * vx + y * vy, 0)
                self.assertAlmostEqual(math.hypot(vx, vy), 4)
        for kwargs in ({"height": 0}, {"height": math.nan}, {"azimuth": -1}, {"azimuth": 361}):
            with self.assertRaises(ValueError):
                VesselSimulation(**kwargs)

    @unittest.skipUnless(importlib.util.find_spec("mujoco"), "optional MuJoCo is not installed")
    def test_contact_and_thickness(self):
        for thickness, should_break in ((.009, True), (.020, False)):
            sim = VesselSimulation(thickness=thickness, speed=4)
            for _ in range(500):
                sim.step()
            self.assertTrue(sim.strikes)
            self.assertEqual(bool(sim.broken), should_break)
            self.assertTrue(sim.np.isfinite(sim.data.qpos).all())
            self.assertTrue(all(sim.data.eq_active[i] == 0 for i in sim.broken))
            for pose in sim.poses():
                self.assertAlmostEqual(sum(x * x for x in pose[3:]), 1, places=4)

    @unittest.skipUnless(importlib.util.find_spec("mujoco"), "optional MuJoCo is not installed")
    def test_reaction_failure(self):
        for thickness, expected in ((.004, True), (.020, False)):
            sim = VesselSimulation(thickness=thickness, speed=4, failure_model="load", toughness=.5)
            peak = 0
            for _ in range(500):
                sim.step()
                peak = max(peak, float(max(sim.load_ratios)))
            self.assertGreater(peak, 0)
            self.assertEqual(bool(sim.broken), expected)
            self.assertEqual(bool(sim.load_failures), expected)
            self.assertFalse(sim.pending)
            self.assertTrue(all(sim.data.eq_active[i] == 0 for i in sim.broken))
            self.assertTrue(sim.np.isfinite(sim.data.qpos).all())
        for kwargs in ({"failure_model": "unknown"}, {"toughness": 0}, {"toughness": math.nan}):
            with self.assertRaises(ValueError):
                VesselSimulation(**kwargs)
