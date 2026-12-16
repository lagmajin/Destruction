"""Physical domino trigger for the 2D impact scene."""

import math

import pymunk as pm

from impact import HZ, Impact


class Domino(Impact):
    def __init__(self, seed=7, material="glass", mass=24, gap=36, secondary=True):
        if not 24 <= gap <= 46:
            raise ValueError("gap must be 24–46 pixels")
        super().__init__(seed, material=material, mass=mass, x=640, secondary=secondary)
        self.ball.position = (532, 80)
        self.blocks.append((0, 128, 535, 149))
        ledge = pm.Poly(
            self.space.static_body, [(0, 128), (535, 128), (535, 149), (0, 149)]
        )
        ledge.friction = 0.95
        self.space.add(ledge)
        self.tiles = []
        self.size = (15, 88)
        self.start = 440 - 9 * gap
        self.hit_x = None
        for i in range(10):
            weight = 8
            body = pm.Body(weight, pm.moment_for_box(weight, self.size))
            body.position = (self.start + i * gap, 84)
            if i == 0:
                body.angular_velocity = 7
            tile = pm.Poly.create_box(body, self.size, radius=0.4)
            tile.friction = 0.72
            tile.elasticity = 0.12
            self.space.add(body, tile)
            self.tiles.append(body)

    @property
    def duration(self):
        return 5 * HZ

    def _strike(self):
        if 224 <= self.ball.position.x <= 1056:
            self.hit_x = self.ball.position.x
            super()._strike()

    def toppled(self):
        return sum(abs(tile.angle) > math.pi / 6 for tile in self.tiles)
