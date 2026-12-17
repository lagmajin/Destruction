"""A planar triangular spring lattice for visual crack propagation experiments.

Lengths and forces use lattice units. Springs carry axial load and are
irreversibly removed in tension. This is an illustrative discrete model.
"""

from dataclasses import dataclass
import math
import random


@dataclass
class Bond:
    a: int
    b: int
    length: float
    limit: float
    seam: tuple
    seam_nodes: tuple
    stiffness: float
    damping: float
    broken_at: int | None = None
    strain: float = 0


class BrittleLattice:
    def __init__(self, *, columns=25, rows=16, notch=.28, speed=.35,
                 strength=.065, disorder=.15, seed=7, twin=False, load_time=1.2,
                 grain_angle=0, strength_ratio=1, stiffness_ratio=1,
                 loading="grips", pulse=5, pulse_x=.28):
        values = (notch, speed, strength, disorder, load_time, grain_angle,
                  strength_ratio, stiffness_ratio, pulse, pulse_x)
        if not all(math.isfinite(v) for v in values) or not (
            0 <= notch <= .48 and 0 <= speed <= 2 and .02 <= strength <= .2
            and 0 <= disorder <= .6 and .2 <= load_time <= 1.6
            and 0 <= grain_angle <= 180 and 1 <= strength_ratio <= 4 and 1 <= stiffness_ratio <= 4
            and 0 <= pulse <= 12 and 0 <= pulse_x <= 1
            and 8 <= columns <= 50 and 6 <= rows <= 32
        ):
            raise ValueError("invalid lattice parameters")
        if type(columns) is not int or type(rows) is not int:
            raise ValueError("integer dimensions required")
        if loading not in ("grips", "pulse"):
            raise ValueError("invalid loading mode")
        self.columns, self.rows = columns, rows
        self.dt = .002
        self.stiffness, self.damping = 900., 2.5
        self.speed, self.load_time = speed, load_time
        self.tick = 0
        self.rest = [(col + .5 * (row % 2), row * math.sqrt(3) / 2)
                     for row in range(rows) for col in range(columns)]
        self.pos = [list(p) for p in self.rest]
        self.vel = [[0., 0.] for _ in self.rest]
        self.boundary = {i: (-1 if i < columns else 1)
                         for i in range(len(self.rest))
                         if i < columns or i >= (rows - 1) * columns}
        if loading == "pulse":
            self.boundary.clear()
            mid = (rows // 2 - .5) * math.sqrt(3) / 2
            x = (columns - .5) * pulse_x
            weights = [math.exp(-((px - x)**2 + (abs(py - mid) - .5)**2) / (2 * .9**2))
                       for px, py in self.rest]
            upper = sum(w for w, (_, y) in zip(weights, self.rest) if y > mid)
            lower = sum(w for w, (_, y) in zip(weights, self.rest) if y < mid)
            scale = (upper + lower) / 2
            for v, w, (_, y) in zip(self.vel, weights, self.rest):
                v[1] = pulse * w * scale / upper if y > mid else -pulse * w * scale / lower

        # Triangles provide the dual graph on which broken seams are drawn.
        triangles = []
        for row in range(rows - 1):
            for col in range(columns - 1):
                a = row * columns + col
                b, c, d = a + 1, a + columns, a + columns + 1
                triangles.extend(((a, b, c), (b, d, c)) if row % 2 == 0
                                 else ((a, b, d), (a, d, c)))
        centers = [tuple(sum(self.rest[i][k] for i in tri) / 3 for k in (0, 1))
                   for tri in triangles]
        edge_triangles = {}
        for t, (a, b, c) in enumerate(triangles):
            for pair in ((a, b), (b, c), (c, a)):
                edge_triangles.setdefault(tuple(sorted(pair)), []).append(t)
        rng = random.Random(seed)
        grain = math.radians(grain_angle)
        self.bonds = []
        mid_y = (rows // 2 - .5) * math.sqrt(3) / 2
        width = columns - .5
        for (a, b), tris in sorted(edge_triangles.items()):
            pa, pb = self.rest[a], self.rest[b]
            midpoint = tuple((pa[k] + pb[k]) / 2 for k in (0, 1))
            seam = (centers[tris[0]], centers[tris[1]] if len(tris) == 2 else midpoint)
            seam_nodes = (triangles[tris[0]], triangles[tris[1]] if len(tris) == 2 else (a, b))
            crosses = min(pa[1], pb[1]) < mid_y < max(pa[1], pb[1])
            notch_edge = crosses and (midpoint[0] < width * notch or
                                       (twin and midpoint[0] > width * (1 - notch)))
            direction = math.atan2(pb[1] - pa[1], pb[0] - pa[0])
            aligned = math.cos(direction - grain)**2
            # Normalize the directional factors to preserve the angular mean.
            strength_factor = (1 + (strength_ratio - 1) * aligned) / (1 + (strength_ratio - 1) / 2)
            stiffness_factor = (1 + (stiffness_ratio - 1) * aligned) / (1 + (stiffness_ratio - 1) / 2)
            limit = strength * strength_factor * (1 + rng.uniform(-disorder, disorder))
            self.bonds.append(Bond(a, b, math.dist(pa, pb), limit, seam, seam_nodes,
                                   self.stiffness * stiffness_factor,
                                   self.damping * math.sqrt(stiffness_factor),
                                   0 if notch_edge and notch > 0 else None))

    def step(self):
        forces = [[0., 0.] for _ in self.pos]
        for bond in self.bonds:
            if bond.broken_at is not None:
                continue
            a, b = bond.a, bond.b
            dx, dy = self.pos[b][0] - self.pos[a][0], self.pos[b][1] - self.pos[a][1]
            length = math.hypot(dx, dy)
            if length < 1e-12:
                continue
            bond.strain = (length - bond.length) / bond.length
            if bond.strain >= bond.limit:
                bond.broken_at = self.tick + 1
                continue
            nx, ny = dx / length, dy / length
            relative = ((self.vel[b][0] - self.vel[a][0]) * nx +
                        (self.vel[b][1] - self.vel[a][1]) * ny)
            force = bond.stiffness * (length - bond.length) + bond.damping * relative
            fx, fy = force * nx, force * ny
            forces[a][0] += fx
            forces[a][1] += fy
            forces[b][0] -= fx
            forces[b][1] -= fy
        # Ease the grips into motion and stop them at the prescribed opening.
        t = (self.tick + .5) * self.dt
        ramp = min(1., t / .1, max(0., (self.load_time - t) / .1))
        for i, (p, v, f) in enumerate(zip(self.pos, self.vel, forces)):
            if i in self.boundary:
                v[0] += f[0] * self.dt
                v[1] = self.boundary[i] * self.speed * ramp
            else:
                v[0] += f[0] * self.dt
                v[1] += f[1] * self.dt
            p[0] += v[0] * self.dt
            p[1] += v[1] * self.dt
        self.tick += 1

    def frame(self):
        return {"time": round(self.tick * self.dt, 4),
                "positions": [[round(x, 4), round(y, 4)] for x, y in self.pos],
                "broken": [i for i, b in enumerate(self.bonds) if b.broken_at is not None],
                "strain": [round(max(0., min(1., b.strain / b.limit)), 3) for b in self.bonds]}


def brittle_playback(*, notch=.28, speed=.35, strength=.065, disorder=.15, seed=7, twin=False,
                     load_time=1.2, grain_angle=0, strength_ratio=1, stiffness_ratio=1,
                     loading="grips", pulse=5, pulse_x=.28):
    if type(seed) is not int or not 0 <= seed <= 9999 or type(twin) is not bool:
        raise ValueError("invalid lattice seed or notch setting")
    sim = BrittleLattice(notch=notch, speed=speed, strength=strength, disorder=disorder,
                         seed=seed, twin=twin, load_time=load_time, grain_angle=grain_angle,
                         strength_ratio=strength_ratio, stiffness_ratio=stiffness_ratio,
                         loading=loading, pulse=pulse, pulse_x=pulse_x)
    frames = []
    for tick in range(801):
        # Preserve the early stress wave in pulse experiments for slow playback.
        if (loading == "pulse" and tick <= 100 and tick % 2 == 0) or (
            tick % 16 == 0 and (loading != "pulse" or tick > 100)
        ):
            frames.append(sim.frame())
        if tick < 800:
            sim.step()
    from crack_network import crack_network
    cracks = [(max(0, b.broken_at - 1), b.broken_at, *b.seam, b.a, b.b)
              for b in sim.bonds if b.broken_at is not None]
    network = crack_network(cracks)
    return {"fps": 1 / (sim.dt * 16), "frames": frames,
            "bonds": [{"a": b.a, "b": b.b, "seam": b.seam, "nodes": b.seam_nodes,
                       "limit": round(b.limit, 5)}
                      for b in sim.bonds],
            "events": {"junctions": len(network["junctions"]),
                       "joins": [t for t, *_ in network["joins"]],
                       "closures": [t for t, *_ in network["closures"]]},
            "params": {"notch": notch, "speed": speed, "strength": strength, "load_time": load_time,
                       "disorder": disorder, "seed": seed, "twin": twin, "grain_angle": grain_angle,
                       "strength_ratio": strength_ratio, "stiffness_ratio": stiffness_ratio,
                       "loading": loading, "pulse": pulse, "pulse_x": pulse_x}}
