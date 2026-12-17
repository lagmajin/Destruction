"""Planar cross-section of a hollow circular vessel for visual experiments."""

import math
from dataclasses import dataclass

import pymunk as pm
from pymunk import Vec2d as V


@dataclass(frozen=True)
class Ring:
    outer: float = 100.0
    thickness: float = 12.0
    sectors: int = 36

    def __post_init__(self):
        if not 0 < self.thickness < self.outer or self.sectors < 3:
            raise ValueError("require 0 < thickness < outer and at least 3 sectors")
        if type(self.sectors) is not int:
            raise ValueError("sectors must be an integer")

    @property
    def inner(self):
        return self.outer - self.thickness

    def vertex(self, seam, radius):
        angle = math.tau * (seam % self.sectors) / self.sectors
        return V(math.cos(angle), math.sin(angle)) * radius

    def polygons(self):
        """Convex quadrilaterals with an open center, in cyclic order."""
        return [(self.vertex(i, self.outer), self.vertex(i + 1, self.outer),
                 self.vertex(i + 1, self.inner), self.vertex(i, self.inner))
                for i in range(self.sectors)]

    def groups(self, broken):
        """Connected sectors after breaking seams. Seam i precedes sector i."""
        broken = set(broken)
        if not broken <= set(range(self.sectors)):
            raise ValueError("invalid seam index")
        if not broken:
            return [tuple(range(self.sectors))]
        groups = []
        for start in sorted(broken):
            group = [start]
            i = (start + 1) % self.sectors
            while i not in broken:
                group.append(i)
                i = (i + 1) % self.sectors
            groups.append(tuple(group))
        return groups

    def wave(self, angle, impulse, reach=160.0, speed=1800.0, hz=480):
        """Schedule seam failure by two attenuating waves around the wall.

        Impulse is relative to a 12 px wall. The squared thickness factor is
        an illustrative bending resistance, not a measured material law.
        """
        if not all(math.isfinite(x) for x in (angle, impulse, reach, speed, hz)):
            raise ValueError("wave parameters must be finite")
        if impulse < 0 or reach <= 0 or speed <= 0 or hz <= 0:
            raise ValueError("invalid wave parameters")
        step = math.tau / self.sectors
        root = math.floor(angle / step + 0.5) % self.sectors
        resistance = (self.thickness / 12.0) ** 2
        radius = self.outer - self.thickness / 2
        failures = []
        for i in range(self.sectors):
            steps = min((i - root) % self.sectors, (root - i) % self.sectors)
            distance = steps * step * radius
            amplitude = impulse * math.exp(-distance / reach) / resistance
            if amplitude >= 1:
                failures.append((math.ceil(distance * hz / speed), i, amplitude))
        return sorted(failures)


def centroid(vertices):
    """Area-weighted centroid of a nondegenerate polygon."""
    cross = [a.cross(b) for a, b in zip(vertices, vertices[1:] + vertices[:1])]
    return sum(((a + b) * c for a, b, c in
                zip(vertices, vertices[1:] + vertices[:1], cross)), V(0, 0)) / (3 * sum(cross))


class HollowSimulation:
    """A freely moving cross-section, with impulse-triggered seam failure.

    Each connected arc is a compound rigid body. Splits inherit the velocity
    field of the parent and opening impulses are equal and opposite.
    """

    def __init__(self, ring=None, *, impulse=2.0, angle=0.0, floor=300.0,
                 gravity=550.0, opening=8.0, hz=480):
        if not all(math.isfinite(x) for x in (gravity, opening, hz)) or opening < 0 or hz <= 0:
            raise ValueError("invalid simulation parameters")
        self.ring = ring or Ring()
        self.schedule = self.ring.wave(angle, impulse, hz=hz)
        self.hz = hz
        self.tick = 0
        self.broken = set()
        self.opening = opening
        self.space = pm.Space()
        self.space.gravity = (0, gravity)
        self.space.iterations = 24
        if floor is not None:
            if not math.isfinite(floor):
                raise ValueError("floor must be finite")
            ground = pm.Segment(self.space.static_body, (-2000, floor), (2000, floor), 0)
            ground.friction, ground.elasticity = .7, .35
            self.space.add(ground)
        self.bodies = {}
        self.vertices = {}
        self.shapes = {}
        self.groups = [tuple(range(self.ring.sectors))]
        self._create(self.groups[0], dict(enumerate(self.ring.polygons())), V(0, 0), 0)
        body = self.bodies[0]
        normal = V(math.cos(angle), math.sin(angle))
        body.apply_impulse_at_world_point(-normal * body.mass * impulse * 45,
                                          normal * self.ring.outer)
        self._fail()

    def _create(self, group, polygons, velocity, angular):
        areas = {i: pm.area_for_poly(polygons[i]) for i in group}
        mass = sum(areas.values())
        center = sum((centroid(polygons[i]) * areas[i] for i in group), V(0, 0)) / mass
        local = {i: [p - center for p in polygons[i]] for i in group}
        moment = sum(pm.moment_for_poly(areas[i], local[i]) for i in group)
        body = pm.Body(mass, moment)
        body.position, body.velocity, body.angular_velocity = center, velocity, angular
        shapes = []
        for i in group:
            shape = pm.Poly(body, local[i])
            shape.friction, shape.elasticity = .65, .3
            shapes.append(shape)
            self.bodies[i], self.vertices[i], self.shapes[i] = body, local[i], shape
        self.space.add(body, *shapes)

    def _fail(self):
        new = {i for t, i, _ in self.schedule if t <= self.tick} - self.broken
        if not new:
            return
        anchors = {}
        for i in new:
            body, verts = self.bodies[i], self.vertices[i]
            outer, inner = body.local_to_world(verts[0]), body.local_to_world(verts[3])
            radial = (outer - inner).normalized()
            anchors[i] = ((outer + inner) / 2, V(-radial.y, radial.x))
        self.broken.update(new)
        groups = self.ring.groups(self.broken)
        changed = [g for g in groups if set(g) not in (set(old) for old in self.groups)]
        snapshots = []
        old_bodies = set()
        for group in changed:
            old = self.bodies[group[0]]
            polygons = {i: [old.local_to_world(p) for p in self.vertices[i]] for i in group}
            areas = {i: pm.area_for_poly(polygons[i]) for i in group}
            center = sum((centroid(polygons[i]) * areas[i] for i in group), V(0, 0)) / sum(areas.values())
            snapshots.append((group, polygons, old.velocity_at_world_point(center), old.angular_velocity))
            old_bodies.add(old)
        for old in old_bodies:
            shapes = [self.shapes[i] for i in range(self.ring.sectors) if self.bodies[i] is old]
            self.space.remove(*shapes, old)
        for snapshot in snapshots:
            self._create(*snapshot)
        self.groups = groups
        for i, (point, tangent) in sorted(anchors.items()):
            a, b = self.bodies[(i - 1) % self.ring.sectors], self.bodies[i]
            if a is b:
                continue
            ra, rb = point - a.position, point - b.position
            inverse = 1 / a.mass + 1 / b.mass + ra.cross(tangent)**2 / a.moment + rb.cross(tangent)**2 / b.moment
            impulse = tangent * (self.opening / inverse)
            a.apply_impulse_at_world_point(-impulse, point)
            b.apply_impulse_at_world_point(impulse, point)

    def step(self):
        self.space.step(1 / self.hz)
        self.tick += 1
        self._fail()

    def polygons(self):
        return [[self.bodies[i].local_to_world(p) for p in self.vertices[i]]
                for i in range(self.ring.sectors)]


def hollow_playback(*, thickness=12, impulse=2, angle=0):
    """Sample two seconds at 30 fps for the cross-section viewer."""
    if not all(math.isfinite(x) for x in (thickness, impulse, angle)):
        raise ValueError("parameters must be finite")
    if not 4 <= thickness <= 30 or not 0 <= impulse <= 4 or not -180 <= angle <= 180:
        raise ValueError("parameters outside supported range")
    sim = HollowSimulation(Ring(thickness=thickness), impulse=impulse, angle=math.radians(angle))
    frames = []
    for tick in range(961):
        if tick % 16 == 0:
            frames.append({
                "polygons": [[[round(p.x, 2), round(p.y, 2)] for p in poly]
                             for poly in sim.polygons()],
                "broken": sorted(sim.broken),
                "groups": len(sim.groups),
            })
        if tick < 960:
            sim.step()
    return {"fps": 30, "floor": 300, "frames": frames,
            "params": {"thickness": thickness, "impulse": impulse, "angle": angle}}
