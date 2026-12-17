"""Voronoi panel and a shortest-path approximation to a fracture front."""

import heapq
import math
import random
from dataclasses import dataclass
from functools import lru_cache

from pymunk import Vec2d as V


@dataclass(frozen=True)
class Material:
    threshold: float  # critical speed for the reference ball
    reach: float  # decay length at unit excess energy
    wave: float  # propagation speed, px/s
    density: float
    bounce: float
    friction: float
    grain: float  # cell aspect ratio
    count: int
    focus: int


MATERIALS = {
    "glass": Material(500, 345, 3700, 0.00065, 0.41, 0.58, 1, 68, 40),
    "wood": Material(555, 220, 2100, 0.00036, 0.30, 0.73, 4, 55, 16),
    "concrete": Material(605, 175, 1500, 0.0011, 0.18, 0.85, 1.15, 86, 30),
}

# Fraction of a wave's amplitude that survives crossing one seam, and the
# amplitude below which the front is considered arrested.
WAVE_TRANSMISSION = 0.96
ARREST = 0.05


def cells(seed=7, material="glass", x=640, grain_angle=0):
    for poly in _layout(seed, material, x, grain_angle):
        yield list(poly)


@lru_cache(maxsize=32)
def _layout(seed, material, x, grain_angle=0):
    # Only immutable vertices are shared. Live bodies belong to a single trial.
    return tuple(_clip_cells(seed, material, x, grain_angle))


def _clip_cells(seed, material, x, grain_angle):
    spec = MATERIALS[material]
    if not math.isfinite(grain_angle) or not -90 <= grain_angle <= 90:
        raise ValueError("grain angle must be in [-90, 90] degrees")
    rotation = math.radians(grain_angle)
    rng = random.Random(seed)
    sites = [
        V(rng.uniform(224, 1056), rng.uniform(306, 374)) for _ in range(spec.count)
    ]
    sites += [V(rng.gauss(x, 38), rng.uniform(306, 374)) for _ in range(spec.focus)]
    for p in sites:
        vertices = [V(224, 306), V(1056, 306), V(1056, 374), V(224, 374)]
        left, top, right, bottom = 224, 306, 1056, 374
        for q in sites:
            if p == q:
                continue
            # Weighted distance stretches cells parallel to the grain.
            if rotation:
                local = (q - p).rotated(-rotation)
                normal = V(local.x / spec.grain**2, local.y).rotated(rotation)
                nx, ny = normal
            else:
                nx, ny = (q.x - p.x) / spec.grain**2, q.y - p.y
            mx, my = (p.x + q.x) * 0.5, (p.y + q.y) * 0.5
            # If the most distant box corner is kept, no edge can be cut.
            far_x = right if nx > 0 else left
            far_y = bottom if ny > 0 else top
            if (far_x - mx) * nx + (far_y - my) * ny <= 0:
                continue
            signed = [(v.x - mx) * nx + (v.y - my) * ny for v in vertices]
            if max(signed) <= 0:
                continue
            out = []
            for i, a in enumerate(vertices):
                j = (i + 1) % len(vertices)
                u, v = signed[i], signed[j]
                if u <= 0:
                    out.append(a)
                if u * v < 0:
                    out.append(a + (vertices[j] - a) * (u / (u - v)))
            if not out:
                vertices = []
                break
            vertices = out
            xs, ys = zip(*vertices)
            left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
        if vertices:
            yield tuple(vertices)


class Front:
    """Stress front advanced tick by tick over a panel's seam graph.

    Unlike :meth:`Panel.wave`, which solves the whole field at once, the
    front keeps its state so detached cells can block it while it moves.
    Arrival times are in ticks at the material's wave speed.

    Retired from the main pipeline: :class:`Impact` uses
    :meth:`Panel.wave`, so this class is only exercised by its test. It is
    kept as an experimental solver for stateful, blocked fronts.
    """

    def __init__(self, panel, root, amplitude, tick=0):
        self.panel = panel
        self.tick = tick
        self.start = tick
        self.decay = max(panel.spec.reach, 1.0) * (1 + max(amplitude, 0))
        self.reached = {root: (tick, amplitude)}
        self.queue = [(tick, 0.0, root, amplitude)]

    def advance(self, until, blocked=(), hz=480):
        """Run the front up to tick ``until`` and return newly reached cells."""
        panel, decay = self.panel, self.decay
        fresh = []
        while self.queue and self.queue[0][0] <= until:
            tick, cost, i, amp = heapq.heappop(self.queue)
            if self.reached.get(i, (float("inf"),))[0] < tick or i in blocked:
                continue
            if i not in self.reached:
                self.reached[i] = (tick, amp)
                fresh.append(i)
            for j in panel.neighbors[i]:
                if j in blocked or j in self.reached:
                    continue
                delta = panel.centers[i] - panel.centers[j]
                step = panel.travel(delta)
                nxt = amp * WAVE_TRANSMISSION * math.exp(-step / decay)
                if nxt < ARREST:
                    continue
                total = cost + step
                heapq.heappush(
                    self.queue,
                    (self.start + math.ceil(total * hz / panel.spec.wave), total, j, nxt),
                )
        self.tick = until
        return fresh


class Panel:
    def __init__(self, seed, material, x, grain_angle=0):
        self.spec = MATERIALS[material]
        self.grain_angle = math.radians(grain_angle)
        self.polys = list(cells(seed, material, x, grain_angle))
        self.centers = [sum(poly, V(0, 0)) / len(poly) for poly in self.polys]
        self.neighbors = [[] for _ in self.polys]
        self.supports = set()
        self.seams = {}
        edges = {}
        for i, poly in enumerate(self.polys):
            for a, b in zip(poly, poly[1:] + poly[:1]):
                if min(a.y, b.y) > 373.999 and (
                    min(a.x, b.x) < 274 or max(a.x, b.x) > 1006
                ):
                    self.supports.add(i)
                key = tuple(sorted((round(v.x, 5), round(v.y, 5)) for v in (a, b)))
                if key in edges:
                    j = edges[key]
                    self.seams[key] = (i, j)
                    self.neighbors[i].append(j)
                    self.neighbors[j].append(i)
                else:
                    edges[key] = i
        self.shared = {
            (min(i, j), max(i, j)): key for key, (i, j) in self.seams.items()
        }

    def travel(self, delta):
        """Distance in the material's grain-aligned propagation metric."""
        local = delta.rotated(-self.grain_angle) if self.grain_angle else delta
        return V(local.x, local.y * self.spec.grain**0.65).length

    def distances(self, contact, *, root=None, exclude=()):
        """Least travel cost through connected cells, with wood grain bias."""
        if root is None:
            root = min(
                range(len(self.polys)),
                key=lambda i: self.centers[i].get_distance(contact),
            )
        costs = {root: 0.0}
        queue = [(0.0, root)]
        while queue:
            d, i = heapq.heappop(queue)
            if d > costs[i]:
                continue
            for j in self.neighbors[i]:
                if j in exclude:
                    continue
                delta = self.centers[i] - self.centers[j]
                cost = d + self.travel(delta)
                if cost < costs.get(j, float("inf")):
                    costs[j] = cost
                    heapq.heappush(queue, (cost, j))
        return costs

    def wave(self, contact, ratio, *, root=None, exclude=(), parents=None):
        """Stress-wave amplitude reaching each cell from one impact.

        The front walks least-cost paths through seams. Crossing a seam
        costs transmission loss, and the amplitude damps geometrically
        with travel distance; the front arrests once it is negligible.
        Cells with amplitude >= 1 separate, and weaker arrivals deposit
        partial damage that a later wave can complete.
        """
        if root is None:
            root = min(
                range(len(self.polys)),
                key=lambda i: self.centers[i].get_distance(contact),
            )
        # Higher impact ratios keep the wave above the toughness farther.
        decay = max(self.spec.reach, 1.0) * (1 + max(ratio, 0))
        costs = {root: 0.0}
        amps = {root: ratio}
        queue = [(0.0, root)]
        while queue:
            d, i = heapq.heappop(queue)
            if d > costs[i]:
                continue
            for j in self.neighbors[i]:
                if j in exclude:
                    continue
                delta = self.centers[i] - self.centers[j]
                step = self.travel(delta)
                cost = d + step
                amp = amps[i] * WAVE_TRANSMISSION * math.exp(-step / decay)
                if amp < ARREST:
                    continue
                if cost < costs.get(j, float("inf")):
                    costs[j] = cost
                    amps[j] = amp
                    if parents is not None:
                        parents[j] = i
                    heapq.heappush(queue, (cost, j))
        return {i: (costs[i], amps[i]) for i in costs}

    def unsupported(self, detached):
        held = self.supports - detached
        stack = list(held)
        while stack:
            for j in self.neighbors[stack.pop()]:
                if j not in detached and j not in held:
                    stack.append(j)
                    held.add(j)
        return set(range(len(self.polys))) - held - detached

    def cracks(self, x, ratio, tick, hz, *, field=None, parents=None):
        """Incipient cracks along the wave front. They can arrest before separation.

        A caller that already solved the field for separation can pass it
        in, together with its parent cells, to avoid a second solve.
        """
        if ratio < 0.82:
            return []
        if field is None or parents is None:
            parents = {}
            field = self.wave(V(x, 306), ratio, parents=parents)
        # Superpose every path's contribution for the display, capped at the
        # source amplitude. Separation still uses the least-cost field.
        decay = max(self.spec.reach, 1.0) * (1 + max(ratio, 0))
        load = {i: amp for i, (_, amp) in field.items()}
        for j, i in parents.items():
            delta = self.centers[i] - self.centers[j]
            step = self.travel(delta)
            load[j] += field[i][1] * WAVE_TRANSMISSION * math.exp(-step / decay)
        for j in load:
            load[j] = min(ratio, load[j])

        def arrival(i):
            # Crack speed follows the remaining stress, up to the material's
            # wave speed, so tips slow down as they approach arrest.
            speed = self.spec.wave * min(1.0, max(.2, load[i]))
            return tick + field[i][0] * hz / (speed * 2.8)

        out = []
        drawn = set()
        for j, i in parents.items():
            if load[j] < .5:
                continue
            key = self.shared.get((min(i, j), max(i, j)))
            if key is None:
                continue
            drawn.add(key)
            out.append((arrival(i), arrival(j), *key, i, j))
        # Side branches: the strongest seam from a cell that the tree did not
        # use. Superposed load can stay high there, so the display becomes a
        # network instead of one spanning tree.
        for j in parents:
            if load[j] < .6:
                continue
            best = None
            for k in self.neighbors[j]:
                key = self.shared.get((min(j, k), max(j, k)))
                if key is None or key in drawn or k not in field:
                    continue
                if k == parents.get(j) or parents.get(k) == j:
                    continue
                if load[k] >= .6 and (best is None or load[k] > load[best]):
                    best = k
            if best is None:
                continue
            key = self.shared[(min(j, best), max(j, best))]
            drawn.add(key)
            start, end = sorted((arrival(j), arrival(best)))
            if end > start:
                out.append((start, end, *key, j, best))
        # Grow each visible seam from its endpoint nearest the impact. The
        # canonical shared-edge order is spatial, independent of wave travel.
        origin = V(x, 306)
        oriented = []
        for start, end, a, b, i, j in sorted(out):
            if V(*a).get_distance_squared(origin) > V(*b).get_distance_squared(origin):
                a, b = b, a
            oriented.append((start, end, a, b, i, j))
        return oriented
