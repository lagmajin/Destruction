"""Run inside Blender after exporting an Impact replay. See README."""

import json
import sys
from pathlib import Path

import bpy as b
from mathutils import Vector

from palette import STUDIO_PROPS, studio_materials

args = sys.argv[sys.argv.index("--") + 1 :]
data = json.loads(Path(args[0]).read_text(encoding="utf-8"))
out = Path(args[1]).resolve()
out.mkdir(exist_ok=True, parents=True)
b.ops.wm.read_factory_settings(use_empty=True)
scene = b.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 13
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.use_persistent_data = True
scene.world = b.data.worlds.new("Midnight")
scene.world.color = STUDIO_PROPS["world"]
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"


def surface(name, color, rough=0.35, metal=0):
    mat = b.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    return mat


studio = studio_materials()
floor = surface("Slate", STUDIO_PROPS["floor"], 0.54)
steel = surface("Brushed steel", STUDIO_PROPS["steel"], 0.29, 0.65)
stripe = surface("Inlay", STUDIO_PROPS["stripe"], 0.32, 0.32)
orange = surface("Vermilion", STUDIO_PROPS["orange"], 0.23, 0.15)
blue = surface("Glaze", studio["Glaze"], 0.2, 0.24)
edge = surface("Core", studio["Core"], 0.34, 0.18)
fresh = surface("Fresh surface", studio["Fresh surface"], 0.19, 0.16)
inner = surface("Inner glaze", studio["Inner glaze"], 0.24, 0.17)


def bevel(obj, width):
    mod = obj.modifiers.new("Edge", "BEVEL")
    mod.width = width
    mod.segments = 3
    mod.harden_normals = True


def box(loc, dims, mat, width=0.025):
    b.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = b.context.object
    obj.dimensions = dims
    b.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    bevel(obj, width)
    return obj


box((0, 0, -0.1), (200, 200, 0.2), floor)
for side in (-1, 1):
    x = side * 4.105
    box((x, 0, 1.33), (0.89, 1.48, 2.66), steel, 0.045)
    box((x, 0, 2.64), (0.9, 1.5, 0.08), stripe, 0.015)
    box((x, 0, 0.09), (1.15, 1.76, 0.18), steel)
    for i in range(9):
        box(
            (x, -0.742, 0.37 + i * 0.24),
            (0.22 if i % 4 == 0 else 0.09, 0.009, 0.018),
            stripe,
            0.003,
        )
for i in range(-12, 13):
    box((i * 0.5, -1.32, 0.001), (0.016, 0.23 if i % 2 == 0 else 0.11, 0.002), steel, 0)

solid = box((0, 0, 3.02), (8.32, 0.52, 0.68), blue, 0.018)
b.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=40, radius=0.48)
ball = b.context.object
ball.data.materials.append(orange)
b.ops.object.shade_smooth()


def pose(obj, x, y, angle):
    obj.location = ((x - 640) / 100, 0, (642 - y) / 100)
    obj.rotation_euler.y = angle


shards = []
children = data.get("children", [])
initial = len(data["polys"])
retired = {s["parent"]: s["tick"] for s in data.get("splits", [])}
for i, poly in enumerate(data["polys"] + [c["poly"] for c in children]):
    x, y = data["centers"][i] if i < initial else (0, 0)
    n = len(poly)
    verts = [
        ((u - x) / 100, depth, (y - v) / 100)
        for depth in (-0.26, 0.26)
        for u, v in poly
    ]
    faces = [tuple(reversed(range(n))), tuple(range(n, n * 2))]
    faces.extend((j, (j + 1) % n, n + (j + 1) % n, n + j) for j in range(n))
    mesh = b.data.meshes.new("Shard")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    shard = b.data.objects.new(f"Fragment {i}", mesh)
    scene.collection.objects.link(shard)
    pose(shard, x, y, 0)
    mesh.materials.append(blue if i < initial else inner)
    mesh.materials.append(edge)
    for face in list(mesh.polygons)[2:]:
        face.material_index = 1
    bevel(shard, 0.006 if i < initial else 0.003)
    shards.append(shard)


def aim(obj, at=(0, 0, 2.6)):
    obj.rotation_euler = (Vector(at) - obj.location).to_track_quat("-Z", "Y").to_euler()


b.ops.object.camera_add(location=(5, -19, 8))
scene.camera = b.context.object
scene.camera.data.lens = 57
aim(scene.camera)
for pos, power, size, col in [
    ((-5, -4, 11), 1550, 6, (1, 0.86, 0.74)),
    ((3, 4, 7), 2000, 4, (0.47, 0.8, 1)),
    ((7, -3, 5), 650, 4, (0.95, 0.96, 1)),
]:
    b.ops.object.light_add(type="AREA", location=pos)
    lamp = b.context.object
    lamp.data.energy = power
    lamp.data.size = size
    lamp.data.color = col
    aim(lamp)


def render(index, tick):
    row = min(data["frames"], key=lambda r: abs(r[0] - tick))
    pose(ball, row[1], row[2], 0)
    solid.hide_render = len(row) > 3
    tick = row[0]
    for i, shard in enumerate(shards):
        shard.hide_render = (
            not solid.hide_render or retired.get(i, float("inf")) <= tick
        )
        if i < initial:
            pose(shard, *data["centers"][i], 0)
        else:
            child = children[i - initial]
            if tick < child["birth"]:
                shard.hide_render = True
            if not shard.hide_render:
                transform = min(child["poses"], key=lambda r: abs(r[0] - tick))
                pose(shard, *transform[1:])
                shard.data.materials[1] = fresh if tick - child["birth"] < 22 else edge

    # Follow the main fall, then pull out once the secondary impacts settle.
    def ease(t):
        u = min(1, max(0, t))
        return u * u * (3 - 2 * u)

    focus = ease((tick - 340) / 235) * (1 - ease((tick - 730) / 450))
    camera = scene.camera
    camera.data.lens = 57 + 21 * focus
    aim(camera, (0, 0, 2.6 - 1.28 * focus))
    for j in range(len(row) // 3 - 1):
        k = 3 + j * 3
        pose(shards[data["events"][j][1]], *row[k : k + 3])
    scene.render.filepath = str(out / f"{index:04d}.png")
    b.ops.render.render(write_still=True)


timeline = [
    *range(0, 240, 12),
    *range(240, 360, 2),
    *range(360, 720, 4),
    *range(720, 1440, 12),
]
for index in map(int, args[2:]) if args[2:] else range(len(timeline)):
    if not (out / f"{index:04d}.png").exists():
        render(index, timeline[index])
