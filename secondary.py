"""Impact-driven splitting of detached convex polygons in a Pymunk space."""

import math
from dataclasses import dataclass

import pymunk as pm

from airborne import FrictionEvents, friction_work

# Air density scale in the pixel/second units used by this demo. Fragments are
# treated as flat plates; the drag coefficient of a plate normal to the flow is
# about 1.2. The factor is small because the simulated "air" is scaled down so
# that drag is visible without dominating the short fall times.
AIR_DENSITY = 1.0e-5


def _drag(body, gravity, damping, dt):
    """Velocity integrator with quadratic aerodynamic drag.

    Translational drag:  m dv/dt = -1/2 rho C_d A |v| v
                       -> a = -k v |v|,  k = rho C_d A / (2 m) = rho C_d/(2 rho_body)
    Rotational drag:     I domega/dt = -1/2 rho C_d,rot A r^2 omega |omega|
                       -> alpha = -k_rot omega |omega|, with k_rot = k * r_g
    where r_g = sqrt(I/m) is the radius of gyration.
    """
    body.velocity += gravity * dt
    v = body.velocity
    speed = v.length
    if speed > 1e-9:
        factor = 1.0 - body.drag_k * speed * dt
        if factor < 0:
            factor = 0.0
        body.velocity = v * factor
    w = body.angular_velocity
    if abs(w) > 1e-9:
        factor = 1.0 - body.drag_rot * abs(w) * dt
        if factor < 0:
            factor = 0.0
        body.angular_velocity = w * factor
    body.velocity *= damping
    body.angular_velocity *= damping


from pymunk import Vec2d as V

from playback import piece_pose, pose

# Only potentially breakable bodies need a Python collision callback.
CHIP, FINES, FLOOR = 60, 61, 62
MIN_AREA = 48.0
MAX_DEPTH = 2
MAX_SPLITS = 96
# Resting non-breakable shards close together are welded into one rigid body.
# They already sit in a pile, so their relative motion is negligible, and the
# merge removes their mutual contacts and their separate integration.
MERGE_TICKS = 60
MERGE_SPEED = 8.0  # px/s
MERGE_SPIN = 0.25  # rad/s
MERGE_RADIUS = 46.0  # px
# Critical normal speeds for a central impact against an immovable surface.
STRENGTH = {"glass": 300.0, "wood": 430.0, "concrete": 355.0}


@dataclass(slots=True)
class Piece:
    id: int
    root: int
    material: str
    generation: int
    shape: pm.Poly
    # Pose offset inside a merged body: (dx, dy, dangle). None while the piece
    # has a body of its own.
    local: tuple | None = None
    damage: float = 0.0


@dataclass(slots=True)
class Hit:
    other: int | None
    point: V
    normal: V
    speed: float
    ratio: float
    available: float


def bisect(vertices, origin, normal):
    """Cut a convex loop in local coordinates, sharing the same two cut vertices."""
    left, right = [], []
    for a, b in zip(vertices, vertices[1:] + vertices[:1]):
        u = (a - origin).dot(normal)
        v = (b - origin).dot(normal)
        if u <= 0:
            left.append(a)
        if u >= 0:
            right.append(a)
        if u * v < 0:
            q = a + (b - a) * (u / (u - v))
            left.append(q)
            right.append(q)
    return left, right


def geometry(poly):
    if len(poly) < 3:
        return None
    area2 = 0
    center = V(0, 0)
    perimeter = 0
    for a, b in zip(poly, poly[1:] + poly[:1]):
        cross = a.cross(b)
        area2 += cross
        center += (a + b) * cross
        perimeter += a.get_distance(b)
    # Reject slivers: twice the area divided by perimeter estimates thickness.
    if abs(area2) < 2 * MIN_AREA or abs(area2) < 2.25 * perimeter:
        return None
    return center / (3 * area2), abs(area2) / 2


def cut(piece, hit):
    parent = piece.shape
    body = parent.body
    vertices = parent.get_vertices()
    center = parent.center_of_gravity
    to_hit = body.world_to_local(hit.point) - center
    axis = hit.normal.rotated(-body.angle)
    # Prefer a crack that runs into the contact; wood splits along the grain.
    if piece.material == "wood":
        axis = V(1, 0)
    elif to_hit.length > 1e-5:
        axis = to_hit.normalized()
    for angle in (0.22, -0.3, 0, 1.22):
        normal = axis.rotated(angle).perpendicular()
        halves = bisect(vertices, center + to_hit * 0.19, normal)
        properties = [geometry(v) for v in halves]
        if all(properties):
            return [(poly, props[0]) for poly, props in zip(halves, properties)]
    return None


class Secondary:
    """Collect new approaches during a step, then replace parents after solving."""

    def __init__(self, space, *, limit=MAX_SPLITS, drag=0.0, fatigue=False):
        self.space = space
        self.limit = limit
        self.drag = drag
        self.fatigue = fatigue
        self.damage_events = []
        self.live = {}
        self.pending = {}
        self.splits = []
        self.children = []
        self.roots = 0
        self.landings = []
        self.landed = set()
        self.rest = {}
        self.merges = []
        self.friction = FrictionEvents()
        self.tick = 0
        for pair in ((CHIP, FLOOR), (CHIP, CHIP), (CHIP, FINES)):
            space.on_collision(*pair, begin=self._impact, post_solve=self._slide)
        for pair in ((FINES, FLOOR), (FINES, FINES), (CHIP, 0), (FINES, 0)):
            space.on_collision(*pair, post_solve=self._slide)

    def _slide(self, arbiter, space, data):
        if len(self.friction.events) >= self.friction.limit:
            return
        a, b = arbiter.shapes
        first, second = self.live.get(a), self.live.get(b)
        if first is None and second is None:
            return
        contact = arbiter.contact_point_set
        if not contact.points:
            return
        p = sum((q.point_a + q.point_b for q in contact.points), pm.Vec2d(0, 0)) / (2 * len(contact.points))
        relative = a.body.velocity_at_world_point(p) - b.body.velocity_at_world_point(p)
        speed = abs(relative.dot(contact.normal.perpendicular()))
        if speed < 20:
            return
        work = friction_work(arbiter.total_impulse, relative, contact.normal)
        piece = first or second
        pair = (first.id if first else -1, second.id if second else -1)
        self.friction.observe(self.tick + 1, pair, piece.root, p, work, speed)

    def reserve(self, count):
        start = self.roots
        self.roots += count
        return start

    def register(self, shape, i, material, generation=0, root=None):
        piece = Piece(i, i if root is None else root, material, generation, shape)
        self.live[shape] = piece
        shape.collision_type = (
            CHIP if generation < MAX_DEPTH and shape.area >= 2 * MIN_AREA else FINES
        )
        body = shape.body
        if self.drag:
            # Quadratic air drag (flat-plate model). k = rho_air * C_d / (2 * rho_body)
            # so the deceleration is independent of fragment size.
            density = shape.density if shape.density > 0 else 0.001
            body.drag_k = self.drag * 1.2 / (2 * density)
            radius_gyration = math.sqrt(max(body.moment / body.mass, 1e-9)) if body.mass > 0 else 1.0
            body.drag_rot = body.drag_k * radius_gyration
            body.velocity_func = _drag
        return piece

    def _impact(self, arbiter, space, data):
        if len(self.splits) >= self.limit:
            return
        a, b = arbiter.shapes
        floor = b.collision_type == FLOOR
        first = self.live[a]
        second = None if floor else self.live[b]
        contact = arbiter.contact_point_set
        n = contact.normal
        # Rotational friction: rough fracture faces shed spin at contacts.
        for shape in {a, b}:
            body = shape.body
            if body.body_type == pm.Body.DYNAMIC:
                loss = arbiter.total_impulse.length / max(body.mass * 2400, 1e-9)
                body.angular_velocity *= max(.5, 1 - loss)
        # A flat face can have two contacts. Count one shared impact at its center.
        p = sum((q.point_a + q.point_b for q in contact.points), V(0, 0)) / (
            2 * len(contact.points)
        )
        va = a.body.velocity_at_world_point(p)
        vb = V(0, 0) if floor else b.body.velocity_at_world_point(p)
        speed = (va - vb).dot(n)
        if floor and speed > 110 and first.id not in self.landed:
            self.landings.append(
                (
                    self.tick + 1,
                    first.id,
                    first.root,
                    tuple(round(v, 2) for v in p),
                    round(speed, 2),
                    first.material,
                )
            )
            self.landed.add(first.id)
        if speed < (min(STRENGTH.values()) * .2 if self.fatigue else min(STRENGTH.values())):
            return
        inv_mass = 0
        for body in (a.body, b.body):
            if body.body_type == pm.Body.DYNAMIC:
                arm = p - body.local_to_world(body.center_of_gravity)
                inv_mass += 1 / body.mass + arm.cross(n) ** 2 / body.moment
        energy = 0.5 * speed**2 / inv_mass
        for target, other in ((first, second), (second, first)):
            if target is None or target.shape.collision_type != CHIP:
                continue
            # Split the available energy between the two participants. Short
            # lever arms concentrate more energy in the normal compression.
            share = 1 if other is None else other.shape.mass / (a.mass + b.mass)
            capacity = (
                0.5
                * target.shape.mass
                * (STRENGTH[target.material] * (1 + 0.18 * target.generation)) ** 2
            )
            ratio = energy * share / capacity
            if self.fatigue and ratio >= .04:
                target.damage += ratio
                if len(self.damage_events) < 512:
                    self.damage_events.append({"tick": self.tick + 1, "piece": target.id,
                                               "ratio": round(ratio, 5),
                                               "damage": round(target.damage, 5)})
                ratio = target.damage
            if ratio < 1:
                continue
            old = self.pending.get(target.shape)
            if old is None or old.ratio < ratio:
                self.pending[target.shape] = Hit(
                    None if other is None else other.id,
                    p,
                    n,
                    speed,
                    ratio,
                    energy * share,
                )

    def finish(self, tick):
        self.tick = tick
        # Simultaneous contacts must not split a body twice in the same step.
        for shape, hit in sorted(
            self.pending.items(), key=lambda item: self.live[item[0]].id
        ):
            if len(self.splits) >= self.limit:
                break
            piece = self.live[shape]
            halves = cut(piece, hit)
            if halves is not None:
                self._replace(piece, hit, halves, tick)
        self.pending.clear()
        self._settle(tick)

    def _units(self):
        """Group live pieces by their current body."""
        units = {}
        for shape, piece in self.live.items():
            if shape.body.body_type == pm.Body.DYNAMIC:
                units.setdefault(shape.body, []).append(piece)
        return units

    def _settle(self, tick):
        """Weld resting fines shards that lie close together into one body."""
        units = self._units()
        ready = []
        for body, pieces in units.items():
            if any(
                p.generation == 0 or p.shape.collision_type != FINES for p in pieces
            ):
                continue
            if body.velocity.length < MERGE_SPEED and abs(body.angular_velocity) < MERGE_SPIN:
                count = self.rest.get(body, 0) + 1
                self.rest[body] = count
                if count >= MERGE_TICKS:
                    ready.append(body)
            else:
                self.rest.pop(body, None)
        if len(ready) < 2:
            return
        for group in self._clusters(ready):
            if len(group) > 1:
                self._merge(group, units, tick)

    def _clusters(self, ready):
        """Connected groups of resting bodies within MERGE_RADIUS."""
        grid = {}
        for body in ready:
            p = body.position
            grid.setdefault((int(p.x // MERGE_RADIUS), int(p.y // MERGE_RADIUS)), []).append(body)
        seen, groups = set(), []
        for body in ready:
            if body in seen:
                continue
            seen.add(body)
            stack, group = [body], []
            while stack:
                q = stack.pop()
                group.append(q)
                p = q.position
                cx, cy = int(p.x // MERGE_RADIUS), int(p.y // MERGE_RADIUS)
                for gx in (cx - 1, cx, cx + 1):
                    for gy in (cy - 1, cy, cy + 1):
                        for other in grid.get((gx, gy), ()):
                            if other in seen:
                                continue
                            if (other.position - p).length <= MERGE_RADIUS:
                                seen.add(other)
                                stack.append(other)
            groups.append(group)
        return groups

    def _merge(self, group, units, tick):
        """Move the shapes of resting bodies onto one body, keeping momentum."""
        pieces = [piece for body in group for piece in units[body]]
        mass = sum(body.mass for body in group)
        com = sum((body.position * body.mass for body in group), V(0, 0)) / mass
        momentum = sum((body.velocity * body.mass for body in group), V(0, 0))
        angular = 0.0
        for body in group:
            r = body.position - com
            angular += body.moment * body.angular_velocity + r.cross(
                body.velocity * body.mass
            )
        merged = pm.Body(mass, 1.0)
        merged.position = com
        merged.angle = 0.0
        self.space.add(merged)
        for piece in pieces:
            old, parent = piece.shape, piece.shape.body
            wx, wy, angle = piece_pose(parent, piece.local)
            vertices = [parent.local_to_world(v) - com for v in old.get_vertices()]
            shape = pm.Poly(merged, vertices)
            shape.density = old.density
            shape.friction = old.friction
            shape.elasticity = old.elasticity
            shape.collision_type = old.collision_type
            self.space.add(shape)
            piece.local = (wx - com.x, wy - com.y, angle)
            del self.live[old]
            piece.shape = shape
            self.live[shape] = piece
            self.space.remove(old)
        for body in group:
            self.space.remove(body)
            self.rest.pop(body, None)
        merged.velocity = momentum / mass
        merged.angular_velocity = angular / merged.moment if merged.moment else 0.0
        self.merges.append(
            {
                "tick": tick,
                "pieces": [p.id for p in pieces],
                "position": [round(v, 2) for v in com],
            }
        )

    def _replace(self, piece, hit, halves, tick):
        shape = piece.shape
        parent = shape.body
        children = []
        for poly, center in halves:
            child = pm.Body()
            child.angle = parent.angle
            child.position = parent.local_to_world(center)
            fragment = pm.Poly(child, [v - center for v in poly])
            fragment.density = shape.density
            fragment.friction = shape.friction
            fragment.elasticity = shape.elasticity
            self.space.add(child, fragment)
            child.velocity = parent.velocity_at_world_point(child.position)
            child.angular_velocity = parent.angular_velocity
            new = self.register(
                fragment,
                self.roots + len(self.children),
                piece.material,
                piece.generation + 1,
                piece.root,
            )
            self.children.append(new)
            children.append(new)
        # Symmetric impulses along the line of centers preserve both momenta.
        # Use a small fraction of normal energy in excess of the fracture cost.
        left, right = [p.shape.body for p in children]
        axis = (right.position - left.position).normalized()
        reduced = 1 / (1 / left.mass + 1 / right.mass)
        budget = 0.035 * hit.available * (1 - 1 / hit.ratio)
        impulse = axis * min(95 * reduced, math.sqrt(2 * budget * reduced))
        left.velocity -= impulse / left.mass
        right.velocity += impulse / right.mass
        self.splits.append(
            {
                "tick": tick,
                "parent": piece.id,
                "parentPose": pose(parent),
                "other": hit.other,
                "root": piece.root,
                "children": [p.id for p in children],
                "generation": piece.generation + 1,
                "kind": "floor" if hit.other is None else "pair",
                "point": [round(v, 2) for v in hit.point],
                "speed": round(hit.speed, 2),
                "ratio": round(hit.ratio, 4),
            }
        )
        del self.live[shape]
        self.space.remove(shape, parent)


def visible_fragments(scene):
    """Iterate each live fragment once, including the child bodies of lower panels."""
    for layer in [scene, *getattr(scene, "lower", [])]:
        for tick, i, _ in layer.events:
            shape = layer.parts[i]
            if scene.secondary is None or shape in scene.secondary.live:
                yield tick, i, shape, layer.material
    if scene.secondary:
        for piece in scene.secondary.live.values():
            if piece.generation:
                split = scene.secondary.splits[(piece.id - scene.secondary.roots) // 2]
                yield split["tick"], piece.id, piece.shape, piece.material
