"""Repeated controlled impacts on a free fragment, using the secondary solver."""

import math

import pymunk as pm

from fracture import MATERIALS
from impact import HZ
from secondary import CHIP, FLOOR, Secondary


class RepeatedImpact:
    period = round(.75 * HZ)

    def __init__(self, *, material="glass", speed=180, cycles=5, fatigue=True):
        if material not in MATERIALS or not math.isfinite(speed) or not 80 <= speed <= 450:
            raise ValueError("invalid specimen or speed")
        if type(cycles) is not int or not 1 <= cycles <= 10 or type(fatigue) is not bool:
            raise ValueError("invalid cycle count or fatigue setting")
        self.space = pm.Space()
        self.space.iterations = 24
        self.system = Secondary(self.space, fatigue=fatigue)
        floor = pm.Segment(self.space.static_body, (120, 500), (880, 500), 1)
        floor.collision_type, floor.friction, floor.elasticity = FLOOR, .7, .35
        self.space.add(floor)
        spec = MATERIALS[material]
        body = pm.Body()
        body.position = (500, 440)
        body.velocity = (0, speed)
        shape = pm.Poly.create_box(body, (80, 40))
        shape.density, shape.friction, shape.elasticity = spec.density, spec.friction, .35
        self.space.add(body, shape)
        self.system.reserve(1)
        self.system.register(shape, 0, material)
        self.original = shape
        self.speed, self.cycles = speed, cycles
        self.tick = 0
        self.contacts = []

        def contact(arbiter, space, data):
            a, b = arbiter.shapes
            specimen = a if a.collision_type == CHIP else b
            piece = self.system.live.get(specimen)
            if piece and piece.id == 0:
                self.contacts.append({"tick": self.tick + 1, "speed": round(specimen.body.velocity.length, 2)})
            self.system._impact(arbiter, space, data)

        self.space.on_collision(CHIP, FLOOR, begin=contact)

    def step(self):
        if self.tick == self.cycles * self.period and self.original in self.system.live:
            self.original.body.velocity = (0, 0)
            self.original.body.angular_velocity = 0
        if self.tick and self.tick % self.period == 0 and self.tick < self.cycles * self.period:
            if self.original in self.system.live:
                body = self.original.body
                body.position, body.angle = (500, 440), 0
                body.velocity, body.angular_velocity = (0, self.speed), 0
                self.space.reindex_shapes_for_body(body)
        self.space.step(1 / HZ)
        self.tick += 1
        self.system.finish(self.tick)
        if self.system.splits:
            self.space.gravity = (0, 350)

    def frame(self):
        return {"tick": self.tick, "pieces": [
            {"id": p.id, "damage": round(p.damage, 4),
             "polygon": [[round(v.x, 2), round(v.y, 2)]
                         for v in (shape.body.local_to_world(v) for v in shape.get_vertices())]}
            for shape, p in sorted(self.system.live.items(), key=lambda item: item[1].id)]}


def fatigue_playback(*, material="glass", speed=180, cycles=5, fatigue=True):
    sim = RepeatedImpact(material=material, speed=speed, cycles=cycles, fatigue=fatigue)
    frames = []
    end = cycles * sim.period + HZ
    for tick in range(end + 1):
        if tick % 16 == 0 or tick == end:
            frames.append(sim.frame())
        if tick < end:
            sim.step()
    return {"hz": HZ, "frames": frames, "contacts": sim.contacts,
            "damage": sim.system.damage_events, "splits": sim.system.splits,
            "params": {"material": material, "speed": speed, "cycles": cycles, "fatigue": fatigue}}
