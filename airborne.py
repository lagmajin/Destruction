"""Bounded friction-work events for the visual dust and suspended plume."""

import math


def friction_work(impulse, relative_velocity, normal):
    """Estimate sliding work from tangential impulse and post-contact slip."""
    tangent = normal.perpendicular()
    return abs(impulse.dot(tangent) * relative_velocity.dot(tangent))


class FrictionEvents:
    """Accumulate sliding work per contact and emit bounded visual events."""

    def __init__(self, threshold=1500.0, limit=256, interval=12):
        if not math.isfinite(threshold) or threshold <= 0 or limit < 0:
            raise ValueError("invalid friction event limits")
        if interval < 0:
            raise ValueError("invalid friction event interval")
        self.threshold, self.limit, self.interval = threshold, limit, interval
        self.work = {}
        self.last = {}
        self.events = []

    def observe(self, tick, pair, root, point, work, speed):
        if len(self.events) >= self.limit or not math.isfinite(work) or work <= 0:
            return
        key = tuple(sorted(pair))
        if tick - self.last.get(key, -self.interval) < self.interval:
            return
        total = self.work.get(key, 0.0) + work
        if total >= self.threshold:
            self.events.append({"tick": tick, "root": root, "point": tuple(round(v, 2) for v in point),
                                "work": round(total, 2), "speed": round(speed, 2)})
            total = 0.0
            self.last[key] = tick
        self.work[key] = total
