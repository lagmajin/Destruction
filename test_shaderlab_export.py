import unittest

import seismic_sim
import shaderlab_export


class ShaderlabExportTests(unittest.TestCase):
    def test_scene_schema(self):
        scene = shaderlab_export.export_seismic()
        self.assertEqual(scene["version"], 1)
        self.assertEqual(scene["units"], "meter")
        self.assertEqual(len(scene["up"]), 3)
        for f in ("position", "target", "up"):
            self.assertEqual(len(scene["camera"][f]), 3)
        for f in ("focalLengthMm", "sensorHeightMm", "fNumber", "focusDistance",
                  "exposureEV100", "exposureComp", "shutterAngle"):
            self.assertIn(f, scene["camera"])
        self.assertEqual(scene["environment"]["type"], "atmosphere")
        for m in scene["materials"].values():
            for f in ("albedo", "metal", "rough", "emission", "emissionStrength"):
                self.assertIn(f, m)
        self.assertEqual(scene["volume"]["type"], "height_fog")
        for o in scene["objects"]:
            self.assertIn(o["type"], ("sphere", "box", "plane"))
            self.assertIn(o["material"], scene["materials"])
        for l in scene["lights"]:
            self.assertIn(l["type"], ("sun", "point", "ambient"))

    def test_objects_include_table_and_all_blocks(self):
        scene = shaderlab_export.export_seismic()
        self.assertEqual(len(scene["objects"]), 1 + len(scene["objects"][1:]))
        self.assertEqual(scene["objects"][0]["name"], "table")
        for i, o in enumerate(scene["objects"][1:]):
            self.assertEqual(o["name"], "block_%d" % i)

    def test_object_geometry(self):
        scene = shaderlab_export.export_seismic()
        table = scene["objects"][0]
        self.assertEqual(table["size"], [1280.0, 40.0, 1.0])
        self.assertEqual(table["material"], "table")
        block = scene["objects"][1]
        self.assertEqual(block["size"], [seismic_sim.BLOCK_W, seismic_sim.BLOCK_H, 1.0])
        self.assertEqual(block["material"], "stone")

    def test_last_frame_still_exports_all_blocks(self):
        scene = shaderlab_export.export_seismic(frame_index=-1)
        self.assertEqual(len(scene["objects"]), 1 + len(seismic_sim.seismic_playback()["frames"][-1]["positions"]))


if __name__ == "__main__":
    unittest.main()
