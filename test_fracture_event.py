import json
import math
import unittest
from pathlib import Path
from fracture_event import cell_volume, cross, minus, release
from sphere3d import sphere_cells
from vessel3d import Cell


class Breakup(unittest.TestCase):
    def setUp(self):
        self.cells, self.edges, _ = sphere_cells()
        self.event = json.loads((Path(__file__).parent / 'examples/fracture-event.json').read_text())

    def run_event(self, **kwargs):
        return release(self.cells, self.edges, self.event | kwargs, mesh_id="sphere3d.level0.core0.6")

    def test_tetra(self):
        c = Cell((2, 4, 5), ((0,0,0), (1,0,0), (0,1,0), (0,0,1)),
                 ((0,1,2), (0,2,3), (0,3,1), (1,2,3)))
        v, p = cell_volume(c)
        self.assertAlmostEqual(v, 1/6)
        self.assertEqual(p, (2.25,4.25,5.25))

    def test_conservation(self):
        base, = self.run_event(broken_edges=[0], separation_j=0)
        self.assertAlmostEqual(base.mass_kg, 2500*.075**3*5*(3+math.sqrt(5))/12 *
                               (4/math.sqrt(10+2*math.sqrt(5)))**3)
        for pieces, n in [(self.run_event(), 21),
                          (self.run_event(broken_edges=[i for i,e in enumerate(self.edges) if 1 in e]), 2)]:
            self.assertEqual(len(pieces), n)
            self.assertEqual(sorted(i for p in pieces for i in p.cell_ids), list(range(21)))
            self.assertAlmostEqual(sum(p.mass_kg for p in pieces), base.mass_kg, places=13)
            for k in range(3):
                self.assertAlmostEqual(sum(p.mass_kg*minus(p.velocity_m_s, base.velocity_m_s)[k]
                                           for p in pieces), 0, places=13)
                self.assertAlmostEqual(sum(p.mass_kg*cross(p.center_m, p.velocity_m_s)[k] for p in pieces),
                                       base.mass_kg*cross(base.center_m, base.velocity_m_s)[k], places=13)
            energy = sum(.5*p.mass_kg*math.dist(p.velocity_m_s, base.velocity_m_s)**2 for p in pieces)
            self.assertAlmostEqual(energy, self.event["separation_j"], places=13)

    def test_bad_data(self):
        for data in [dict(broken_edges=[]),dict(mesh_id="other"),dict(separation_j=-1),
                     dict(density_kg_m3=0),dict(velocity_m_s=[0,1,math.nan]),dict(time_s=-1),
                     dict(broken_edges=[0,0]),dict(broken_edges=[50]),dict(broken_edges=[False])]:
            with self.assertRaises(ValueError):
                self.run_event(**data)
