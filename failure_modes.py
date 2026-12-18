"""Illustrative, normalized models for nine material failure and loading modes."""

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


def blast(*, charge=1., strength=1., seed=7, columns=19, rows=12):
    """Radial blast overpressure from an off-plate charge (normalized VFX load).

    Node i is reached after t_arr=r_i/c. For tau=t-t_arr in [0, td] a Friedlander-like
    positive pressure p_peak(r)(1-tau/td) exp(-a tau/td) pushes radially outward from the
    charge and decays with stand-off (a bounded monotone stand-in for the
    Hopkinson-Cranz scaled distance Z=r/W^(1/3), not a calibrated blast law). Differential
    acceleration stretches bonds, which break at the same tensile strain limit as the
    lattice. Debris is free (no grips or floor) and air drag damps the cloud; gravity and
    floor impacts are left to the rigid-body Impact/lettering paths.
    """
    if not (.3 <= charge <= 3 and .5 <= strength <= 2 and type(seed) is int
            and 0 <= seed <= 9999 and type(columns) is int and type(rows) is int
            and 8 <= columns <= 50 and 6 <= rows <= 32):
        raise ValueError("invalid blast parameters")
    mesh = BrittleLattice(columns=columns, rows=rows, notch=0, speed=0, disorder=.18,
                          seed=seed, strength=.065)
    mesh.boundary.clear()  # free debris: no press platens or grips
    bonds, dt = mesh.bonds, mesh.dt
    xs = [p[0] for p in mesh.rest]
    ys = [p[1] for p in mesh.rest]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    width, height = xmax-xmin, ymax-ymin
    cx, cy = xmin-.55*height, (ymin+ymax)/2
    shock_c, t_duration, alpha, p_scale, drag = 34., .16, 1.3, 260., .9
    r0 = [math.hypot(rx-cx, ry-cy) for rx, ry in mesh.rest]
    t_arr = [r/shock_c for r in r0]
    t_cross = max(r0)/shock_c
    r_ref = max(height, 1.)
    frames, n = [], len(mesh.pos)
    for tick in range(601):
        t = tick*dt
        if tick % 16 == 0:
            front = shock_c*t
            fade = max(0., 1.-max(0., t-t_cross)/.35)
            frames.append({"positions": [[round(x, 3), round(y, 3)] for x, y in mesh.pos],
                           "broken": [i for i, b in enumerate(bonds) if b.broken_at is not None],
                           "strain": [round(max(0., min(1., b.strain/b.limit)), 3) for b in bonds],
                           "wave": [round(cx, 3), round(cy, 3), round(front, 3), round(fade, 3)]})
        if tick == 600:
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
            b.strain = (length-b.length)/b.length
            if b.strain >= b.limit*strength:
                b.broken_at = tick+1
                continue
            nx, ny = dx/length, dy/length
            rel = (mesh.vel[c][0]-mesh.vel[a][0])*nx + (mesh.vel[c][1]-mesh.vel[a][1])*ny
            f = mesh.stiffness*(length-b.length) + mesh.damping*rel
            fx, fy = f*nx, f*ny
            forces[a][0] += fx
            forces[a][1] += fy
            forces[c][0] -= fx
            forces[c][1] -= fy
        for i, (px, py) in enumerate(mesh.pos):
            tau = t-t_arr[i]
            if 0. <= tau <= t_duration:
                r = r0[i]
                p_peak = p_scale*charge/(1.+(r/r_ref)**2)
                fried = (1-tau/t_duration)*math.exp(-alpha*tau/t_duration)
                p = p_peak*fried
                dxn, dyn = px-cx, py-cy
                d = math.hypot(dxn, dyn) or 1e-6
                forces[i][0] += p*dxn/d
                forces[i][1] += p*dyn/d
        # Short-range repulsion keeps shock-compressed nodes from interpenetrating.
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
        damp = math.exp(-drag*dt)
        for i, (p, v, f) in enumerate(zip(mesh.pos, mesh.vel, forces)):
            v[0] = (v[0]+f[0]*dt)*damp
            v[1] = (v[1]+f[1]*dt)*damp
            p[0] += v[0]*dt
            p[1] += v[1]*dt
    return {"mode": "blast", "frames": frames, "fps": 31.25,
            "bonds": [{"a": b.a, "b": b.b, "nodes": b.seam_nodes} for b in bonds],
            "rest": mesh.rest, "charge_center": [cx, cy],
            "params": {"charge": charge, "strength": strength, "seed": seed,
                       "columns": columns, "rows": rows}}


def penetration(*, speed=24., strength=1., seed=7, columns=19, rows=12):
    """Localized projectile/cutter perforation: swept contact, plug and residual speed.

    Unlike blast's stationary radial overpressure, a compact nose of radius R travels
    +x and shoves overlapped nodes forward/outward. Bonds under the swept nose are
    severed (the cut/hole) and surrounding bonds tear by the tensile strain limit
    (spall/plug). The projectile loses the x-impulse it delivers plus a fracture impulse
    per severed bond scaled by material resistance; it arrests at vp=0 before the back
    face or exits with residual vp. Normalized VFX model: no calibrated ballistic limit,
    no floor/gravity; free impacts and stacking belong to the rigid Impact/lettering paths.
    """
    if not (8 <= speed <= 42 and .5 <= strength <= 2 and type(seed) is int
            and 0 <= seed <= 9999 and type(columns) is int and type(rows) is int
            and 8 <= columns <= 50 and 6 <= rows <= 32):
        raise ValueError("invalid penetration parameters")
    mesh = BrittleLattice(columns=columns, rows=rows, notch=0, speed=0, disorder=.18,
                          seed=seed, strength=.065)
    mesh.boundary.clear()
    bonds, dt = mesh.bonds, mesh.dt
    xs = [p[0] for p in mesh.rest]
    ys = [p[1] for p in mesh.rest]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    cy = (ymin+ymax)/2
    R, Fc, M, j_cut, drag, influence = 1.15, 260., 60., 6., .9, 1.15*1.7
    px, py, vp, state = xmin-R-1., cy, float(speed), 0

    def tool():
        return [round(px, 3), round(py, 3), R, round(max(0., vp), 3), state]

    frames = []
    for tick in range(701):
        if tick % 16 == 0:
            frames.append({"positions": [[round(x, 3), round(y, 3)] for x, y in mesh.pos],
                           "broken": [i for i, b in enumerate(bonds) if b.broken_at is not None],
                           "strain": [round(max(0., min(1., b.strain/b.limit)), 3) for b in bonds],
                           "tool": tool()})
        if tick == 700:
            break
        forces = [[0., 0.] for _ in mesh.pos]
        cut, reaction = 0, 0.
        for i, b in enumerate(bonds):
            if b.broken_at is not None:
                continue
            a, c = b.a, b.b
            pa, pc = mesh.pos[a], mesh.pos[c]
            dx, dy = pc[0]-pa[0], pc[1]-pa[1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                continue
            b.strain = (length-b.length)/b.length
            mx, my = (pa[0]+pc[0])/2, (pa[1]+pc[1])/2
            if state == 0 and math.hypot(mx-px, my-py) < R*.95:
                b.broken_at = tick+1  # swept nose severs the bond: the cut / plug path
                cut += 1
                continue
            if b.strain >= b.limit*strength:
                b.broken_at = tick+1  # surrounding tensile tear / spall
                continue
            nx, ny = dx/length, dy/length
            rel = (mesh.vel[c][0]-mesh.vel[a][0])*nx + (mesh.vel[c][1]-mesh.vel[a][1])*ny
            f = mesh.stiffness*(length-b.length) + mesh.damping*rel
            fx, fy = f*nx, f*ny
            forces[a][0] += fx
            forces[a][1] += fy
            forces[c][0] -= fx
            forces[c][1] -= fy
        if state == 0:
            for i, (x, y) in enumerate(mesh.pos):
                dxn, dyn = x-px, y-py
                d = math.hypot(dxn, dyn)
                if d < influence and d > 1e-6:
                    w = 1-d/influence
                    nx, ny = dxn/d, dyn/d
                    ux, uy = .75+nx*.5, ny*.6
                    mag = math.hypot(ux, uy) or 1.
                    fx, fy = Fc*w*ux/mag, Fc*w*uy/mag
                    forces[i][0] += fx
                    forces[i][1] += fy
                    reaction += fx
            # x-impulse delivered to the nodes plus toughness-scaled fracture impulse
            vp -= (reaction*dt + cut*j_cut*strength)/M
            px += vp*dt
            if vp <= 0:
                vp, state = 0., 2      # arrested before the back face
            elif px > xmax+R:
                state = 1               # perforated: nose exits the back face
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
        damp = math.exp(-drag*dt)
        for i, (p, v, f) in enumerate(zip(mesh.pos, mesh.vel, forces)):
            v[0] = (v[0]+f[0]*dt)*damp
            v[1] = (v[1]+f[1]*dt)*damp
            p[0] += v[0]*dt
            p[1] += v[1]*dt
    return {"mode": "penetration", "frames": frames, "fps": 31.25,
            "bonds": [{"a": b.a, "b": b.b, "nodes": b.seam_nodes} for b in bonds],
            "rest": mesh.rest,
            "params": {"speed": speed, "strength": strength, "seed": seed,
                       "columns": columns, "rows": rows}}


def terrain(*, speed=24., strength=1., seed=7):
    """Granular-bed impact: Poncelet penetration, persistent crater and ejecta.

    Side-view heightfield of sand/soil. A round impactor falls onto a flat bed and is
    decelerated by a quasi-static bearing term plus an inertial v^2 granular drag (the
    Poncelet form, with resistance scaled by bed strength/density). Displaced material
    deepens a persistent bowl, raises a rim and feeds deterministic ballistic ejecta.
    Normalized VFX model: no calibrated soil parameters, pore fluid or real crater
    scaling; an impact/penetration analogue, not a geotechnical prediction.
    """
    if not (8 <= speed <= 42 and .5 <= strength <= 2 and type(seed) is int
            and 0 <= seed <= 9999):
        raise ValueError("invalid terrain parameters")
    rng = random.Random(seed)
    dt = .002
    H0, x0, x1, ncol = 6.0, 0.0, 19.0, 41
    dx = (x1-x0)/(ncol-1)
    xs = [x0+i*dx for i in range(ncol)]
    surface = [H0]*ncol
    deep = [0.0]*ncol
    rim = [0.0]*ncol
    g, R, M = 30., 1.1, 60.
    a0, b = 72., .08
    px, py, vy = (x0+x1)/2, .5, float(speed)
    state, pen = 0, 0.0
    ejecta = []

    def bed_at(x):
        f = max(0., min(ncol-1.001, (x-x0)/dx))
        i = int(f)
        frac = f-i
        return surface[i]*(1-frac)+surface[i+1]*frac

    frames = []
    for tick in range(901):
        if tick % 16 == 0:
            frames.append({"projectile": [round(px, 3), round(py, 3), R, round(max(0., vy), 3), state],
                           "surface": [round(h, 3) for h in surface],
                           "ejecta": [[round(e[0], 3), round(e[1], 3)] for e in ejecta if e[4] > 0],
                           "broken": []})
        if tick == 900:
            break
        if state == 0:
            vy += g*dt
            # Granular resistance stays engaged from first surface touch until arrest;
            # the visual crater floor follows the nose, so force contact is latched on
            # the original surface H0 plus accumulated penetration, not the interpolated bed.
            penetrating = py+R >= H0 or pen > 0.
            if penetrating:
                v = max(vy, 0.)
                vy -= strength*(a0+b*v*v)*dt
                pen = max(pen, py+R-H0)
                for i, x in enumerate(xs):
                    d = x-px
                    bowl = pen*math.exp(-(d/1.6)**2)
                    edge = abs(d)-R*1.35
                    bulge = .55*pen*math.exp(-(edge/.8)**2) if edge > -1.2 else 0.
                    if bowl > deep[i]:
                        deep[i] = bowl
                    if bulge > rim[i]:
                        rim[i] = bulge
                    surface[i] = H0+deep[i]-rim[i]
                for _ in range(min(int(v*dt*60*strength), 6)):
                    side = 1 if rng.random() < .5 else -1
                    ejecta.append([px+side*R*rng.random(), H0-.2,
                                   side*(2.+rng.random()*6.), -(6.+rng.random()*10.),
                                   1.2+rng.random()*.6])
                if vy <= 0:
                    vy, state = 0., 1
        for e in ejecta:
            if e[4] <= 0:
                continue
            e[3] += g*dt
            e[0] += e[2]*dt
            e[1] += e[3]*dt
            e[4] -= dt
            if e[3] > 0 and e[1] > bed_at(e[0]):
                e[4] = 0.
        ejecta = [e for e in ejecta if e[4] > 0][-80:]
        py += vy*dt
        if state == 0 and py > 18.5:  # rigid base under the finite granular bed
            py, vy, state = 18.5, 0., 1
    return {"mode": "terrain", "frames": frames, "fps": 31.25,
            "bed": {"x0": x0, "x1": x1, "H0": H0, "bottom": 20.0, "ncol": ncol},
            "params": {"speed": speed, "strength": strength, "seed": seed}}


def flow(*, speed=24., strength=1., seed=7, columns=19, rows=12):
    """Sustained wind/current coupling on a free debris cloud (normalized VFX).

    Unlike blast's one-shot radial overpressure, each fragment is continuously coupled
    to a prescribed fluid velocity field u(x,y,t) (a sheared, gusting stream) through
    relative quadratic drag F=k|u-v|(u-v), plus a small aerodynamic lift perpendicular
    to the relative flow. k scales with fluid density / coupling strength (the isolated
    analogue of the rigid-body drag_k path, not the pymunk replay wiring). Free nodes
    carry their own inertia; there is no prescribed moving boundary or bearing floor, so
    the relative force relaxes as fragments entrain and cannot drive terminal sink.
    VFX-oriented: no calibrated wind/water load, buoyancy or two-way fluid solve.
    """
    if not (8 <= speed <= 42 and .5 <= strength <= 2 and type(seed) is int
            and 0 <= seed <= 9999 and type(columns) is int and type(rows) is int
            and 8 <= columns <= 50 and 6 <= rows <= 32):
        raise ValueError("invalid flow parameters")
    mesh = BrittleLattice(columns=columns, rows=rows, notch=0, speed=0, disorder=.18,
                          seed=seed, strength=.065)
    mesh.boundary.clear()
    bonds, dt = mesh.bonds, mesh.dt
    pos, vel, rest = mesh.pos, mesh.vel, mesh.rest
    ys = [p[1] for p in rest]
    ymin, ymax = min(ys), max(ys)
    height = max(ymax-ymin, 1.)
    k0, drag = .05, .9
    frames = []

    def field(x, y, t):
        profile = .55 + .45*max(0., min(1., (y-ymin)/height))
        gust = 1. + .18*math.sin(1.3*t + y*.35)
        return speed*profile*gust

    for tick in range(701):
        t = tick*dt
        if tick % 16 == 0:
            frames.append({"positions": [[round(x, 3), round(y, 3)] for x, y in pos],
                           "broken": [i for i, b in enumerate(bonds) if b.broken_at is not None],
                           "strain": [round(max(0., min(1., b.strain/b.limit)), 3) for b in bonds]})
        if tick == 700:
            break
        forces = [[0., 0.] for _ in pos]
        for i, b in enumerate(bonds):
            if b.broken_at is not None:
                continue
            a, c = b.a, b.b
            pa, pc = pos[a], pos[c]
            dx, dy = pc[0]-pa[0], pc[1]-pa[1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                continue
            b.strain = (length-b.length)/b.length
            if b.strain >= b.limit:
                b.broken_at = tick+1
                continue
            nx, ny = dx/length, dy/length
            rel = (vel[c][0]-vel[a][0])*nx + (vel[c][1]-vel[a][1])*ny
            f = mesh.stiffness*(length-b.length) + mesh.damping*rel
            fx, fy = f*nx, f*ny
            forces[a][0] += fx
            forces[a][1] += fy
            forces[c][0] -= fx
            forces[c][1] -= fy
        k = k0*strength
        for i, (x, y) in enumerate(pos):
            vx, vy = vel[i]
            ux = field(x, y, t)
            wx, wy = ux-vx, -vy
            wspeed = math.hypot(wx, wy)
            if wspeed > 1e-6:
                fd = k*wspeed
                forces[i][0] += fd*wx
                forces[i][1] += fd*wy
                forces[i][1] -= .15*k*wspeed*abs(wx)  # small upwind lift (-y)
        buckets = {}
        for i, (x, y) in enumerate(pos):
            cell = (math.floor(x), math.floor(y))
            for gx in range(cell[0]-1, cell[0]+2):
                for gy in range(cell[1]-1, cell[1]+2):
                    for j in buckets.get((gx, gy), ()):
                        dx, dy = x-pos[j][0], y-pos[j][1]
                        d = math.hypot(dx, dy)
                        if 1e-8 < d < .76:
                            f = 1800*(.76-d)/d
                            forces[i][0] += f*dx
                            forces[i][1] += f*dy
                            forces[j][0] -= f*dx
                            forces[j][1] -= f*dy
            buckets.setdefault(cell, []).append(i)
        damp = math.exp(-drag*dt)
        for i, (p, v, f) in enumerate(zip(pos, vel, forces)):
            v[0] = (v[0]+f[0]*dt)*damp
            v[1] = (v[1]+f[1]*dt)*damp
            p[0] += v[0]*dt
            p[1] += v[1]*dt
    return {"mode": "flow", "frames": frames, "fps": 31.25,
            "bonds": [{"a": b.a, "b": b.b, "nodes": b.seam_nodes} for b in bonds],
            "rest": rest,
            "params": {"speed": speed, "strength": strength, "seed": seed,
                       "columns": columns, "rows": rows}}


def seismic(*, amplitude=.9, freq=1.2, seed=7):
    from seismic_sim import seismic_playback
    return seismic_playback(amplitude=amplitude, freq=freq, seed=seed)


MODELS = {"compression": compression, "torsion": torsion, "thermal": thermal,
          "combustion": combustion, "blast": blast, "penetration": penetration,
          "terrain": terrain, "flow": flow, "seismic": seismic}


def failure_playback(mode, **params):
    if mode not in MODELS:
        raise ValueError("unknown failure mode")
    import inspect
    try:
        inspect.signature(MODELS[mode]).bind(**params)
    except TypeError as error:
        raise ValueError("unknown failure parameter") from error
    return MODELS[mode](**params)
