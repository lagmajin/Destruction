import unittest

from crack_network import crack_junctions, crack_network
from impact import Impact


def seam(tick, a, b):
    return tick - 1, tick, a, b, 0, 1


class CrackNetworkTests(unittest.TestCase):
    def test_join_and_closure(self):
        a, b, c, d, e = (0, 0), (1, 0), (2, 0), (3, 0), (1, 1)
        cracks = [seam(1, a, b), seam(2, c, d), seam(3, b, c),
                  seam(4, b, e), seam(5, e, c), seam(6, b, a)]
        result = crack_network(cracks)
        self.assertEqual(result["segments"], 5)
        self.assertEqual(result["components"], 1)
        self.assertEqual(result["tips"], 2)
        self.assertEqual(result["junctions"], [b, c])
        self.assertEqual(result["joins"], [(3, b, c)])
        self.assertEqual(len(result["closures"]), 1)
        self.assertEqual(result, crack_network(reversed(cracks)))

    def test_real_panel(self):
        sim = Impact(mass=12)
        for _ in range(450):
            sim.step()
        result = crack_network(sim.cracks)
        self.assertEqual(result["segments"], len(sim.cracks))
        self.assertGreater(len(result["junctions"]), 0)
        self.assertGreaterEqual(result["components"], 1)
        self.assertTrue(all(t <= sim.tick for t, *_ in result["joins"]))

    def test_seams_grow_away_from_impact(self):
        panel = Impact().panel
        for x in (320, 640, 940):
            cracks = panel.cracks(x, 1.4, 0, 480)
            self.assertTrue(cracks)
            distance = lambda p: (p[0] - x) ** 2 + (p[1] - 306) ** 2
            for start, end, a, b, *_ in cracks:
                self.assertLessEqual(distance(a), distance(b))
                self.assertGreater(end, start)

    def test_junction_arrival_and_duplicate_edges(self):
        a, b, c, d = (0, 0), (1, 0), (2, 0), (1, 1)
        cracks = [seam(3, a, b), seam(5, b, c), seam(7, d, b), seam(8, b, a)]
        self.assertEqual(crack_junctions(cracks), [(b, [(3, 0, 1), (4, 0, 1), (7, 0, 1)])])

    def test_playback_contains_junctions(self):
        from lab import settings, simulate

        data = simulate(settings("mass=12"))
        self.assertTrue(data["crackJunctions"])
        for point, arms in data["crackJunctions"]:
            self.assertEqual(len(point), 2)
            self.assertGreaterEqual(len(arms), 3)
            self.assertTrue(all(0 <= i < len(data["polys"]) and 0 <= j < len(data["polys"])
                                for _, i, j in arms))
