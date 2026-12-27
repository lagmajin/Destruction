"""Single nonspinning breakup event for pre-partitioned convex Cell meshes."""
from dataclasses import dataclass
from math import dist, isfinite, sqrt
from operator import add, sub


def plus(a, b):
    return tuple(map(add, a, b))


def minus(a, b):
    return tuple(map(sub, a, b))


def scale(s, a):
    return tuple(s*x for x in a)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def centroid(parts):
    mass = sum(m for m, _ in parts)
    if mass <= 0 or not isfinite(mass):
        raise ValueError("degenerate mass")
    return mass, tuple(sum(m*p[k] for m, p in parts)/mass for k in range(3))


def cell_volume(cell):
    """Volume and volume centroid. Local origin must lie inside the closed hull."""
    tetra = []
    for face in cell.faces:
        a = cell.vertices[face[0]]
        for i in range(1, len(face)-1):
            b, c = cell.vertices[face[i]], cell.vertices[face[i+1]]
            volume = abs(sum(map(lambda x, y: x*y, a, cross(b, c))))/6
            tetra.append((volume, scale(.25, plus(a, plus(b, c)))))
    v, point = centroid(tetra)
    return v, plus(cell.center, point)


@dataclass(frozen=True)
class Fragment:
    cell_ids: tuple
    mass_kg: float
    center_m: tuple
    velocity_m_s: tuple


def number(v):
    return type(v) in (int, float) and isfinite(v)


def release(cells, edges, event, *, mesh_id):
    """Read fracture.si.v1 from a JSON object. Coordinates in m, right-handed Z up.

    One event describes the complete cut set at time_s for this static mesh.
    Do not apply again to already separated bodies. See docs/fracture-event.md.
    """
    if not isinstance(event, dict) or event.get("schema") != "fracture.si.v1":
        raise ValueError("unknown event schema")
    if not isinstance(mesh_id, str) or not mesh_id or event.get("mesh_id") != mesh_id:
        raise ValueError("mesh mapping mismatch")
    time, energy, density = (event.get(k) for k in ("time_s", "separation_j", "density_kg_m3"))
    if not all(map(number, (time, energy, density))) or time < 0 or energy < 0 or density <= 0:
        raise ValueError("invalid SI event")
    vel = event.get("velocity_m_s")
    if not isinstance(vel, (list, tuple)) or len(vel) != 3 or not all(map(number, vel)):
        raise ValueError("expected three velocity components")
    cuts = event.get("broken_edges")
    if (not isinstance(cuts, list) or any(type(i) is not int or not 0 <= i < len(edges) for i in cuts)
            or len(cuts) != len(set(cuts))):
        raise ValueError("invalid broken edges")
    cuts = set(cuts)
    graph = [[] for _ in cells]
    for i, (a, b) in enumerate(edges):
        if not (0 <= a < len(cells) and 0 <= b < len(cells) and a != b):
            raise ValueError("invalid cell references")
        if i not in cuts:
            graph[a].append(b)
            graph[b].append(a)
    volumes = [cell_volume(c) for c in cells]
    _, origin = centroid(volumes)
    seen, pieces = set(), []
    for root in range(len(cells)):
        if root in seen:
            continue
        group = [root]
        seen.add(root)
        for i in group:
            for j in graph[i]:
                if j not in seen:
                    seen.add(j)
                    group.append(j)
        volume, p = centroid([volumes[i] for i in group])
        pieces.append((tuple(sorted(group)), volume*density, p))
    moment = sum(m*dist(p, origin)**2 for _, m, p in pieces)
    if energy and (len(pieces) < 2 or moment <= 0):
        raise ValueError("no radial separation mode")
    rate = sqrt(2*energy/moment) if energy else 0.
    return [Fragment(ids, m, p, plus(vel, scale(rate, minus(p, origin)))) for ids, m, p in pieces]
