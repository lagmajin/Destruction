"""Planar ductile plate experiment using a plastic spring lattice."""

from dataclasses import dataclass
import math

import pymunk as pm
from pymunk import Vec2d as V


def plate_gravity(body, gravity, damping, dt):
    # Reduced self-weight keeps the reference beam legible before impact.
    pm.Body.update_velocity(body, gravity * .15, damping, dt)


@dataclass
class Link:
    a: int
    b: int
    spring: object
    rotation: object
    initial: float
    plastic: float = 0.0
    stretch: float = 0.0
    turn: float = 0.0
    broken: bool = False


class DuctilePlate:
    """A deformable lattice with permanent extension and angular yielding.

    Cells remain rigid. Springs carry elastic force, while their rest lengths
    and angles change after yield. Accumulated plastic deformation tears links.
    """

    def __init__(self, *, mass=24, velocity=0, yield_strain=.06, tear=.5, hz=480):
        if not all(math.isfinite(v) for v in (mass, velocity, yield_strain, tear, hz)) or not (
            1 <= mass <= 120 and 0 <= velocity <= 800 and .01 <= yield_strain <= .2
            and .1 <= tear <= 2 and hz > 0
        ):
            raise ValueError("invalid ductile plate parameters")
        self.hz, self.yield_strain, self.tear = hz, yield_strain, tear
        self.space = pm.Space()
        self.space.gravity = (0, 750)
        self.space.iterations = 30
        self.tick = 0
        self.columns, self.rows = 20, 3
        self.width, self.height = 22, 14
        self.cells, self.links, self.failures = [], [], []
        for row in range(self.rows):
            for col in range(self.columns):
                m = self.width * self.height * .0015
                body = pm.Body(m, pm.moment_for_box(m, (self.width, self.height)))
                body.velocity_func = plate_gravity
                body.position = ((col - 9.5) * self.width, (row - 1) * self.height)
                shape = pm.Poly.create_box(body, (self.width * .88, self.height * .88))
                shape.friction, shape.elasticity = .6, .1
                self.space.add(body, shape)
                self.cells.append(body)
        for row in range(self.rows):
            for col in range(self.columns):
                i = row * self.columns + col
                if col + 1 < self.columns:
                    self._link(i, i + 1, 1)
                if row + 1 < self.rows:
                    self._link(i, i + self.columns, 1)
                    if col + 1 < self.columns:
                        self._link(i, i + self.columns + 1, .45)
                        self._link(i + 1, i + self.columns, .45)
        left, right = self.cells[2 * self.columns], self.cells[-1]
        self.space.add(pm.PivotJoint(self.space.static_body, left, left.position))
        x, y = right.position
        self.space.add(pm.GrooveJoint(self.space.static_body, right, (x - 20, y), (x + 20, y), (0, 0)))
        self.ball = pm.Body(mass, pm.moment_for_circle(mass, 0, 20))
        self.ball.position, self.ball.velocity = (0, -170), (0, velocity)
        shape = pm.Circle(self.ball, 20)
        shape.friction, shape.elasticity = .5, .2
        self.space.add(self.ball, shape)
        self.ball_shape = shape
        floor = pm.Segment(self.space.static_body, (-1200, 300), (1200, 300), 1)
        floor.friction, floor.elasticity = .8, .3
        self.space.add(floor)
        self.unloaded = False

    def _link(self, a, b, scale):
        first, second = self.cells[a], self.cells[b]
        length = first.position.get_distance(second.position)
        spring = pm.DampedSpring(first, second, (0, 0), (0, 0), length, 30000 * scale, 35 * scale)
        rotation = pm.DampedRotarySpring(first, second, 0, 200000 * scale, 80 * scale)
        self.space.add(spring, rotation)
        self.links.append(Link(a, b, spring, rotation, length))

    def step(self):
        self.space.step(1 / self.hz)
        self.tick += 1
        for link in self.links:
            if link.broken:
                continue
            a, b = self.cells[link.a], self.cells[link.b]
            length = a.position.get_distance(b.position)
            strain = (length - link.spring.rest_length) / link.initial
            if abs(strain) > self.yield_strain:
                change = (abs(strain) - self.yield_strain) * math.copysign(link.initial, strain)
                link.spring.rest_length += change
                link.plastic += abs(change) / link.initial
                if change > 0:
                    link.stretch += change / link.initial
            angle = b.angle - a.angle - link.rotation.rest_angle
            if abs(angle) > self.yield_strain * 2:
                change = (abs(angle) - self.yield_strain * 2) * math.copysign(1, angle)
                link.rotation.rest_angle += change
                link.turn += abs(change)
            # Compression dents the lattice. Tension and bending drive tears.
            if link.stretch + link.turn >= self.tear or length > link.initial * 2.5:
                link.broken = True
                self.space.remove(link.spring, link.rotation)
                self.failures.append((self.tick, link.a, link.b))
        # Remove the striker after the impact so residual deformation is visible.
        if not self.unloaded and self.tick >= round(self.hz * 1.35):
            self.space.remove(self.ball_shape, self.ball)
            self.unloaded = True

    def polygons(self):
        w, h = self.width / 2, self.height / 2
        local = (V(-w, -h), V(w, -h), V(w, h), V(-w, h))
        return [[body.local_to_world(p) for p in local] for body in self.cells]


def ductile_playback(*, mass=24, velocity=0, yield_strain=.06, tear=.5):
    if not all(math.isfinite(v) for v in (mass, velocity, yield_strain, tear)):
        raise ValueError("parameters must be finite")
    sim = DuctilePlate(mass=mass, velocity=velocity, yield_strain=yield_strain, tear=tear)
    frames = []
    for tick in range(961):
        if tick % 16 == 0:
            heat = [0.0] * len(sim.cells)
            for link in sim.links:
                value = min(1, (link.plastic + link.turn) / tear)
                heat[link.a] = max(heat[link.a], value)
                heat[link.b] = max(heat[link.b], value)
            frames.append({
                "polygons": [[[round(p.x, 2), round(p.y, 2)] for p in poly]
                             for poly in sim.polygons()],
                "plastic": [round(v, 3) for v in heat],
                "broken": [(l.a, l.b) for l in sim.links if l.broken],
                "ball": None if sim.unloaded else [round(sim.ball.position.x, 2),
                                                   round(sim.ball.position.y, 2)],
            })
        if tick < 960:
            sim.step()
    return {"fps": 30, "frames": frames, "columns": sim.columns,
            "params": {"mass": mass, "velocity": velocity, "yield_strain": yield_strain, "tear": tear}}
