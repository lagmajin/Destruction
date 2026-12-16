"""Controlled fragment contacts for the browser and the regression suite."""

import pymunk as pm

from impact import HZ
from secondary import FLOOR, Secondary

OUTLINE = [(-61, -26), (-7, -46), (57, -30), (57, 25), (24, 38), (-37, 38)]
FLOOR_Y = 580


class Collision:
    """Two free fragments closing horizontally, or one falling under gravity."""

    def __init__(self, kind="pair", strong=True, material="glass", *, secondary=True):
        if kind not in ("pair", "floor"):
            raise ValueError("choose pair or floor")
        self.kind = kind
        self.strong = strong
        self.space = s = pm.Space()
        s.iterations = 24
        s.gravity = (0, 1250 if kind == "floor" else 0)
        self.tick = 0
        self.contact = None
        self.material = material
        self.parts = []
        self.secondary = Secondary(s) if secondary else None
        self.blocks = []
        self.origins = []
        self.polys = []
        if kind == "floor":
            self.blocks = [(0, FLOOR_Y, 1280, 720)]
            floor = pm.Poly(
                s.static_body, [(0, FLOOR_Y), (1280, FLOOR_Y), (1280, 720), (0, 720)]
            )
            floor.collision_type = FLOOR
            floor.elasticity = 0.52
            floor.friction = 0.85
            s.add(floor)
            self._add((640, 128 if strong else 524), 0)
        else:
            speed = 540 if strong else 200
            self._add((583 - speed * 0.46, 360), speed)
            self._add((697 + speed * 0.46, 360), -speed, mirror=True)
        if self.secondary:
            self.secondary.reserve(len(self.parts))
            for i, shape in enumerate(self.parts):
                self.secondary.register(shape, i, material)

    def _add(self, position, speed, mirror=False):
        from fracture import MATERIALS

        spec = MATERIALS[self.material]
        body = pm.Body()
        body.position = position
        body.velocity = (speed, 0)
        vertices = [(-x if mirror else x, y) for x, y in OUTLINE]
        shape = pm.Poly(body, vertices)
        shape.density = spec.density
        shape.elasticity = spec.bounce
        shape.friction = spec.friction
        self.space.add(body, shape)
        self.parts.append(shape)
        self.origins.append(body.position)
        self.polys.append([body.local_to_world(v) for v in shape.get_vertices()])

    def step(self):
        body = self.parts[0].body if self.contact is None else None
        old = body.velocity if body else None
        self.space.step(1 / HZ)
        self.tick += 1
        if self.secondary:
            self.secondary.finish(self.tick)
        if self.contact is None and (body.velocity - old).length > 10:
            self.contact = self.tick


def collision_playback(params, stride):
    from playback import SecondaryTracks, pose

    trial = params["trial"]
    sim = Collision(
        "pair" if trial < 3 else "floor",
        trial % 2 == 0,
        params["material"],
        secondary=params["secondary"],
    )
    tracks = SecondaryTracks(sim.secondary)
    frames = []
    while True:
        t = sim.tick
        sample = (
            t % stride == 0
            or t == 3 * HZ
            or (sim.contact is not None and t - sim.contact <= 96)
        )
        tracks.update(t, sample)
        if sample:
            row = [t, 0, 0]
            for i, part in enumerate(sim.parts):
                row.extend((0, 0, 0) if i in tracks.removed else pose(part.body))
            frames.append(row)
        if t == 3 * HZ:
            break
        sim.step()
    return {
        "version": 2,
        "params": params,
        "frames": frames,
        "events": [(0, i, "initial") for i in range(len(sim.parts))],
        "centers": sim.origins,
        "polys": sim.polys,
        "levels": [{"start": 0, "material": sim.material}],
        "markers": [sim.contact],
        "hits": [{"tick": sim.contact}],
        "contact": sim.contact,
        "blocks": sim.blocks,
        "cracks": [],
        "returns": [],
        "tiles": [],
        "height": 720,
        "hz": HZ,
        **tracks.result(),
    }
