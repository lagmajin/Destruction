"""Planar cross-section of a hollow circular vessel for visual experiments."""

import math
from dataclasses import dataclass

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
