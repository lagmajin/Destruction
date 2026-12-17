"""Planar laminated beam with breakable intralayer and interface bonds."""

from dataclasses import dataclass
import math

import pymunk as pm
from pymunk import Vec2d as V


@dataclass(frozen=True)
class Ply:
    name: str
    density: float
    force: float
    bending: float


PLIES = {
    "glass": Ply("glass", .0015, 4500, 18000),
    "polymer": Ply("polymer", .0011, 2200, 9000),
    "wood": Ply("wood", .0008, 3500, 16000),
    "crosswood": Ply("crosswood", .0008, 1800, 8000),
    "concrete": Ply("concrete", .0020, 3200, 13000),
    "steel": Ply("steel", .0075, 18000, 65000),
}
LAYUPS = {
    "laminated_glass": ("glass", "polymer", "glass"),
    "plywood": ("wood", "crosswood", "wood"),
    "reinforced": ("concrete", "concrete", "steel"),
}


@dataclass
class Bond:
    a: int
    b: int
    kind: str
    pivot: object
    spring: object
    force: float
    moment: float
    broken: bool = False


class CompositeBeam:
    """A row of rigid cells per ply, joined at their shared edges.

    Pivot impulse divided by the step measures bond force. Rotary spring
    impulse divided by the step measures bending moment. The thresholds are
    illustrative and use the same pixel units as the rest of the lab.
    """

    def __init__(self, *, layup="laminated_glass", columns=18, mass=24,
                 interface=1.0, velocity=0, hz=480):
        if layup not in LAYUPS or type(columns) is not int or not 6 <= columns <= 40:
            raise ValueError("invalid layup or column count")
        if not all(math.isfinite(v) for v in (mass, interface, velocity, hz)) or not (
            1 <= mass <= 120 and .2 <= interface <= 4 and 0 <= velocity <= 800 and hz > 0
        ):
            raise ValueError("invalid beam parameters")
        self.layup, self.columns, self.hz = layup, columns, hz
        self.interface = interface
        self.space = pm.Space()
        self.space.gravity = (0, 900)
        self.space.iterations = 40
        self.tick = 0
        self.cells, self.bonds, self.failures = [], [], []
        self.width = 440 / columns
        # The steel strip represents the longitudinal reinforcement in section.
        self.heights = (24, 18, 6) if layup == "reinforced" else (16, 16, 16)
        names = LAYUPS[layup]
        top = -sum(self.heights) / 2
        for row, name in enumerate(names):
            spec = PLIES[name]
            h = self.heights[row]
            for col in range(columns):
                w = self.width
                m = w * h * spec.density
                body = pm.Body(m, pm.moment_for_box(m, (w, h)))
                body.position = (-220 + (col + .5) * w, top + h / 2)
                shape = pm.Poly.create_box(body, (w, h))
                shape.friction, shape.elasticity = .65, .1
                self.space.add(body, shape)
                self.cells.append((body, name, row, col))
            top += h
        for row in range(len(names)):
            for col in range(columns):
                i = row * columns + col
                body, name, _, _ = self.cells[i]
                if col + 1 < columns:
                    self._bond(i, i + 1, body.position + (self.width / 2, 0),
                               "ply", PLIES[name].force * self.heights[row],
                               PLIES[name].bending)
                if row + 1 < len(names):
                    other = self.cells[i + columns][1]
                    strength = min(PLIES[name].force, PLIES[other].force)
                    self._bond(i, i + columns, body.position + (0, self.heights[row] / 2),
                               "interface", strength * self.width * interface,
                               min(PLIES[name].bending, PLIES[other].bending) * interface)
        left = self.cells[2 * columns][0]
        right = self.cells[3 * columns - 1][0]
        self.space.add(pm.PivotJoint(self.space.static_body, left, left.position))
        x, y = right.position
        self.space.add(pm.GrooveJoint(self.space.static_body, right, (x - 20, y), (x + 20, y), (0, 0)))
        self.ball = pm.Body(mass, pm.moment_for_circle(mass, 0, 20))
        self.ball.position, self.ball.velocity = (0, -180), (0, velocity)
        ball_shape = pm.Circle(self.ball, 20)
        ball_shape.friction, ball_shape.elasticity = .45, .3
        self.space.add(self.ball, ball_shape)
        floor = pm.Segment(self.space.static_body, (-1200, 300), (1200, 300), 1)
        floor.friction, floor.elasticity = .8, .3
        self.space.add(floor)

    def _bond(self, a, b, point, kind, force, moment):
        first, second = self.cells[a][0], self.cells[b][0]
        pivot = pm.PivotJoint(first, second, point)
        spring = pm.DampedRotarySpring(first, second, 0, moment * 8, moment * .05)
        pivot.collide_bodies = spring.collide_bodies = False
        self.space.add(pivot, spring)
        # Strength is independent of elastic stiffness. This scale keeps the
        # beam intact under its own weight in the reference scene.
        self.bonds.append(Bond(a, b, kind, pivot, spring, force * 6, moment * 6))

    def step(self):
        dt = 1 / self.hz
        self.space.step(dt)
        self.tick += 1
        for bond in self.bonds:
            if bond.broken:
                continue
            ratio = max(abs(bond.pivot.impulse) / (dt * bond.force),
                        abs(bond.spring.impulse) / (dt * bond.moment))
            if ratio >= 1:
                bond.broken = True
                self.space.remove(bond.pivot, bond.spring)
                self.failures.append((self.tick, bond.a, bond.b, bond.kind, ratio))

    def polygons(self):
        w = self.width / 2
        result = []
        for body, _, row, _ in self.cells:
            h = self.heights[row] / 2
            local = (V(-w, -h), V(w, -h), V(w, h), V(-w, h))
            result.append([body.local_to_world(p) for p in local])
        return result


def composite_playback(*, layup="laminated_glass", mass=24, interface=1, velocity=0):
    """Sample the beam and the ball at 30 fps for two seconds."""
    if not all(math.isfinite(x) for x in (mass, interface, velocity)):
        raise ValueError("parameters must be finite")
    sim = CompositeBeam(layup=layup, mass=mass, interface=interface, velocity=velocity)
    frames = []
    for tick in range(961):
        if tick % 16 == 0:
            frames.append({
                "polygons": [[[round(p.x, 2), round(p.y, 2)] for p in poly]
                             for poly in sim.polygons()],
                "ball": [round(sim.ball.position.x, 2), round(sim.ball.position.y, 2)],
                "broken": [(b.a, b.kind) for b in sim.bonds if b.broken],
            })
        if tick < 960:
            sim.step()
    return {"fps": 30, "frames": frames, "columns": sim.columns,
            "layers": LAYUPS[layup], "failures": sim.failures,
            "params": {"layup": layup, "mass": mass, "interface": interface, "velocity": velocity}}
