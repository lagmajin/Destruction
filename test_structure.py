import math
import unittest

from structure import Frame, Member, analyze, collapse_sequence, make_frame, structure_playback


class StructureTests(unittest.TestCase):
    def test_triangle_equilibrium(self):
        frame = Frame([(0, 0), (2, 0), (1, -1)],
                      [Member(0, 1, "beam", 1000, 100, 100),
                       Member(0, 2, "brace", 1000, 100, 100),
                       Member(1, 2, "brace", 1000, 100, 100)],
                      {0: (True, True), 1: (False, True)}, [(0, 0), (0, 0), (0, 10)], 0)
        result = analyze(frame)
        self.assertFalse(result["mechanism"])
        self.assertAlmostEqual(result["forces"][0], 5)
        for force in result["forces"][1:]:
            self.assertAlmostEqual(force, -10 / math.sqrt(2))
        self.assertTrue(analyze(frame, [0])["mechanism"])

    def test_redistribution_and_cascade(self):
        frame = make_frame("building")
        stages = collapse_sequence(frame, strength=.52)
        self.assertFalse(stages[0]["mechanism"])
        self.assertLess(max(stages[0]["ratios"]), 1)
        self.assertGreater(max(stages[1]["ratios"]), 1)
        self.assertGreater(len(stages), 2)
        self.assertTrue(stages[-1]["mechanism"])
        for a, b in zip(stages[1:], stages[2:]):
            self.assertTrue(set(a["removed"]) < set(b["removed"]))

    def test_support_loss_and_types(self):
        for kind in ("building", "bridge", "wall"):
            frame = make_frame(kind)
            stages = collapse_sequence(frame, strength=2, loss="support")
            self.assertEqual(len(stages[1]["released"]), 1)
            self.assertFalse(stages[0]["mechanism"])
            self.assertFalse(stages[1]["removed"])
        self.assertTrue(collapse_sequence(make_frame("bridge"), loss="support")[-1]["mechanism"])

    def test_playback_and_validation(self):
        data = structure_playback(kind="bridge", strength=.67)
        self.assertEqual(len(data["frames"]), 61)
        self.assertGreater(data["frames"][-1]["stage"], 0)
        for args in ({"kind": "unknown"}, {"strength": 0}, {"load_scale": math.nan}, {"loss": "x"}):
            with self.assertRaises(ValueError):
                structure_playback(**args)
