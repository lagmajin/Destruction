"""Illustrative, normalized models for four material degradation modes."""

import math
import random

from brittle_lattice import BrittleLattice


def compression(*, strain=.22, strength=1, confinement=False, seed=7, material="concrete"):
    if not (.03 <= strain <= .35 and .5 <= strength <= 2 and type(confinement) is bool
            and type(seed) is int and 0 <= seed <= 9999 and material in ("concrete", "stone")):
        raise ValueError("invalid compression parameters")
    mesh = BrittleLattice(columns=11, rows=7, notch=0, speed=0, disorder=.22, seed=seed)
    bonds = mesh.bonds
    compression_limit, tension_limit, stiffness = ((.105, .038, 900) if material == "concrete"
                                                    else (.13, .028, 1200))
    x0, x1 = min(p[0] for p in mesh.rest), max(p[0] for p in mesh.rest)
    top, bottom = list(range(11)), list(range(66, 77))
    height = mesh.rest[bottom[0]][1]
    frames, reaction = [], 0.
    for tick in range(801):
        t = min(1., tick / 600)
        opening = strain * height * (t*t*(3-2*t))
        if tick % 16 == 0:
            frames.append({"positions": [[round(x, 3), round(y, 3)] for x, y in mesh.pos],
                           "broken": [i for i, b in enumerate(bonds) if b.broken_at is not None],
                           "load": round(reaction, 3), "opening": round(opening, 3)})
        if tick == 800:
            break
        forces = [[0., 0.] for _ in mesh.pos]
        for i, b in enumerate(bonds):
            if b.broken_at is not None:
                continue
            a, c = b.a, b.b
            dx, dy = mesh.pos[c][0]-mesh.pos[a][0], mesh.pos[c][1]-mesh.pos[a][1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                continue
            e = (length-b.length)/b.length
            # Compression crushes bonds, while lateral tension splits them.
            limit = (compression_limit if e < 0 else tension_limit) * strength * b.limit / .065
            if abs(e) > limit:
                b.broken_at = tick+1
                continue
            nx, ny = dx/length, dy/length
            rel = (mesh.vel[c][0]-mesh.vel[a][0])*nx + (mesh.vel[c][1]-mesh.vel[a][1])*ny
            f = stiffness*(length-b.length) + 3*rel
            for k, n in enumerate((nx, ny)):
                forces[a][k] += f*n
                forces[c][k] -= f*n
        # Short-range repulsion keeps separated nodes from passing through each other.
        buckets = {}
        for i, (x, y) in enumerate(mesh.pos):
            cell = (math.floor(x), math.floor(y))
            for gx in range(cell[0]-1, cell[0]+2):
                for gy in range(cell[1]-1, cell[1]+2):
                    for j in buckets.get((gx, gy), ()):
                        dx, dy = x-mesh.pos[j][0], y-mesh.pos[j][1]
                        d = math.hypot(dx, dy)
                        if 1e-8 < d < .76:
                            f = 1800*(.76-d)/d
                            forces[i][0] += f*dx
                            forces[i][1] += f*dy
                            forces[j][0] -= f*dx
                            forces[j][1] -= f*dy
            buckets.setdefault(cell, []).append(i)
        reaction = sum(abs(forces[i][1]) for i in bottom)
        dt = .002
        for i, (p, v, f) in enumerate(zip(mesh.pos, mesh.vel, forces)):
            if i in top or i in bottom:
                v[1] = 0.
                p[1] = opening if i in top else height
            else:
                v[1] += f[1]*dt
                p[1] += v[1]*dt
            v[0] += f[0]*dt
            p[0] += v[0]*dt
            if i == 71 or confinement and not x0 <= p[0] <= x1:
                p[0] = mesh.rest[i][0] if i == 71 else max(x0, min(x1, p[0]))
                v[0] = 0.
    return {"mode": "compression", "frames": frames, "fps": 31.25,
            "bonds": [{"a": b.a, "b": b.b, "nodes": b.seam_nodes} for b in bonds],
            "rest": mesh.rest, "top": top, "bottom": bottom,
            "params": {"strain": strain, "strength": strength, "confinement": confinement, "seed": seed,
                       "material": material}}


def torsion(*, turns=1.5, strength=1, material="brittle", waist=1):
    if not (.1 <= turns <= 3 and .5 <= strength <= 2 and material in ("brittle", "ductile")
            and .5 <= waist <= 1):
        raise ValueError("invalid torsion parameters")
    count, dt, stiffness = 25, .001, 1200.
    radii = [1-(1-waist)*math.exp(-((i-12)/3)**2) for i in range(count)]
    radii_links = [(a+b)/2 for a, b in zip(radii, radii[1:])]
    stiffness_links = [stiffness*r**4 for r in radii_links]
    angles, velocity = [0.]*count, [0.]*count
    broken, frames, events = set(), [], []
    plastic = [0.]*(count-1)
    rest = [0.]*(count-1)
    for tick in range(1601):
        t = tick*dt
        if tick % 32 == 0:
            frames.append({"angles": [round(a, 4) for a in angles], "broken": sorted(broken),
                           "plastic": [round(p, 4) for p in plastic],
                           "shear": [round(radii_links[i]*abs(angles[i+1]-angles[i]-rest[i]), 4)
                                     if i not in broken else 0 for i in range(count-1)],
                           "torque": round(max((abs(stiffness_links[i]*(angles[i+1]-angles[i]-rest[i]))
                                                for i in range(count-1) if i not in broken), default=0), 2)})
        if tick == 1600:
            break
        force = [0.]*count
        for i in range(count-1):
            if i in broken:
                continue
            delta = angles[i+1]-angles[i]-rest[i]
            radius = radii_links[i]
            if material == "ductile" and radius*abs(delta) > .12*strength:
                change = math.copysign(abs(delta)-.12*strength/radius, delta)
                rest[i] += change
                plastic[i] += radius*abs(change)
                delta -= change
            torque = stiffness_links[i]*delta + 2*radius**4*(velocity[i+1]-velocity[i])
            limit = (.16 if material == "brittle" else .30)*strength
            if i == 12:
                limit *= .5
            if i < 2 or i >= count-3:
                limit *= 2
            tear = .22*strength*(.5 if i == 12 else 2 if i < 2 or i >= count-3 else 1)
            if radius*abs(delta) >= limit or plastic[i] >= tear:
                broken.add(i)
                events.append((round(t, 3), i))
                continue
            force[i] += torque
            force[i+1] -= torque
        for i in range(1, count-1):
            velocity[i] += force[i]*dt
            angles[i] += velocity[i]*dt
        u = min(1., (t+dt)/1.2)
        target = turns*math.tau*u*u*(3-2*u)
        velocity[-1] = (target-angles[-1])/dt
        angles[-1] = target
    return {"mode": "torsion", "frames": frames, "fps": 31.25, "events": events, "radii": radii,
            "params": {"turns": turns, "strength": strength, "material": material, "waist": waist}}


def diffuse_temperature(temp, edges, broken, diffusivity):
    """Exchange heat across intact bonds, conserving the interior sum."""
    nxt = temp[:]
    for i, (a, b, _) in enumerate(edges):
        if i in broken:
            continue
        flux = diffusivity*(temp[b]-temp[a])
        nxt[a] += flux
        nxt[b] -= flux
    return nxt


def thermal(*, shock=1, rate=1, material="glass", seed=7, direction="cool", surface="edges"):
    if not (.5 <= shock <= 2 and .2 <= rate <= 3 and material in ("glass", "ceramic")
            and type(seed) is int and 0 <= seed <= 9999 and direction in ("cool", "heat")
            and surface in ("edges", "left")):
        raise ValueError("invalid thermal parameters")
    w, h = 24, 14
    temp = [1. if direction == "cool" else 0.]*(w*h)
    target = 0. if direction == "cool" else 1.
    stress = [0.]*(w*h)
    rng = random.Random(seed)
    edges = []
    for y in range(h):
        for x in range(w):
            a = y*w+x
            for b in ([a+1] if x+1 < w else []) + ([a+w] if y+1 < h else []):
                edges.append((a, b, rng.uniform(.75, 1.25)))
    broken, frames, events = set(), [], []
    for tick in range(241):
        if tick % 4 == 0:
            frames.append({"temperature": [round(t, 3) for t in temp], "broken": sorted(broken),
                           "stress": [round(v, 3) for v in stress]})
        if tick == 240:
            break
        nxt = diffuse_temperature(temp, edges, broken, .18 if material == "glass" else .16)
        for y in range(h):
            for x in range(w):
                i = y*w+x
                if x == 0 or surface == "edges" and (y == 0 or y == h-1):
                    nxt[i] += min(.95, .32*rate)*(target-nxt[i])
        temp = nxt
        # Recompute connected regions so separated pieces relax independently.
        adj = [[] for _ in temp]
        for j, (a, b, _) in enumerate(edges):
            if j not in broken:
                adj[a].append(b)
                adj[b].append(a)
        means, seen = [0.]*len(temp), set()
        for i in range(len(temp)):
            if i in seen:
                continue
            group, stack = [], [i]
            seen.add(i)
            while stack:
                a = stack.pop()
                group.append(a)
                for b in adj[a]:
                    if b not in seen:
                        seen.add(b)
                        stack.append(b)
            mean = sum(temp[a] for a in group)/len(group)
            for a in group:
                means[a] = mean
        stress = [max(0., means[i]-temp[i])*shock for i in range(len(temp))]
        for j, (a, b, flaw) in enumerate(edges):
            if j not in broken and (stress[a]+stress[b])/2 > (.25 if material == "glass" else .34)*flaw:
                broken.add(j)
                events.append((tick+1, j))
    return {"mode": "thermal", "width": w, "height": h, "edges": [(a,b) for a,b,_ in edges],
            "frames": frames, "events": events, "fps": 20,
            "params": {"shock": shock, "rate": rate, "material": material, "seed": seed,
                       "direction": direction, "surface": surface}}


def combustion(*, exposure=1, side="top", material="paper", seed=7):
    if not (.5 <= exposure <= 2 and side in ("top", "bottom")
            and material in ("paper", "wood") and type(seed) is int and 0 <= seed <= 9999):
        raise ValueError("invalid degradation parameters")
    n, layers = 32, 4 if material == "paper" else 6
    diffusivity = .18 if material == "paper" else .14
    heat = [[0.]*n for _ in range(layers)]
    char = [[0.]*n for _ in range(layers)]
    ash = [[0.]*n for _ in range(layers)]
    rng = random.Random(seed)
    variation = [[rng.uniform(.85, 1.15) for _ in range(n)] for _ in range(layers)]
    frames = []
    for tick in range(241):
        if tick % 4 == 0:
            segments, x, y, angle = [], 0., 0., 0.
            for i in range(n):
                upper, lower = char[0][i], char[-1][i]
                c = sum(row[i] for row in char)/layers
                a = sum(row[i] for row in ash)/layers
                angle += (upper-lower)*(.17 if material == "paper" else .09)
                length = (1-.27*c-.5*a)
                x1, y1 = x+length*math.cos(angle), y+length*math.sin(angle)
                segments.append({"a": [round(x, 3), round(y, 3)], "b": [round(x1, 3), round(y1, 3)],
                                 "char": round(c, 3), "ash": round(a, 3), "angle": round(angle, 3)})
                x, y = x1, y1
            frames.append({"segments": segments,
                           "layers": [[[round(char[r][i], 3), round(ash[r][i], 3)]
                                       for i in range(n)] for r in range(layers)]})
        if tick == 240:
            break
        new = [row[:] for row in heat]
        for r in range(layers):
            for i in range(n):
                neighbors = [heat[rr][ii] for rr, ii in ((r-1,i),(r+1,i),(r,i-1),(r,i+1))
                             if 0 <= rr < layers and 0 <= ii < n]
                new[r][i] = heat[r][i]+diffusivity*sum(v-heat[r][i] for v in neighbors)
                if i < 2 and r == (0 if side == "top" else layers-1):
                    new[r][i] += .25*exposure*(1-new[r][i])
                char[r][i] = min(1., char[r][i]+max(0., new[r][i]-.3)*.045*variation[r][i])
                ash[r][i] = min(char[r][i], ash[r][i]+max(0., char[r][i]-.68)*.045)
        heat = new
    particles, emitted = [], set()
    for frame_index, frame in enumerate(frames):
        now = frame_index/20
        for i, segment in enumerate(frame["segments"]):
            if segment["ash"] >= .4 and i not in emitted:
                emitted.add(i)
                x, y = ((segment["a"][k]+segment["b"][k])/2 for k in (0, 1))
                for _ in range(3):
                    particles.append((now, x, y, rng.uniform(-.7, .7), rng.uniform(-1.1, -.2)))
        frame["particles"] = [[round(x+vx*(now-t), 3), round(y+vy*(now-t)+.45*(now-t)**2, 3)]
                              for t, x, y, vx, vy in particles if now-t <= 2]
    return {"mode": "combustion", "frames": frames, "fps": 20,
            "params": {"exposure": exposure, "side": side, "material": material, "seed": seed}}


MODELS = {"compression": compression, "torsion": torsion, "thermal": thermal, "combustion": combustion}


def failure_playback(mode, **params):
    if mode not in MODELS:
        raise ValueError("unknown failure mode")
    import inspect
    try:
        inspect.signature(MODELS[mode]).bind(**params)
    except TypeError as error:
        raise ValueError("unknown failure parameter") from error
    return MODELS[mode](**params)
