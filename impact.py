"""2D brittle bridge demo. Units are pixels and seconds, positive y down."""

import math

import pymunk as pm

from ball_damage import BallDamage
from fracture import Panel, cells
from secondary import FLOOR, Secondary

__all__ = ["HZ", "Impact", "cells"]

HZ = 480
# A separated cell leaves away from the contact point with a velocity set by
# the wave amplitude that reached it.
EJECT_SPEED = 55.0  # px/s per unit amplitude
EJECT_MAX = 160.0  # px/s


class Impact:
    def __init__(
        self,
        seed=7,
        threshold=None,
        *,
        material="glass",
        x=640,
        mass=24,
        velocity=0,
        drops=1,
        secondary=True,
        drag=0.0,
        grain_angle=0,
    ):
        if not 300 <= x <= 980 or not 1 <= mass <= 120 or not 0 <= velocity <= 800:
            raise ValueError("x, mass or velocity outside supported range")
        if type(drops) is not int or not 1 <= drops <= 8:
            raise ValueError("drops must be an integer from 1 to 8")
        self.drops = drops
        self.origin = (x, 81)
        self.velocity = velocity
        self.hits = []
        self.returns = []
        self.armed = False
        self.local_load = {}
        self.damage = 0
        self.material = material
        self.panel = Panel(seed, material, x, grain_angle)
        self.spec = self.panel.spec
        self.tick = 0
        self.contact = None
        self.events = []
        self.cracks = []
        self.detached = set()
        self.arrival = {}
        # Instantaneous amplitude field of each hit or rebound, for the overlay.
        self.fields = []
        self.wave_origin = pm.Vec2d(x, 306)
        self.schedule = {}
        self.rupture = {}
        self.space = s = pm.Space()
        self.secondary = Secondary(s, drag=drag) if secondary else None
        if self.secondary:
            self.secondary.reserve(len(self.panel.polys))
        s.gravity = (0, 1250)
        s.iterations = 24
        self.threshold = self.spec.threshold if threshold is None else threshold
        if not self.threshold > 0:
            raise ValueError("threshold must be positive")
        self.blocks = [
            (0, 642, 1280, 720),
            (185, 374, 274, 642),
            (1006, 374, 1095, 642),
        ]
        for left, y, r, b in self.blocks:
            wall = pm.Poly(s.static_body, [(left, y), (r, y), (r, b), (left, b)])
            if left == 0:
                wall.collision_type = FLOOR
            wall.friction = 0.85
            wall.elasticity = 0.52
            s.add(wall)
        self.surface = BallDamage()
        self.ball = pm.Body(mass, pm.moment_for_circle(mass, 0, 48))
        self.ball.position = self.origin
        self.ball.velocity = (0, velocity)
        circle = pm.Circle(self.ball, 48)
        circle.elasticity = 0.78
        circle.friction = 0.5
        s.add(self.ball, circle)
        self.parts = []
        self.broken = False
        for poly, center in zip(self.panel.polys, self.panel.centers):
            body = pm.Body(body_type=pm.Body.KINEMATIC)
            body.position = center
            shape = pm.Poly(body, [v - body.position for v in poly])
            shape.friction = self.spec.friction
            shape.elasticity = self.spec.bounce
            s.add(body, shape)
            self.parts.append(shape)
        self.indices = {shape: i for i, shape in enumerate(self.parts)}

    def _strike(self):
        self.contact = self.tick
        self.first_point = pm.Vec2d(self.ball.position.x, 306)
        energy = self.ball.mass / 24 * (self.ball.velocity.y / self.threshold) ** 2
        self.armed = False
        self.local_load.clear()
        # Same-point cyclic test. Only controlled releases count as new trials.
        ratio = energy / (1 - self.damage)
        self.hits.append(
            {"tick": self.tick, "energy": energy, "damage": self.damage, "ratio": ratio}
        )
        old = {tuple(sorted(c[2:4])) for c in self.cracks}
        self.wave_origin = pm.Vec2d(self.ball.position.x, 306)
        # Solve the wave once and share it between the display and separation.
        parents = {}
        field = self.panel.wave(self.wave_origin, ratio, parents=parents)
        self.fields.append(
            {"tick": self.tick, "kind": "hit", "amps": {i: amp for i, (_, amp) in field.items()}}
        )
        for crack in self.panel.cracks(
            self.ball.position.x, ratio, self.tick, HZ, field=field, parents=parents
        ):
            key = tuple(sorted(crack[2:4]))
            if key not in old:
                self.cracks.append(crack)
                old.add(key)
        # Even a wave that cannot separate a cell on its own deposits the
        # part of its amplitude near the local strength.
        self._deposit(field, 53)
        if ratio < 1:
            self.damage = min(0.95, self.damage + 0.125 * energy**2)
        else:
            self.broken = True

    def _deposit(self, field, delay_ref):
        """Store one wave's amplitude per cell and schedule finished cells.

        A cell separates once its accumulated amplitude reaches 1. With an
        arrival amplitude A and stored damage H, separation needs H + A >= 1
        and the arrival leaves H' = H + max(0, A - 0.9) behind. Only arrivals
        within 10% of the local strength store damage, so weak elastic waves
        leave none and the stored value stays close to the actual excess.
        """
        for i, (cost, amp) in field.items():
            if i in self.detached:
                continue
            held = self.rupture.get(i, 0.0)
            if held + amp >= 1:
                delay = math.ceil(max(0, cost - delay_ref) * HZ / self.spec.wave)
                self.schedule.setdefault(self.tick + delay, []).append(i)
            # Only arrivals near the local strength leave lasting damage.
            self.rupture[i] = held + max(0.0, amp - .9)
            self.arrival[i] = max(self.arrival.get(i, 0.0), amp)

    def _check_return(self):
        """Rearm only after the ball has cleared all still-bonded cells."""
        if len(self.detached) == len(self.parts):
            return
        center = self.ball.position
        v = self.ball.velocity
        if not self.armed:
            if self.tick == self.contact + 1:
                return
            near = self.space.point_query(center, 50, pm.ShapeFilter())
            if not any(
                q.shape in self.indices and self.indices[q.shape] not in self.detached
                for q in near
            ):
                self.armed = True
            return
        if center.y < 250 or center.y > 432:
            return
        # Use the same drift step as Chipmunk. Only count inward normal speed.
        contacts = []
        for q in self.space.point_query(center + v / HZ, 48, pm.ShapeFilter()):
            i = self.indices.get(q.shape)
            if i is not None and i not in self.detached:
                contacts.append((-v.dot(q.gradient), i, q.point))
        if not contacts:
            return
        self.armed = False
        speed, i, point = max(contacts)
        if speed < 30:
            return
        energy = self.ball.mass / 24 * (speed / self.threshold) ** 2
        # Exposed rims retain less strength. Intact cells outside the contact
        # patch do not inherit the full damage of the original hit.
        rim = any(j in self.detached for j in self.panel.neighbors[i])
        distance = point.get_distance(self.first_point)
        prior = self.hits[-1]["ratio"] * math.exp(-((distance / 65) ** 2))
        preload = self.local_load.get(i, min(0.95, prior) if self.cracks else 0)
        if rim:
            preload = max(preload, 0.94)
        total = preload + energy
        self.local_load[i] = min(0.98, total)
        self.returns.append(
            {
                "tick": self.tick,
                "drop": len(self.hits),
                "x": point.x,
                "y": point.y,
                "speed": speed,
                "energy": energy,
                "preload": preload,
                "first": len(self.events),
                "failed": total >= 1,
            }
        )
        if total < 1:
            return
        self.broken = True
        # The rebound drives the same stress wave as the first hit, so it
        # completes cells that earlier arrivals left partially damaged.
        self.wave_origin = point
        field = self.panel.wave(point, total, root=i, exclude=self.detached)
        self.fields.append(
            {
                "tick": self.tick,
                "kind": "return",
                "amps": {j: amp for j, (_, amp) in field.items()},
            }
        )
        self._deposit(field, 0)

    def _release(self, indices, cause):
        for i in indices:
            if i in self.detached:
                continue
            self.detached.add(i)
            shape = self.parts[i]
            shape.body.body_type = pm.Body.DYNAMIC
            shape.density = self.spec.density
            if cause == "wave":
                self._eject(i, shape)
            if self.secondary:
                self.secondary.register(shape, i, self.material)
            self.events.append((self.tick, i, cause))

    def _eject(self, i, shape):
        """Kick a cell away from the contact with the wave's amplitude."""
        amp = self.arrival.get(i, 0.0)
        if amp <= 0:
            return
        body = shape.body
        out = body.position - self.wave_origin
        out = pm.Vec2d(0, 1) if out.length < 1e-6 else out.normalized()
        body.velocity += out * min(EJECT_MAX, EJECT_SPEED * amp)

    @property
    def duration(self):
        # End the repeated-drop test after the first separation and allow settling.
        trials = len(self.hits) if self.broken else self.drops
        return 3 * HZ + (trials - 1) * HZ

    def step(self):
        if (
            not self.broken
            and self.contact is not None
            and len(self.hits) < self.drops
            and self.tick == len(self.hits) * HZ
        ):
            self.ball.position = self.origin
            self.ball.velocity = (0, self.velocity)
            self.ball.angular_velocity = 0
            self.contact = None
        if (
            self.contact is None
            and self.ball.position.y + 48 + self.ball.velocity.y / HZ >= 306
        ):
            self._strike()
        elif self.contact is not None:
            self._check_return()
        if self.tick in self.schedule:
            self._release(self.schedule.pop(self.tick), "wave")
            self._release(sorted(self.panel.unsupported(self.detached)), "support")
        expected = self.ball.velocity + self.space.gravity / HZ
        self.space.step(1 / HZ)
        self.surface.observe(self.ball, self.tick + 1, expected)
        self.tick += 1
        if self.secondary:
            self.secondary.finish(self.tick)


if __name__ == "__main__":
    demo = Impact()
    assert abs(sum(p.area for p in demo.parts) - 832 * 68) < 0.01
    for i in range(1440):
        demo.step()
        if i == 200:
            assert not demo.broken
        if i == 320:
            assert demo.broken
    assert sum(p.body.position.y > 550 for p in demo.secondary.live) > 50
    assert 550 < demo.ball.position.y < 600
    weak = Impact(threshold=900)
    for _ in range(300):
        weak.step()
    assert not weak.broken and weak.ball.velocity.y < 0
    print("PASS", len(demo.parts))
