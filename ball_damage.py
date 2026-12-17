"""Cosmetic surface fractures from short bursts of momentum transfer."""

import math
import random

from PIL import ImageColor

from palette import BALL


class BallDamage:
    def __init__(self):
        self.cracks = []
        self.tips = []
        self.start = -100
        self.impulse = None

    def observe(self, ball, tick, expected):
        # Subtract free flight, including gravity. A controlled reset occurs
        # before expected is sampled and therefore cannot register as a hit.
        impulse = (expected - ball.velocity) * ball.mass
        if self.cracks and tick - self.cracks[-1]["tick"] < 36:
            return
        if impulse.length < 400:
            return
        if tick - self.start >= 12:
            self.start = tick
            self.impulse = impulse
        else:
            self.impulse += impulse
        strength = self.impulse.length
        if strength < 2100 or len(self.cracks) >= 10:
            return
        angle = self.impulse.angle - ball.angle
        self.extend(tick, angle, strength)
        self.start = -100

    def extend(self, tick, angle, strength):
        rng = random.Random(174 + len(self.cracks))
        edge = complex(math.cos(angle), math.sin(angle))
        start = edge * 46.5
        direction = -edge
        length = min(40, 20 + strength / 450)
        for old, tip in reversed(self.tips):
            if abs(edge - old) < 0.58 and abs(tip) < 37:
                start = tip
                direction *= complex(1, rng.choice([-0.55, 0.55]))
                length = min(length, 19)
                break

        def path(z, d, n, size):
            points = [z]
            for _ in range(n):
                z += d * complex(size, rng.uniform(-0.68, 0.68) * size)
                if abs(z) > 47:
                    break
                points.append(z)
            return points

        main = path(start, direction, 7, length / 7)
        self.tips.append((edge, main[-1]))
        lines = [main]
        for j, side in [(2, 1), (4, -1)]:
            if j < len(main):
                lines.append(
                    path(main[j], direction * complex(0.38, side), 4, length / 10)
                )
        if len(main) >= 6:
            # Long main cracks fork again from their middle.
            lines.append(path(main[3], direction * complex(-0.25, 0.6), 3, length / 12))
        self.cracks.append(
            {
                "tick": tick,
                "impulse": round(strength, 1),
                "lines": [
                    [(round(p.real, 2), round(p.imag, 2)) for p in line]
                    for line in lines
                    if len(line) > 1
                ],
            }
        )

    def paint(self, draw, sim, x, y, scale=1):
        rot = scale * complex(math.cos(sim.ball.angle), math.sin(sim.ball.angle))
        for hit in self.cracks:
            # Stronger impulses cut wider, brighter cracks.
            heat = min(1.0, hit.get("impulse", 2100) / 6000)
            glow = 0.7 + 0.9 * heat
            edge = ImageColor.getrgb(BALL["crack_halo"])
            dark = tuple(round(v * 0.42) for v in edge)
            halo = tuple(round(a + (b - a) * heat) for a, b in zip(dark, edge))
            for i, line in enumerate(hit["lines"]):
                n = 1 + max(0, sim.tick - hit["tick"] - i * 3)
                pts = [complex(a, b) * rot for a, b in line[:n]]
                if len(pts) < 2:
                    continue
                # Warm halo first: a wide, dimmer line under the bright core.
                draw.line(
                    [(x + p.real, y + p.imag) for p in pts],
                    halo,
                    max(1, round(scale * (3.2 if i == 0 else 2.0) * glow)),
                )
                draw.line(
                    [(x + p.real + scale, y + p.imag) for p in pts],
                    BALL["crack_bright"],
                    max(1, round(scale * (0.7 + 0.8 * heat))),
                )
                draw.line(
                    [(x + p.real, y + p.imag) for p in pts],
                    BALL["crack_dark"],
                    max(1, round(scale * (1 if i else 1.65) * (0.75 + 0.7 * heat))),
                )
