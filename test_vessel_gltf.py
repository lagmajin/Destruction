import json
import math
import struct
import unittest

from vessel_gltf import playback_glb, rotation_y_up, sphere_triangles, y_up


def unpack_glb(content):
    magic, version, length = struct.unpack_from("<4sII", content)
    assert (magic, version, length) == (b"glTF", 2, len(content))
    size, kind = struct.unpack_from("<I4s", content, 12)
    assert kind == b"JSON" and size % 4 == 0
    doc = json.loads(content[20:20+size])
    offset = 20 + size
    size, kind = struct.unpack_from("<I4s", content, offset)
    assert kind == b"BIN\0" and size % 4 == 0
    return doc, content[offset+8:offset+8+size]


def accessor_values(doc, binary, index):
    accessor = doc["accessors"][index]
    view = doc["bufferViews"][accessor["bufferView"]]
    width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[accessor["type"]]
    return [struct.unpack_from("<" + "f" * width, binary, view["byteOffset"] + i * width * 4)
            for i in range(accessor["count"])]


class VesselGltfTests(unittest.TestCase):
    def test_coordinate_conversion(self):
        self.assertEqual(y_up((1, 2, 3)), (1, 3, -2))
        self.assertEqual(rotation_y_up((4, 1, 2, 3)), (1, 3, -2, 4))

    def test_animation_and_buffer(self):
        data = {"params": {"material": "glass"}, "fps": 25, "strikes": [],
                "cells": [{"vertices": [(0, 0, 0), (1, 0, 0), (0, 1, 0)],
                           "faces": [(0, 1, 2)]}],
                "frames": [{"poses": [[1, 2, 3, 1, 0, 0, 0]], "ball": [0, 0, 1]},
                           {"poses": [[4, 5, 6, -1, 0, 0, 0]], "ball": [0, 1, 1]}]}
        doc, binary = unpack_glb(playback_glb(data))
        self.assertEqual(len(doc["nodes"]), 2)
        self.assertEqual(doc["buffers"][0]["byteLength"], len(binary))
        for view in doc["bufferViews"]:
            self.assertEqual(view["byteOffset"] % 4, 0)
            self.assertLessEqual(view["byteOffset"] + view["byteLength"], len(binary))
        animation = doc["animations"][0]
        self.assertEqual(len(animation["channels"]), 3)
        translation = accessor_values(doc, binary, animation["samplers"][0]["output"])
        rotation = accessor_values(doc, binary, animation["samplers"][1]["output"])
        self.assertEqual(translation, [(1, 3, -2), (4, 6, -5)])
        self.assertEqual(rotation[0], rotation[1])
        times = accessor_values(doc, binary, animation["samplers"][0]["input"])
        self.assertAlmostEqual(times[1][0], .04)

    def test_sphere_faces_point_outward(self):
        from vessel_gltf import normal
        for tri in sphere_triangles():
            n = normal(*tri)
            center = tuple(sum(p[i] for p in tri) / 3 for i in range(3))
            self.assertGreater(sum(a*b for a, b in zip(n, center)), 0)
            self.assertTrue(all(math.isfinite(x) for x in n))

    def test_export_without_striker(self):
        data = {"params": {"material": "ceramic"}, "fps": 25,
                "cells": [{"vertices": [(0, 0, 0), (1, 0, 0), (0, 1, 0)], "faces": [(0, 1, 2)]}],
                "frames": [{"poses": [[0, 0, 0, 1, 0, 0, 0]]}]}
        doc, _ = unpack_glb(playback_glb(data))
        self.assertEqual(len(doc["nodes"]), 1)
        self.assertEqual(len(doc["materials"]), 1)
        self.assertEqual(len(doc["animations"][0]["channels"]), 2)
