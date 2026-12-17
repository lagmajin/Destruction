"""Optional 3D brittle sphere drop using a core and geodesic shell cells."""

import math
from itertools import combinations
from xml.etree.ElementTree import fromstring, tostring

from vessel3d import Cell, model_xml, polygon_area

PRISM = ((2, 1, 0), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))
RADIUS = .075


def component_count(count, edges, broken):
    neighbors = [[] for _ in range(count)]
    for i, (a, b) in enumerate(edges):
        if i not in broken:
            neighbors[a].append(b)
            neighbors[b].append(a)
    seen, groups = set(), 0
    for i in range(count):
        if i in seen:
            continue
        groups += 1
        seen.add(i)
        stack = [i]
        while stack:
            for j in neighbors[stack.pop()]:
                if j not in seen:
                    seen.add(j)
                    stack.append(j)
    return groups


def geodesic(level=0):
    if type(level) is not int or level not in (0, 1):
        raise ValueError("resolution must be 0 or 1")
    phi = (1 + math.sqrt(5)) / 2
    raw = [(0, a, b*phi) for a in (-1, 1) for b in (-1, 1)]
    raw += [(a, b*phi, 0) for a in (-1, 1) for b in (-1, 1)]
    raw += [(b*phi, 0, a) for a in (-1, 1) for b in (-1, 1)]

    def unit(p):
        n = math.sqrt(sum(x*x for x in p))
        return tuple(x/n for x in p)

    vertices = [unit(p) for p in raw]
    shortest = min(math.dist(a, b) for a, b in combinations(vertices, 2))
    faces = []
    for i, j, k in combinations(range(12), 3):
        if not all(abs(math.dist(vertices[a], vertices[b]) - shortest) < 1e-6
                   for a, b in ((i, j), (j, k), (k, i))):
            continue
        a, b, c = (vertices[n] for n in (i, j, k))
        u, v = [b[n]-a[n] for n in range(3)], [c[n]-a[n] for n in range(3)]
        cross = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
        faces.append((i, j, k) if sum(x*y for x, y in zip(cross, a)) > 0 else (i, k, j))
    if level:
        midpoint = {}

        def middle(a, b):
            key = tuple(sorted((a, b)))
            if key not in midpoint:
                midpoint[key] = len(vertices)
                vertices.append(unit(tuple(vertices[a][n]+vertices[b][n] for n in range(3))))
            return midpoint[key]

        refined = []
        for a, b, c in faces:
            ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
            refined.extend(((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)))
        faces = refined
    return vertices, faces


def sphere_cells(level=0, core=.6):
    if not math.isfinite(core) or not .35 <= core <= .8:
        raise ValueError("invalid core radius fraction")
    vertices, faces = geodesic(level)

    def scaled(i, r):
        return tuple(v * r for v in vertices[i])

    def make(points, polygons):
        center = tuple(sum(p[k] for p in points)/len(points) for k in range(3))
        return Cell(center, tuple(tuple(p[k]-center[k] for k in range(3)) for p in points), polygons)

    cells = [make([scaled(i, RADIUS*core) for i in range(len(vertices))], tuple(faces))]
    for face in faces:
        cells.append(make([scaled(i, RADIUS*core) for i in face] +
                          [scaled(i, RADIUS) for i in face], PRISM))
    edges, seams = [], []
    for i in range(len(faces)):
        edges.append((0, i+1))
        seams.append(((0, i), (i+1, 0)))
    sides = {}
    for i, (a, b, c) in enumerate(faces, 1):
        for side, pair in enumerate(((a, b), (b, c), (c, a)), 2):
            key = tuple(sorted(pair))
            if key in sides:
                other, face = sides.pop(key)
                edges.append((other, i))
                seams.append(((other, face), (i, side)))
            else:
                sides[key] = (i, side)
    if sides:
        raise RuntimeError("open geodesic mesh")
    return cells, edges, seams


def sphere3d_playback(*, height=.7, speed=0, core=.6, level=0, toughness=1, material="glass"):
    if not all(math.isfinite(v) for v in (height, speed, core, toughness)) or not (
        .05 <= height <= 1.5 and 0 <= speed <= 8 and .5 <= toughness <= 3
        and material in ("glass", "ceramic") and type(level) is int and level in (0, 1)
    ):
        raise ValueError("invalid sphere parameters")
    import mujoco as mj
    import numpy as np

    cells, edges, seams = sphere_cells(level, core)
    for cell in cells:
        cell.center = (cell.center[0], cell.center[1], cell.center[2] + RADIUS + height)
    xml = fromstring(model_xml(cells, edges, material))
    world = xml.find("worldbody")
    world.remove(next(b for b in world.findall("body") if b.attrib["name"] == "ball"))
    for weld, pair in zip(xml.find("equality"), seams):
        cell, face = pair[1]
        points = [cells[cell].vertices[i] for i in cells[cell].faces[face]]
        weld.set("anchor", " ".join(str(sum(p[k] for p in points)/len(points)) for k in range(3)))
    model = mj.MjModel.from_xml_string(tostring(xml, encoding="unicode"))
    data = mj.MjData(model)
    bodies = [mj.mj_name2id(model, mj.mjtObj.mjOBJ_BODY, f"cell{i}") for i in range(len(cells))]
    for body in bodies:
        joint = model.body_jntadr[body]
        data.qvel[model.jnt_dofadr[joint]+2] = -speed
    capacity = np.array([(18 if material == "glass" else 28) * toughness *
                         min(polygon_area(cells[c].vertices, cells[c].faces[f]) for c, f in pair) / .00035
                         for pair in seams])
    broken, events, frames = set(), [], []
    overload = np.zeros(len(edges), dtype=int)
    # 1.6 seconds, sampled at 25 fps.
    for tick in range(3201):
        if tick % 80 == 0:
            poses = []
            for body in bodies:
                start = model.jnt_qposadr[model.body_jntadr[body]]
                poses.append([round(float(v), 6) for v in data.qpos[start:start+7]])
            frames.append({"poses": poses, "broken": sorted(broken),
                           "groups": component_count(len(cells), edges, broken)})
        if tick == 3200:
            break
        mj.mj_step(model, data)
        equal = data.efc_type[:data.nefc] == int(mj.mjtConstraint.mjCNSTR_EQUALITY)
        ids = data.efc_id[:data.nefc][equal]
        if not len(ids):
            continue
        ids = ids.reshape(-1, 6)[:, 0]
        force = data.efc_force[:data.nefc][equal].reshape(-1, 6)
        ratio = np.sqrt(np.sum(force[:, :3]**2, axis=1) +
                        np.sum((.5 * force[:, 3:])**2, axis=1) / .015**2) / capacity[ids]
        overload[ids] = np.where(ratio >= 1, overload[ids]+1, 0)
        for edge in ids[overload[ids] >= 3]:
            edge = int(edge)
            if edge not in broken:
                data.eq_active[edge] = 0
                broken.add(edge)
                events.append((round((tick+1)*model.opt.timestep, 4), edge))
    return {"fps": 25, "cells": [{"vertices": c.vertices, "faces": c.faces} for c in cells],
            "edges": edges, "seamFaces": seams, "frames": frames, "events": events,
            "params": {"height": height, "speed": speed, "core": core, "level": level,
                       "toughness": toughness, "material": material}}


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    from vessel_gltf import playback_glb

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--height", type=float, default=.7)
    parser.add_argument("--speed", type=float, default=0)
    parser.add_argument("--core", type=float, default=.6)
    parser.add_argument("--level", type=int, choices=(0, 1), default=0)
    parser.add_argument("--toughness", type=float, default=1)
    parser.add_argument("--material", choices=("glass", "ceramic"), default="glass")
    args = vars(parser.parse_args())
    output = args.pop("output")
    content = playback_glb(sphere3d_playback(**args))
    with output.open("xb") as file:
        file.write(content)
