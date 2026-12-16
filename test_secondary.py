import math
import unittest

import pymunk as pm
from pymunk import Vec2d as V

from collisions import Collision
from impact import HZ, Impact
from playback import piece_pose
from secondary import MAX_DEPTH, MIN_AREA, Hit, Secondary, cut


def advance(sim, frames):
    for _ in range(frames):
        sim.step()


def totals(shapes):
    mass = angular = kinetic = 0
    first_moment = linear = V(0, 0)
    for shape in shapes:
        body = shape.body
        r = body.local_to_world(body.center_of_gravity)
        p = body.velocity * body.mass
        mass += body.mass
        first_moment += r * body.mass
        linear += p
        angular += body.moment * body.angular_velocity + r.cross(p)
        kinetic += (
            body.mass * body.velocity.length_squared
            + body.moment * body.angular_velocity**2
        ) / 2
    return mass, first_moment, linear, angular, kinetic


class CollisionTests(unittest.TestCase):
    def test_weak_and_strong(self):
        for kind, expected in [("pair", 2), ("floor", 1)]:
            for strong in [False, True]:
                sim = Collision(kind, strong)
                advance(sim, 2 * HZ)
                self.assertIsNotNone(sim.contact)
                records = sim.secondary.splits
                self.assertEqual(len(records), expected if strong else 0)
                for ev in records:
                    self.assertEqual(ev["kind"], kind)
                    self.assertEqual(ev["tick"], sim.contact)
                    self.assertGreaterEqual(ev["ratio"], 1)
                self.assertEqual(len(sim.secondary.live), expected + len(records))
                self.assertEqual(len(sim.space.bodies), len(sim.secondary.live))

    def test_rest_and_fast_tangent(self):
        sim = Collision("floor")
        b = sim.parts[0].body
        b.position = (300, 542)
        b.velocity = (900, 0)
        advance(sim, 100)
        self.assertEqual(sim.secondary.splits, [])

    def test_rigid_frame_transfer(self):
        for spin in (-12, 0, 14):
            space = pm.Space()
            body = pm.Body()
            body.angle = 0.682
            body.position = (433, 268)
            shape = pm.Poly(body, [(-40, -48), (57, -31), (80, 13), (3, 52), (-28, 29)])
            shape.density = 0.00065
            space.add(body, shape)
            body.velocity = (150, -209)
            body.angular_velocity = spin
            before = totals([shape])
            engine = Secondary(space)
            engine.reserve(1)
            parent = engine.register(shape, 0, "glass")
            hit = Hit(None, body.local_to_world((3, 52)), V(0, 1), 700, 3, 12000)
            cut_parts = cut(parent, hit)
            self.assertIsNotNone(cut_parts)
            world = [body.local_to_world(v) for v in shape.get_vertices()]
            engine._replace(parent, hit, cut_parts, 1)
            self.assertNotIn(body, space.bodies)
            self.assertEqual(len(space.bodies), 2)
            self.assertAlmostEqual(
                shape.area, sum(s.area for s in space.shapes), places=6
            )
            for v in world:
                self.assertLess(
                    min(p.point_query(v).distance for p in space.shapes), 1e-6
                )
            after = totals(space.shapes)
            for a, b in zip(before[:4], after[:4]):
                self.assertAlmostEqual(abs(a - b), 0, places=6)
            self.assertGreaterEqual(after[4] - before[4], -1e-6)
            self.assertLessEqual(after[4] - before[4], 0.035 * hit.available + 1e-6)

    def test_different_masses(self):
        sim = Collision("pair")
        sim.parts[0].density *= 12
        advance(sim, HZ)
        self.assertNotIn(0, [s["parent"] for s in sim.secondary.splits])
        self.assertIn(1, [s["parent"] for s in sim.secondary.splits])

    def test_limits(self):
        sim = Impact(mass=36)
        sim.secondary.limit = 5
        advance(sim, HZ * 2)
        self.assertEqual(len(sim.secondary.splits), 5)
        self.assertEqual(len({s["parent"] for s in sim.secondary.splits}), 5)

    def test_resting_shards_merge(self):
        sim = Impact(mass=36)
        advance(sim, HZ * 3)
        system = sim.secondary
        self.assertTrue(system.merges)
        groups = {}
        for piece in system.live.values():
            groups.setdefault(id(piece.shape.body), []).append(piece)
        merged = [g for g in groups.values() if len(g) > 1]
        self.assertTrue(merged)
        for group in merged:
            for piece in group:
                self.assertIsNotNone(piece.local)
                self.assertEqual(len(piece.local), 3)
            # Welded pieces keep their relative geometry as the body moves.
            body = group[0].shape.body
            first = piece_pose(body, group[0].local)
            for piece in group[1:]:
                now = piece_pose(body, piece.local)
                self.assertAlmostEqual(
                    math.hypot(now[0] - first[0], now[1] - first[1]),
                    math.hypot(
                        piece.local[0] - group[0].local[0],
                        piece.local[1] - group[0].local[1],
                    ),
                    delta=0.05,
                )

    def test_piece_pose_inside_merged_body(self):
        body = pm.Body()
        body.position = (120, 80)
        body.angle = 0.4
        x, y, angle = piece_pose(body, (15.0, -7.0, 0.25))
        where = body.local_to_world(V(15, -7))
        self.assertAlmostEqual(x, where.x, places=2)
        self.assertAlmostEqual(y, where.y, places=2)
        self.assertAlmostEqual(angle, 0.65, places=4)
        self.assertEqual(piece_pose(body, None), (120, 80, 0.4))

    def test_shard_history_and_area(self):
        sim = Impact(mass=36)
        advance(sim, HZ * 2)
        system = sim.secondary
        self.assertEqual({s["kind"] for s in system.splits}, {"pair", "floor"})
        self.assertEqual(
            {s["generation"] for s in system.splits}, set(range(1, MAX_DEPTH + 1))
        )
        self.assertTrue(all(c.shape.area >= MIN_AREA - 0.0001 for c in system.children))
        self.assertEqual(len(system.live), len(sim.detached) + len(system.splits))
        self.assertAlmostEqual(sum(s.area for s in system.live), 832 * 68, places=5)
        for p in system.live.values():
            self.assertGreater(p.shape.body.mass, 0)
            self.assertIn(p.shape.body, sim.space.bodies)


class ReplayTests(unittest.TestCase):
    def test_split_lifetimes(self):
        from lab import settings, simulate

        run = simulate(settings("mass=36&stack=45"))
        self.assertEqual(run["version"], 2)
        count = len(run["polys"])
        live = {i for _, i, _ in run["events"]}
        self.assertTrue(run["splits"])
        ends = {e["parent"]: e["tick"] for e in run["splits"]}
        for event in run["splits"]:
            live.remove(event["parent"])
            self.assertGreaterEqual(event["ratio"], 1)
            for child in event["children"]:
                self.assertNotIn(child, live)
                live.add(child)
                record = run["children"][child - count]
                self.assertEqual(record["id"], child)
                self.assertEqual(record["root"], event["root"])
                self.assertEqual(record["birth"], event["tick"])
                self.assertEqual(record["poses"][0][0], event["tick"])
                self.assertLess(
                    record["poses"][-1][0], ends.get(child, run["frames"][-1][0] + 1)
                )
        self.assertEqual(len(live), len(run["events"]) + len(run["splits"]))
        for row in run["frames"]:
            for slot, (_, root, _) in enumerate(run["events"][: len(row) // 3 - 1], 1):
                if root in ends and row[0] >= ends[root]:
                    self.assertEqual(row[slot * 3 : slot * 3 + 3], [0, 0, 0])

    def test_trial_controls(self):
        from lab import settings, simulate

        for query in (
            "trial=-1",
            "trial=5",
            "trial=1&stack=45",
            "secondary=2",
            "trial=2&material=plastic",
        ):
            with self.assertRaises(ValueError):
                settings(query)
        for trial in range(1, 5):
            q = f"trial={trial}"
            enabled = simulate(settings(q))
            disabled = simulate(settings(q + "&secondary=0"))
            self.assertEqual(enabled["contact"], disabled["contact"])
            self.assertFalse(disabled["splits"] or disabled["children"])
            self.assertEqual(len(enabled["splits"]), [0, 2, 0, 1][trial - 1])
