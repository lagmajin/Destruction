"""Dynamic axial-bar model for visual progressive-collapse experiments."""

import math

from structure import Frame, analyze, make_frame, release_support


class DynamicFrame:
    def __init__(self, *, kind="building", strength=.52, load_scale=1, loss="member"):
        if not all(math.isfinite(v) for v in (strength, load_scale)) or not (
            .2 <= strength <= 3 and .2 <= load_scale <= 3 and loss in ("member", "support")
        ):
            raise ValueError("invalid dynamic structure parameters")
        self.frame = frame = make_frame(kind)
        self.strength, self.load_scale, self.loss = strength, load_scale, loss
        self.dt = 1 / 1440
        self.tick = 0
        self.trigger_tick = round(.4 / self.dt)
        self.floor = 80 if kind == "bridge" else 30
        self.mass = [.05 + load[1] / 180 for load in frame.loads]
        gravity_loads = [(0, m * 180) for m in self.mass]
        initial = analyze(Frame(frame.nodes, frame.members, frame.supports, gravity_loads, frame.trigger),
                          load_scale=load_scale)
        if initial["mechanism"]:
            raise ValueError("initial frame is a mechanism")
        self.pos = [[p[k] + d[k] for k in (0, 1)]
                    for p, d in zip(frame.nodes, initial["displacements"])]
        self.vel = [[0., 0.] for _ in frame.nodes]
        self.supports = dict(frame.supports)
        self.removed, self.released = set(), set()
        self.overload = [0] * len(frame.members)
        self.ratios = [r / strength for r in initial["ratios"]]
        self.lengths = [math.dist(frame.nodes[m.a], frame.nodes[m.b]) for m in frame.members]
        self.events = []
        self.triggered = False

    def step(self):
        frame, dt = self.frame, self.dt
        self.tick += 1
        if self.tick == self.trigger_tick:
            self.triggered = True
            if self.loss == "member":
                self.removed.add(frame.trigger)
                self.events.append((self.tick, "member", frame.trigger))
            else:
                node = release_support(frame)
                self.released.add(node)
                del self.supports[node]
                self.events.append((self.tick, "support", node))
        forces = [[0., m * 180 * self.load_scale] for m in self.mass]
        failures = []
        for i, member in enumerate(frame.members):
            if i in self.removed:
                self.ratios[i] = 0
                continue
            a, b = member.a, member.b
            dx, dy = self.pos[b][0] - self.pos[a][0], self.pos[b][1] - self.pos[a][1]
            length = math.hypot(dx, dy)
            if length < 1e-8:
                continue
            nx, ny = dx / length, dy / length
            k = member.stiffness / self.lengths[i]
            reduced = 1 / (1 / self.mass[a] + 1 / self.mass[b])
            damping = .5 * math.sqrt(k * reduced)
            relative = (self.vel[b][0] - self.vel[a][0]) * nx + (self.vel[b][1] - self.vel[a][1]) * ny
            elastic = k * (length - self.lengths[i])
            force = elastic + damping * relative
            fx, fy = force * nx, force * ny
            forces[a][0] += fx
            forces[a][1] += fy
            forces[b][0] -= fx
            forces[b][1] -= fy
            ratio = abs(elastic) / ((member.tension if elastic >= 0 else member.compression) * self.strength)
            self.ratios[i] = ratio
            self.overload[i] = self.overload[i] + 1 if self.triggered and ratio >= 1 else 0
            if self.overload[i] >= 8:
                failures.append(i)
        for i in failures:
            self.removed.add(i)
            self.events.append((self.tick, "member", i))
        for i, (p, v, f, mass) in enumerate(zip(self.pos, self.vel, forces, self.mass)):
            fixed = self.supports.get(i, (False, False))
            for axis in (0, 1):
                if fixed[axis]:
                    v[axis] = 0.
                else:
                    v[axis] += f[axis] / mass * dt
                    p[axis] += v[axis] * dt
            if not fixed[1] and p[1] > self.floor:
                p[1] = self.floor
                v[1] = -abs(v[1]) * .15
                v[0] *= .985


def dynamic_structure_playback(*, kind="building", strength=.52, load_scale=1, loss="member"):
    sim = DynamicFrame(kind=kind, strength=strength, load_scale=load_scale, loss=loss)
    stages = [{"removed": [], "released": [], "ratios": [], "mechanism": False, "unsupported": []}]
    frames, stage = [], 0
    for tick in range(4321):
        if tick % 48 == 0:
            frames.append({"nodes": [[round(x, 2), round(y, 2)] for x, y in sim.pos],
                           "ratios": [round(r, 3) for r in sim.ratios], "stage": stage})
        if tick == 4320:
            break
        count = len(sim.events)
        sim.step()
        if len(sim.events) != count:
            stage += 1
            stages.append({"removed": sorted(sim.removed), "released": sorted(sim.released),
                           "ratios": [], "mechanism": False, "unsupported": []})
    frame = sim.frame
    return {"fps": 30, "frames": frames, "members": [(m.a, m.b, m.kind) for m in frame.members],
            "supports": list(frame.supports), "floor": sim.floor, "stages": stages,
            "events": [(round(t * sim.dt, 4), kind, i) for t, kind, i in sim.events],
            "params": {"kind": kind, "strength": strength, "load_scale": load_scale,
                       "loss": loss, "mode": "dynamic"}}
