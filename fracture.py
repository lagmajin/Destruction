"""Voronoi panel and a shortest-path approximation to a fracture front."""

import heapq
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


def cells(seed=7, material="glass", x=640):
    for poly in _layout(seed, material, x):
        yield list(poly)


@lru_cache(maxsize=32)
def _layout(seed, material, x):
    # Only immutable vertices are shared. Live bodies belong to a single trial.
    return tuple(_clip_cells(seed, material, x))


def _clip_cells(seed, material, x):
    spec = MATERIALS[material]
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


class Panel:
    def __init__(self, seed, material, x):
        self.spec = MATERIALS[material]
        self.polys = list(cells(seed, material, x))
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
                cost = d + V(delta.x, delta.y * self.spec.grain**0.65).length
                if cost < costs.get(j, float("inf")):
                    costs[j] = cost
                    heapq.heappush(queue, (cost, j))
        return costs

    def unsupported(self, detached):
        held = self.supports - detached
        stack = list(held)
        while stack:
            for j in self.neighbors[stack.pop()]:
                if j not in detached and j not in held:
                    stack.append(j)
                    held.add(j)
        return set(range(len(self.polys))) - held - detached

    def cracks(self, x, ratio, tick, hz):
        """Incipient cracks along a tree of seams. They can arrest before separation."""
        if ratio < 0.82:
            return []
        graph = {}
        for a, b in self.seams:
            if a == b:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = V(dx, dy * self.spec.grain**0.65).length
            graph.setdefault(a, []).append((b, length))
            graph.setdefault(b, []).append((a, length))
        root = min(graph, key=lambda a: V(*a).get_distance((x, 306)))
        budget = 45 + self.spec.reach * (ratio - 0.82)
        costs = {root: 0.0}
        queue = [(0.0, root)]
        parent = {}
        while queue:
            d, a = heapq.heappop(queue)
            if d > costs[a]:
                continue
            for b, length in graph[a]:
                cost = d + length
                if cost <= budget and cost < costs.get(b, float("inf")):
                    costs[b] = cost
                    parent[b] = a
                    heapq.heappush(queue, (cost, b))

        # Trace the furthest tips in angular sectors back to the impact.
        import math

        tips = {}
        for b in parent:
            angle = math.atan2(b[1] - root[1], b[0] - root[0])
            sector = round(angle * 8 / math.pi)
            if costs[b] > costs.get(tips.get(sector), 0):
                tips[sector] = b
        selected = set()
        for b in tips.values():
            while b in parent and b not in selected:
                selected.add(b)
                b = parent[b]

        def arrival(a):
            return tick + costs[a] * hz / (self.spec.wave * 2.8)

        return sorted(
            (
                arrival(parent[b]),
                arrival(b),
                parent[b],
                b,
                *self.seams[tuple(sorted((parent[b], b)))],
            )
            for b in selected
        )
