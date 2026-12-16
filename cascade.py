"""Stacked panels. Only real Pymunk contacts initiate lower-storey failure."""

import math
from collections import defaultdict

import pymunk as pm

from fracture import Panel
from impact import HZ, Impact
from secondary import CHIP, FINES, FLOOR

SPACING = 294


class Storey:
    def __init__(self, scene, level, material, seed, resilience):
        self.panel = Panel(seed, material, scene.origin[0])
        self.material = material
        self.secondary = scene.secondary
        if self.secondary:
            self.base = self.secondary.reserve(len(self.panel.polys))
        self.level = level
        self.offset = level * SPACING
        self.threshold = self.panel.spec.threshold * resilience
        self.parts = []
        self.detached = set()
        self.events = []
        self.incoming = []
        self.load = 0.0
        self.moment = 0.0
        self.schedule = defaultdict(set)
        self.contacts = []
        # Maximum wave amplitude that reached each cell, for display, and the
        # field of each failure so one hit can be inspected on its own.
        self.arrival = {}
        self.fieldEvents = []
        for i, (vertices, c) in enumerate(zip(self.panel.polys, self.panel.centers)):
            body = pm.Body(body_type=pm.Body.KINEMATIC)
            body.position = c + (0, self.offset)
            shape = pm.Poly(body, [p - c for p in vertices])
            shape.friction = self.panel.spec.friction
            shape.elasticity = self.panel.spec.bounce
            shape.collision_type = level + 1
            scene.lookup[shape] = (self, i)
            scene.space.add(body, shape)
            self.parts.append(shape)

    def update(self, tick):
        # A damped impulse sum includes loads transmitted through piled rubble.
        self.load *= 0.92
        self.moment *= 0.92
        for i, x, impulse, source in self.incoming:
            self.contacts.append((tick, i, x, impulse, source))
            self.load += impulse
            self.moment += x * impulse
        if self.load >= 24 * self.threshold and self.incoming:
            x = self.moment / self.load
            # Same amplitude shape as the struck panel: the root carries the
            # load ratio and the front decays with distance.
            ratio = self.load / (24 * self.threshold)
            reach = min(1100, self.panel.spec.reach * ratio)
            decay = max(self.panel.spec.reach, 1.0) * (1 + ratio)
            self.load = self.moment = 0.0
            amps = {}
            for i, *_ in self.incoming:
                self.arrival[i] = max(self.arrival.get(i, 0.0), ratio)
                amps[i] = max(amps.get(i, 0.0), ratio)
            self.schedule[tick].update(i for i, *_ in self.incoming)
            for j, d in self.panel.distances((x, 306)).items():
                if j in self.detached or d > reach:
                    continue
                amp = ratio * math.exp(-d / decay)
                self.arrival[j] = max(self.arrival.get(j, 0.0), amp)
                amps[j] = max(amps.get(j, 0.0), amp)
                delay = math.ceil(d * HZ / self.panel.spec.wave)
                self.schedule[tick + delay].add(j)
            self.fieldEvents.append({"tick": tick, "amps": amps})
        self.incoming.clear()
        if tick not in self.schedule:
            return
        failed = self.schedule.pop(tick) - self.detached
        unsupported = self.panel.unsupported(self.detached | failed)
        for i in sorted(failed | unsupported):
            self.detached.add(i)
            part = self.parts[i]
            part.body.body_type = pm.Body.DYNAMIC
            part.collision_type = 0
            part.density = self.panel.spec.density
            if self.secondary:
                self.secondary.register(part, self.base + i, self.material)
            self.events.append((tick, i, "support" if i in unsupported else "wave"))


class Cascade(Impact):
    def __init__(
        self,
        materials=("glass", "wood", "concrete"),
        *,
        seed=7,
        x=640,
        mass=36,
        velocity=0,
        resilience=0.45,
        secondary=True,
        drag=0.0,
    ):
        if not 2 <= len(materials) <= 4 or not 0.1 <= resilience <= 2:
            raise ValueError("expected 2–4 panels and resilience in [0.1,2]")
        super().__init__(
            seed,
            material=materials[0],
            x=x,
            mass=mass,
            velocity=velocity,
            secondary=secondary,
            drag=drag,
        )
        if self.secondary:
            # Extra panels have independent supplies of breakable material.
            self.secondary.limit += 48 * (len(materials) - 1)
        self.height = 720 + SPACING * (len(materials) - 1)
        self.lookup = {}
        # Extend the two fixed columns down to the new floor.
        for shape in list(self.space.static_body.shapes):
            self.space.remove(shape)
        y = self.height - 78
        self.blocks = [(0, y, 1280, self.height)]
        for level in range(len(materials)):
            top = 374 + level * SPACING
            bottom = y if level == len(materials) - 1 else 306 + (level + 1) * SPACING
            self.blocks.extend([(185, top, 274, bottom), (1006, top, 1095, bottom)])
        for a, b, c, d in self.blocks:
            shape = pm.Poly(self.space.static_body, [(a, b), (c, b), (c, d), (a, d)])
            if a == 0:
                shape.collision_type = FLOOR
            shape.friction = 0.85
            shape.elasticity = 0.52
            self.space.add(shape)
        self.lower = [
            Storey(self, k, m, seed + k, resilience)
            for k, m in enumerate(materials[1:], 1)
        ]
        for layer in self.lower:
            for kind in (0, CHIP, FINES):
                self.space.on_collision(layer.level + 1, kind, post_solve=self._collide)

    def _collide(self, arbiter, space, data):
        # Most resting contacts are below the load cutoff. Avoid fetching
        # shape wrappers and transforms for those contacts.
        impulse = abs(arbiter.total_impulse.y)
        if impulse < 1:
            return
        a, b = arbiter.shapes
        if a.body.body_type == pm.Body.DYNAMIC:
            a, b = b, a
        if a not in self.lookup or b.body.body_type != pm.Body.DYNAMIC:
            return
        storey, i = self.lookup[a]
        if i in storey.detached or b.body.position.y > 306 + storey.offset + 35:
            return
        source = "ball" if b.body is self.ball else "debris"
        x = arbiter.contact_point_set.points[0].point_a.x
        storey.incoming.append((i, x, impulse, source))

    def step(self):
        for layer in self.lower:
            layer.update(self.tick)
        super().step()
