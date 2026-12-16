import unittest

from cascade import HZ, Cascade


class CascadeTests(unittest.TestCase):
    def test_no_contact_no_release(self):
        sim = Cascade(mass=8)
        for _ in range(2 * HZ):
            sim.step()
        self.assertFalse(sim.events)
        for layer in sim.lower:
            self.assertFalse(layer.contacts)
            self.assertFalse(layer.events)

    def test_transmitted_impulse(self):
        for resilience, expected in [(0.45, True), (1, False)]:
            sim = Cascade(resilience=resilience)
            for _ in range(3 * HZ):
                sim.step()
            upper, lower = sim.lower
            self.assertLess(sim.events[0][0], upper.contacts[0][0])
            self.assertEqual(upper.contacts[0][-1], "debris")
            self.assertLess(upper.contacts[0][0], upper.events[0][0])
            self.assertLess(upper.events[0][0], lower.contacts[0][0])
            self.assertEqual(bool(lower.events), expected)
            if expected:
                self.assertLess(lower.contacts[0][0], lower.events[0][0])
            for layer in sim.lower:
                self.assertEqual(len(layer.events), len(layer.detached))
                self.assertFalse(layer.panel.unsupported(layer.detached))
