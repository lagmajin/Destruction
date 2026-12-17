import unittest

import pymunk as pm

from airborne import FrictionEvents, friction_work
from secondary import FLOOR, Secondary


class AirborneTests(unittest.TestCase):
    def test_work_and_rate_limit(self):
        v = pm.Vec2d
        self.assertEqual(friction_work(v(3, 5), v(10, 0), v(0, 1)), 30)
        self.assertEqual(friction_work(v(0, 5), v(10, 0), v(0, 1)), 0)
        events = FrictionEvents(threshold=10, limit=2, interval=12)
        for tick in range(40):
            events.observe(tick, (1, 2), 1, (0, 0), 4, 20)
        self.assertEqual(len(events.events), 2)
        self.assertGreaterEqual(events.events[1]["tick"] - events.events[0]["tick"], 12)

    def test_sliding_contact_emits(self):
        space = pm.Space()
        space.gravity = (0, 750)
        secondary = Secondary(space)
        floor = pm.Segment(space.static_body, (-1000, 100), (1000, 100), 0)
        floor.collision_type, floor.friction = FLOOR, 1
        space.add(floor)
        body = pm.Body(5, pm.moment_for_box(5, (20, 20)))
        body.position, body.velocity = (0, 89), (500, 0)
        shape = pm.Poly.create_box(body, (20, 20))
        shape.friction = 1
        space.add(body, shape)
        secondary.register(shape, 0, "concrete")
        for tick in range(120):
            space.step(1 / 480)
            secondary.finish(tick + 1)
        self.assertTrue(secondary.friction.events)
        self.assertTrue(all(e["root"] == 0 for e in secondary.friction.events))
