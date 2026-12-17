"""Export sampled vessel playback as an animated binary glTF 2.0 asset."""

import argparse
from array import array
import json
import math
from pathlib import Path
import struct
import sys


def y_up(p):
    return (p[0], p[2], -p[1])


def rotation_y_up(q):
    w, x, y, z = q
    return (x, z, -y, w)


def normal(a, b, c):
    u = tuple(b[i] - a[i] for i in range(3))
    v = tuple(c[i] - a[i] for i in range(3))
    n = (u[1]*v[2] - u[2]*v[1], u[2]*v[0] - u[0]*v[2], u[0]*v[1] - u[1]*v[0])
    length = math.sqrt(sum(x*x for x in n))
    return tuple(x / length for x in n) if length > 1e-12 else (0., 1., 0.)


class GlbBuilder:
    def __init__(self):
        self.binary = bytearray()
        self.doc = {"asset": {"version": "2.0", "generator": "Destruction"},
                    "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
                    "materials": [], "bufferViews": [], "accessors": []}

    def floats(self, values, kind, *, target=None, bounds=False):
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[kind]
        values = list(values)
        if not values or any(len(row) != width or not all(math.isfinite(v) for v in row) for row in values):
            raise ValueError("invalid accessor values")
        flat = array("f", (v for row in values for v in row))
        limits = ([min(flat[i::width]) for i in range(width)],
                  [max(flat[i::width]) for i in range(width)]) if bounds else None
        if sys.byteorder != "little":
            flat.byteswap()
        offset = len(self.binary)
        payload = flat.tobytes()
        self.binary.extend(payload)
        view = {"buffer": 0, "byteOffset": offset, "byteLength": len(payload)}
        if target:
            view["target"] = target
        self.doc["bufferViews"].append(view)
        accessor = {"bufferView": len(self.doc["bufferViews"]) - 1, "componentType": 5126,
                    "count": len(values), "type": kind}
        if bounds:
            accessor["min"], accessor["max"] = limits
        self.doc["accessors"].append(accessor)
        return len(self.doc["accessors"]) - 1

    def mesh(self, triangles, material):
        positions, normals = [], []
        for a, b, c in triangles:
            positions.extend((a, b, c))
            normals.extend([normal(a, b, c)] * 3)
        pos = self.floats(positions, "VEC3", target=34962, bounds=True)
        norm = self.floats(normals, "VEC3", target=34962)
        self.doc["meshes"].append({"primitives": [{"attributes": {"POSITION": pos, "NORMAL": norm},
                                                   "material": material}]})
        return len(self.doc["meshes"]) - 1

    def finish(self):
        self.doc["buffers"] = [{"byteLength": len(self.binary)}]
        content = json.dumps(self.doc, separators=(",", ":"), allow_nan=False).encode()
        content += b" " * (-len(content) % 4)
        binary = bytes(self.binary) + b"\0" * (-len(self.binary) % 4)
        size = 12 + 8 + len(content) + 8 + len(binary)
        return (struct.pack("<4sII", b"glTF", 2, size)
                + struct.pack("<I4s", len(content), b"JSON") + content
                + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def sphere_triangles(radius=.022, rings=8, sectors=16):
    def point(row, col):
        lat = math.pi * row / rings
        lon = math.tau * col / sectors
        return (radius * math.sin(lat) * math.cos(lon), radius * math.cos(lat),
                radius * math.sin(lat) * math.sin(lon))
    for r in range(rings):
        for c in range(sectors):
            a, b, d, e = point(r, c), point(r, c+1), point(r+1, c), point(r+1, c+1)
            if r > 0:
                yield a, b, d
            if r < rings - 1:
                yield b, e, d


def playback_glb(data):
    builder = GlbBuilder()
    doc = builder.doc
    color = [.16, .55, .68, 1] if data["params"]["material"] == "glass" else [.59, .31, .15, 1]
    doc["materials"] = [
        {"name": "Vessel", "pbrMetallicRoughness": {"baseColorFactor": color,
                                                   "metallicFactor": 0, "roughnessFactor": .32}},
        {"name": "Ball", "pbrMetallicRoughness": {"baseColorFactor": [.8, .15, .05, 1],
                                                 "metallicFactor": 0, "roughnessFactor": .45}}]
    frames = data["frames"]
    if "ball" not in frames[0]:
        doc["materials"].pop()
    times = builder.floats([(i / data["fps"],) for i in range(len(frames))], "SCALAR", bounds=True)
    animation = {"name": "Fracture", "samplers": [], "channels": []}

    def channel(node, path, rows, kind):
        output = builder.floats(rows, kind)
        sampler = len(animation["samplers"])
        animation["samplers"].append({"input": times, "output": output, "interpolation": "LINEAR"})
        animation["channels"].append({"sampler": sampler, "target": {"node": node, "path": path}})

    for i, cell in enumerate(data["cells"]):
        vertices = [y_up(v) for v in cell["vertices"]]
        triangles = ((vertices[f[0]], vertices[f[k]], vertices[f[k+1]])
                     for f in cell["faces"] for k in range(1, len(f)-1))
        mesh = builder.mesh(triangles, 0)
        poses = [f["poses"][i] for f in frames]
        translations = [y_up(p[:3]) for p in poses]
        rotations = []
        for p in poses:
            q = rotation_y_up(p[3:])
            length = math.sqrt(sum(v*v for v in q))
            if length < 1e-12:
                raise ValueError("invalid rotation")
            q = tuple(v / length for v in q)
            if rotations and sum(a*b for a, b in zip(q, rotations[-1])) < 0:
                q = tuple(-v for v in q)
            rotations.append(q)
        node = len(doc["nodes"])
        doc["nodes"].append({"name": f"Cell {i}", "mesh": mesh,
                             "translation": translations[0], "rotation": rotations[0]})
        doc["scenes"][0]["nodes"].append(node)
        channel(node, "translation", translations, "VEC3")
        channel(node, "rotation", rotations, "VEC4")
    if "ball" in frames[0]:
        mesh = builder.mesh(sphere_triangles(), 1)
        node = len(doc["nodes"])
        positions = [y_up(f["ball"]) for f in frames]
        doc["nodes"].append({"name": "Ball", "mesh": mesh, "translation": positions[0]})
        doc["scenes"][0]["nodes"].append(node)
        channel(node, "translation", positions, "VEC3")
    doc["animations"] = [animation]
    doc["extras"] = {"parameters": data["params"], "strikes": data.get("strikes", []),
                     "loadFailures": data.get("loadFailures", []), "events": data.get("events", [])}
    return builder.finish()


def vessel_glb(**params):
    from vessel3d import vessel3d_playback
    return playback_glb(vessel3d_playback(**params))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kind", choices=("cup", "bottle", "vase"), default="cup")
    parser.add_argument("--material", choices=("glass", "ceramic"), default="glass")
    parser.add_argument("--thickness", type=float, default=9)
    parser.add_argument("--speed", type=float, default=4)
    parser.add_argument("--height", type=float, default=120)
    parser.add_argument("--azimuth", type=float, default=10)
    parser.add_argument("--failure-model", choices=("wave", "load"), default="wave")
    parser.add_argument("--toughness", type=float, default=1)
    args = vars(parser.parse_args())
    output = args.pop("output")
    content = vessel_glb(**args)
    with output.open("xb") as file:
        file.write(content)
