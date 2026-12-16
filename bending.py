"""Planar beam approximation with yielding rotary joints and sliding end supports."""

import math

import pymunk as pm

from ball_damage import BallDamage
from impact import HZ


def _damped(body, gravity, damping, dt):
    pm.Body.update_velocity(body, gravity * 0.15, math.exp(-5 * dt), dt)


class Beam:
    def __init__(self, *, mass=24, x=640, velocity=0, yield_angle=0.05):
        if not 300 <= x <= 980 or not 1 <= mass <= 120 or not 0 <= velocity <= 800:
            raise ValueError("unsupported drop")
        if not 0 < yield_angle <= math.pi:
            raise ValueError("unsupported angular limit")
        self.space = s = pm.Space()
        s.iterations = 50
        s.gravity = (0, 1250)
        self.tick = 0
        self.contact = None
        self.yield_angle = yield_angle
        # A hinge that keeps yielding past this plastic rotation tears apart.
        self.rupture_angle = yield_angle * 6
        self.blocks = [
            (0, 642, 1280, 720),
            (185, 374, 274, 642),
            (1006, 374, 1095, 642),
        ]
        for a, b, c, d in self.blocks:
            shape = pm.Poly(s.static_body, [(a, b), (c, b), (c, d), (a, d)])
            if b == 374:
                shape.filter = pm.ShapeFilter(group=1)
            shape.friction = 0.3
            s.add(shape)
        self.surface = BallDamage()
        self.ball = pm.Body(mass, pm.moment_for_circle(mass, 0, 48))
        self.ball.position = (x, 81)
        self.ball.velocity = (0, velocity)
        ball = pm.Circle(self.ball, 48)
        ball.elasticity = 0.4
        ball.friction = 0.35
        self.circle = ball
        self.segments = []
        self.joints = []
        self.links = []
        self.plastic = []
        self.width = 32
        self.thickness = 18
        for i in range(26):
            dims = (self.width, self.thickness)
            body = pm.Body(1, pm.moment_for_box(1, dims))
            body.velocity_func = _damped
            body.position = (240 + self.width * i, 365)
            shape = pm.Poly.create_box(body, dims)
            shape.elasticity = 0.32
            shape.friction = 0.3
            shape.filter = pm.ShapeFilter(group=1)
            s.add(body, shape)
            if i:
                prev = self.segments[-1]
                pin = pm.PivotJoint(prev, body, (16, 0), (-16, 0))
                spring = pm.DampedRotarySpring(prev, body, 0, 180000000, 90000)
                stop = pm.RotaryLimitJoint(prev, body, -0.45, 0.45)
                s.add(pin, spring, stop)
                self.joints.append(spring)
                self.links.append((pin, spring, stop))
                self.plastic.append(0.0)
            self.segments.append(body)
        # A pin on the left and an end slider admit geometric shortening.
        s.add(pm.PivotJoint(s.static_body, self.segments[0], (240, 365)))
        s.add(
            pm.GrooveJoint(
                s.static_body, self.segments[-1], (840, 365), (1040, 365), (0, 0)
            )
        )
        # Equilibrate the sheet under its own weight before dropping the ball.
        for _ in range(2 * HZ):
            self._integrate()
        self.reference = self.profile()
        self.unload = HZ * 3 // 2
        s.add(self.ball, ball)
        s.on_collision(1, 2, begin=self._contact)
        ball.collision_type = 1
        for body in self.segments:
            for shape in body.shapes:
                shape.collision_type = 2

    def _contact(self, arbiter, space, data):
        if self.contact is None:
            self.contact = self.tick

    def _integrate(self):
        for _ in range(4):
            self.space.step(1 / (4 * HZ))
        for k, joint in enumerate(self.joints):
            if joint is None:
                continue
            # Chipmunk defines the relative angle as A minus B.
            delta = joint.a.angle - joint.b.angle - joint.rest_angle
            excess = abs(delta) - self.yield_angle
            if excess > 0:
                joint.rest_angle += math.copysign(excess * 0.28, delta)
                self.plastic[k] += excess * 0.28
                # Fully yielded hinges separate, leaving two free halves.
                if self.plastic[k] > self.rupture_angle:
                    self.space.remove(*self.links[k])
                    self.joints[k] = None

    def step(self):
        if self.tick == self.unload:
            self.space.remove(self.circle, self.ball)
        expected = self.ball.velocity + self.space.gravity / HZ
        self._integrate()
        if self.tick < self.unload:
            self.surface.observe(self.ball, self.tick + 1, expected)
        self.tick += 1

    def displacement(self):
        return self.profile()[13][1] - self.reference[13][1]

    def profile(self):
        return [tuple(s.local_to_world((-16, 0))) for s in self.segments] + [
            tuple(self.segments[-1].local_to_world((16, 0)))
        ]


def beam_playback(params, stride):
    sim = Beam(
        mass=params["mass"], yield_angle=3 if params["material"] == "elastic" else 0.045
    )
    angles = []
    frames = []
    profiles = []
    hinges = []
    for tick in range(4 * HZ + 1):
        if tick % stride == 0 or tick == 4 * HZ:
            angles.append(round(sim.ball.angle, 5))
            frames.append(
                [tick, round(sim.ball.position.x, 2), round(sim.ball.position.y, 2)]
            )
            profiles.append([[round(x, 2), round(y, 2)] for x, y in sim.profile()])
            # Joints that yielded and stayed bent. A torn joint is None.
            hinges.append(
                [
                    j
                    for j, joint in enumerate(sim.joints)
                    if joint is not None and abs(joint.rest_angle) > 0.002
                ]
            )
        if tick < 4 * HZ:
            sim.step()
    return {
        "version": 1,
        "params": params,
        "ballAngles": angles,
        "ballCracks": sim.surface.cracks,
        "frames": frames,
        "profiles": profiles,
        "hinges": hinges,
        "unload": sim.unload,
        "markers": [sim.contact, sim.unload],
        "contact": sim.contact,
        "hits": [{"tick": sim.contact}],
        "blocks": [sim.blocks[0]],
        "height": 720,
        "hz": HZ,
        "polys": [],
        "events": [],
        "levels": [],
        "tiles": [],
        "cracks": [],
        "centers": [],
    }
