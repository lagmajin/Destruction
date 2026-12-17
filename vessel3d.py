"""Optional 3D hollow vessel fracture experiment using MuJoCo.

Each convex wall cell has a free body. Breakable welds connect neighboring
cells, including the base. The contact impulse schedules a decaying crack wave.
"""

import heapq
import math
from dataclasses import dataclass
from xml.etree.ElementTree import Element, SubElement, tostring


PROFILES = {
    "cup": ((0, .057), (.25, .061), (.7, .067), (1, .070)),
    "bottle": ((0, .065), (.48, .068), (.65, .062), (.78, .030), (1, .028)),
    "vase": ((0, .048), (.2, .069), (.48, .076), (.72, .050), (.87, .036), (1, .046)),
}
FACES = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
         (2, 3, 7, 6), (3, 0, 4, 7), (1, 2, 6, 5))
BASE_FACES = ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))


def radius(kind, fraction):
    profile = PROFILES[kind]
    for (a, ra), (b, rb) in zip(profile, profile[1:]):
        if fraction <= b:
            return ra + (rb - ra) * (fraction - a) / (b - a)
    return profile[-1][1]


@dataclass
class Cell:
    center: tuple
    vertices: tuple
    faces: tuple


def vessel_mesh(kind="cup", thickness=.009, sectors=12, bands=4):
    if kind not in PROFILES or not math.isfinite(thickness) or not .004 <= thickness <= .020:
        raise ValueError("invalid vessel profile or thickness")
    if type(sectors) is not int or type(bands) is not int or sectors < 8 or bands < 2:
        raise ValueError("invalid mesh resolution")
    height = .22
    cells, edges = [], []

    def polar(r, a, z):
        return (r * math.cos(a), r * math.sin(a), z)

    def cell(points, faces):
        center = tuple(sum(p[k] for p in points) / len(points) for k in range(3))
        local = tuple(tuple(p[k] - center[k] for k in range(3)) for p in points)
        cells.append(Cell(center, local, faces))

    for i in range(sectors):
        a, b = math.tau * i / sectors, math.tau * (i + 1) / sectors
        r = radius(kind, 0)
        cell([(0, 0, 0), polar(r, a, 0), polar(r, b, 0),
              (0, 0, thickness), polar(r, a, thickness), polar(r, b, thickness)], BASE_FACES)
    for band in range(bands):
        z0 = thickness + (height - thickness) * band / bands
        z1 = thickness + (height - thickness) * (band + 1) / bands
        r0, r1 = radius(kind, z0 / height), radius(kind, z1 / height)
        for i in range(sectors):
            a, b = math.tau * i / sectors, math.tau * (i + 1) / sectors
            cell([polar(r0, a, z0), polar(r0, b, z0), polar(r0 - thickness, b, z0),
                  polar(r0 - thickness, a, z0), polar(r1, a, z1), polar(r1, b, z1),
                  polar(r1 - thickness, b, z1), polar(r1 - thickness, a, z1)], FACES)
    for row in range(bands + 1):
        for i in range(sectors):
            a, b = row * sectors + i, row * sectors + (i + 1) % sectors
            edges.append((a, b))
            if row < bands:
                edges.append((a, a + sectors))
    return cells, edges


def wave_edges(cells, edges, root, ratio, reach=.055):
    """Return distance-ordered seams reached by a decaying crack front."""
    if ratio <= 1 or reach <= 0:
        return []
    adjacent = [[] for _ in cells]
    for a, b in edges:
        distance = math.dist(cells[a].center, cells[b].center)
        adjacent[a].append((b, distance))
        adjacent[b].append((a, distance))
    costs, queue = {root: 0.0}, [(0.0, root)]
    while queue:
        cost, i = heapq.heappop(queue)
        if cost != costs[i]:
            continue
        for j, length in adjacent[i]:
            if cost + length < costs.get(j, math.inf):
                costs[j] = cost + length
                heapq.heappush(queue, (cost + length, j))
    limit = reach * math.log(ratio)
    result = []
    for i, (a, b) in enumerate(edges):
        distance = min(costs[a], costs[b])
        if distance <= limit:
            result.append((distance, i))
    return sorted(result)


def seam_faces(edges, sectors=12):
    """Identify the two polygon faces joined by each mesh bond."""
    result = []
    for a, b in edges:
        row = a // sectors
        if b == a + sectors:
            result.append(((a, 1), (b, 0)))
        elif b == row * sectors + (a + 1) % sectors:
            result.append(((a, 4 if row == 0 else 5), (b, 2 if row == 0 else 4)))
        else:
            raise ValueError("unexpected vessel edge")
    return result


def polygon_area(vertices, face):
    origin = vertices[face[0]]
    area = 0.
    for k in range(1, len(face) - 1):
        u = tuple(vertices[face[k]][i] - origin[i] for i in range(3))
        v = tuple(vertices[face[k+1]][i] - origin[i] for i in range(3))
        cross = (u[1]*v[2] - u[2]*v[1], u[2]*v[0] - u[0]*v[2], u[0]*v[1] - u[1]*v[0])
        area += math.sqrt(sum(x*x for x in cross)) / 2
    return area


def model_xml(cells, edges, material="glass", ball_position=(.16, .012, .12), seam_anchors=False):
    if material not in ("glass", "ceramic"):
        raise ValueError("unknown vessel material")
    root = Element("mujoco", model="vessel")
    SubElement(root, "compiler", angle="radian")
    SubElement(root, "option", timestep="0.0005", integrator="implicitfast", iterations="35")
    defaults = SubElement(root, "default")
    SubElement(defaults, "geom", solref=".0015 1", solimp=".95 .99 .001")
    assets = SubElement(root, "asset")
    for i, c in enumerate(cells):
        # Convex collision hulls are generated from the cell vertices.
        vertices = " ".join(f"{v:.9g}" for p in c.vertices for v in p)
        faces = []
        for face in c.faces:
            faces.extend((face[0], face[k], face[k + 1]) for k in range(1, len(face) - 1))
        SubElement(assets, "mesh", name=f"mesh{i}", vertex=vertices,
                   face=" ".join(str(v) for face in faces for v in face))
    world = SubElement(root, "worldbody")
    SubElement(world, "geom", name="floor", type="plane", size="2 2 .1", friction=".7 .01 .001")
    for i, c in enumerate(cells):
        body = SubElement(world, "body", name=f"cell{i}", pos=" ".join(map(str, c.center)))
        SubElement(body, "freejoint")
        SubElement(body, "geom", name=f"geom{i}", type="mesh", mesh=f"mesh{i}",
                   density="2500" if material == "glass" else "2200", friction=".65 .01 .001")
    ball = SubElement(world, "body", name="ball", pos=" ".join(map(str, ball_position)))
    SubElement(ball, "freejoint", name="balljoint")
    SubElement(ball, "geom", name="ballgeom", type="sphere", size=".022", mass=".22", friction=".5 .01 .001")
    equality = SubElement(root, "equality")
    seams = seam_faces(edges) if seam_anchors else None
    for i, (a, b) in enumerate(edges):
        attributes = {}
        if seams:
            cell, face = seams[i][1]
            vertices = [cells[cell].vertices[k] for k in cells[cell].faces[face]]
            anchor = [sum(v[k] for v in vertices) / len(vertices) for k in range(3)]
            attributes["anchor"] = " ".join(map(str, anchor))
        SubElement(equality, "weld", name=f"bond{i}", body1=f"cell{a}", body2=f"cell{b}",
                   solref=".006 1", **attributes)
    return tostring(root, encoding="unicode")


class VesselSimulation:
    def __init__(self, *, kind="cup", material="glass", thickness=.009, speed=4,
                 height=.12, azimuth=10, failure_model="wave", toughness=1):
        if not math.isfinite(speed) or not 0 <= speed <= 8:
            raise ValueError("invalid ball speed")
        if not math.isfinite(height) or not .04 <= height <= .20:
            raise ValueError("invalid impact height")
        if not math.isfinite(azimuth) or not 0 <= azimuth <= 360:
            raise ValueError("invalid impact azimuth")
        if (material not in ("glass", "ceramic") or failure_model not in ("wave", "load")
                or not math.isfinite(toughness) or not .5 <= toughness <= 2):
            raise ValueError("invalid failure model or toughness")
        self.cells, self.edges = vessel_mesh(kind, thickness)
        import mujoco as mj
        import numpy as np

        self.mj, self.np = mj, np
        angle = math.radians(azimuth)
        direction = (math.cos(angle), math.sin(angle))
        start_radius = radius(kind, height / .22) + .095
        ball_position = (start_radius * direction[0], start_radius * direction[1], height)
        self.model = mj.MjModel.from_xml_string(model_xml(self.cells, self.edges, material, ball_position,
                                                          seam_anchors=failure_model == "load"))
        self.data = mj.MjData(self.model)
        self.thickness = thickness
        self.material = material
        self.failure_model, self.toughness = failure_model, toughness
        self.seams = seam_faces(self.edges)
        self.capacities = np.array([
            (90 if material == "glass" else 140) * toughness *
            min(polygon_area(self.cells[c].vertices, self.cells[c].faces[f]) for c, f in pair) / .00035
            for pair in self.seams])
        self.load_ratios = np.zeros(len(self.edges))
        self.overload_ticks = np.zeros(len(self.edges), dtype=int)
        self.load_failures = []
        self.bodies = [mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_BODY, f"cell{i}")
                       for i in range(len(self.cells))]
        self.geoms = {mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_GEOM, f"geom{i}"): i
                      for i in range(len(self.cells))}
        self.ball = mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_GEOM, "ballgeom")
        joint = mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_JOINT, "balljoint")
        start = self.model.jnt_dofadr[joint]
        self.data.qvel[start:start + 2] = [-speed * direction[0], -speed * direction[1]]
        self.pending, self.broken, self.strikes = {}, set(), []
        self.contact_impulses = {}
        self.quiet = 0
        self.contact_ticks = 0
        self.ignore_contact = False
        self.tick = 0
        mj.mj_forward(self.model, self.data)

    def step(self):
        mj, m, d = self.mj, self.model, self.data
        mj.mj_step(m, d)
        self.tick += 1
        dt = m.opt.timestep
        force = self.np.zeros(6)
        touched = False
        for i in range(d.ncon):
            c = d.contact[i]
            a, b = int(c.geom1), int(c.geom2)
            cell = self.geoms.get(b) if a == self.ball else self.geoms.get(a) if b == self.ball else None
            if cell is None:
                continue
            mj.mj_contactForce(m, d, i, force)
            impulse = max(0.0, float(force[0])) * dt
            if impulse and not self.ignore_contact:
                touched = True
                self.contact_impulses[cell] = self.contact_impulses.get(cell, 0) + impulse
            elif impulse:
                touched = True
        self.quiet = 0 if touched else self.quiet + 1
        if touched:
            self.contact_ticks += 1
        if self.contact_impulses and (self.quiet >= 8 or self.contact_ticks >= 40):
            root = max(self.contact_impulses, key=self.contact_impulses.get)
            impulse = sum(self.contact_impulses.values())
            threshold = (.18 if self.material == "glass" else .28) * (self.thickness / .009)**2 * self.toughness
            ratio = impulse / threshold
            self.strikes.append((self.tick, root, impulse, ratio))
            for distance, edge in (wave_edges(self.cells, self.edges, root, ratio)
                                   if self.failure_model == "wave" else ()):
                if edge in self.broken:
                    continue
                when = self.tick + math.ceil(distance / 1.2 / dt)
                self.pending[edge] = min(self.pending.get(edge, when), when)
            self.contact_impulses.clear()
            self.ignore_contact = self.quiet < 8
        if self.quiet >= 8:
            self.contact_ticks = 0
            self.ignore_contact = False
        for edge, when in list(self.pending.items()):
            if when <= self.tick:
                d.eq_active[edge] = 0
                self.broken.add(edge)
                del self.pending[edge]
        if self.failure_model == "load":
            self._break_overloaded_bonds()

    def _break_overloaded_bonds(self):
        """Use weld reaction forces and moments as an illustrative failure measure."""
        mj, d, np = self.mj, self.data, self.np
        equal = d.efc_type[:d.nefc] == int(mj.mjtConstraint.mjCNSTR_EQUALITY)
        ids = d.efc_id[:d.nefc][equal]
        forces = d.efc_force[:d.nefc][equal]
        self.load_ratios.fill(0)
        if not len(ids):
            return
        # A weld contributes six consecutive constraint rows.
        if len(ids) % 6 or not np.all(ids.reshape(-1, 6) == ids.reshape(-1, 6)[:, :1]):
            raise RuntimeError("unexpected MuJoCo weld constraint layout")
        bonds = ids.reshape(-1, 6)[:, 0]
        reactions = forces.reshape(-1, 6)
        # Near the welded pose, quaternion residuals have a 1/2 angular
        # derivative. The default torquescale is one metre.
        equivalent = np.sqrt(np.sum(reactions[:, :3]**2, axis=1) +
                             np.sum((.5 * reactions[:, 3:])**2, axis=1) / .015**2)
        self.load_ratios[bonds] = equivalent / self.capacities[bonds]
        self.overload_ticks = np.where(self.load_ratios >= 1, self.overload_ticks + 1, 0)
        for edge in np.flatnonzero(self.overload_ticks >= 3):
            edge = int(edge)
            if edge not in self.broken:
                d.eq_active[edge] = 0
                self.broken.add(edge)
                self.load_failures.append((self.tick, edge, float(self.load_ratios[edge])))

    def poses(self):
        """Body positions and quaternions in MuJoCo's w,x,y,z order."""
        result = []
        for body in self.bodies:
            joint = self.model.body_jntadr[body]
            start = self.model.jnt_qposadr[joint]
            result.append([round(float(v), 6) for v in self.data.qpos[start:start + 7]])
        return result


def vessel3d_playback(*, kind="cup", material="glass", thickness=9, speed=4, height=120, azimuth=10,
                      failure_model="wave", toughness=1):
    """Sample 1.6 seconds at 25 fps. Thickness is in millimetres."""
    if not all(math.isfinite(v) for v in (thickness, speed, height, azimuth, toughness)):
        raise ValueError("parameters must be finite")
    sim = VesselSimulation(kind=kind, material=material, thickness=thickness / 1000, speed=speed,
                           height=height / 1000, azimuth=azimuth, failure_model=failure_model,
                           toughness=toughness)
    ball_joint = sim.mj.mj_name2id(sim.model, sim.mj.mjtObj.mjOBJ_JOINT, "balljoint")
    ball_start = sim.model.jnt_qposadr[ball_joint]
    frames = []
    interval_loads = sim.np.zeros(len(sim.edges))
    for tick in range(3201):
        if tick % 80 == 0:
            frame = {"poses": sim.poses(), "broken": sorted(sim.broken),
                     "ball": [round(float(v), 6) for v in sim.data.qpos[ball_start:ball_start + 3]]}
            if failure_model == "load":
                frame["loads"] = [round(min(2., float(v)), 3) for v in interval_loads]
                interval_loads.fill(0)
            frames.append(frame)
        if tick < 3200:
            sim.step()
            if failure_model == "load":
                sim.np.maximum(interval_loads, sim.load_ratios, out=interval_loads)
    return {"fps": 25, "cells": [{"vertices": c.vertices, "faces": c.faces} for c in sim.cells],
            "edges": sim.edges, "seamFaces": seam_faces(sim.edges), "frames": frames,
            "strikes": [(t * .0005, root, round(impulse, 4), round(ratio, 3))
                        for t, root, impulse, ratio in sim.strikes],
            "loadFailures": [(t * .0005, edge, round(ratio, 3))
                             for t, edge, ratio in sim.load_failures],
            "params": {"kind": kind, "material": material, "thickness": thickness, "speed": speed,
                       "height": height, "azimuth": azimuth, "failure_model": failure_model,
                       "toughness": toughness}}
