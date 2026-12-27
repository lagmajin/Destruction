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
        s = shaderlab_export.SCALE
        table = scene["objects"][0]
        self.assertEqual(table["size"], [1280.0 * s, 40.0 * s, 1.0 * s])
        self.assertEqual(table["material"], "table")
        block = scene["objects"][1]
        self.assertEqual(block["size"], [seismic_sim.BLOCK_W * s, seismic_sim.BLOCK_H * s, 1.0 * s])
        self.assertEqual(block["material"], "stone")

    def test_last_frame_still_exports_all_blocks(self):
        scene = shaderlab_export.export_seismic(frame_index=-1)
        self.assertEqual(len(scene["objects"]), 1 + len(seismic_sim.seismic_playback()["frames"][-1]["positions"]))

    def _frame_half_width(self, scene):
        cam = scene["camera"]
        tan_h = ((cam["sensorHeightMm"] * (900.0 / 560.0)) / 2.0) / cam["focalLengthMm"]
        return cam["focusDistance"] * tan_h

    def test_camera_fits_all_objects_without_margin(self):
        for frame_index in (0, -1):
            scene = shaderlab_export.export_seismic(frame_index=frame_index)
            cam = scene["camera"]
            half_h = self._frame_half_width(scene)
            xs = []
            for o in scene["objects"]:
                sx = o["size"][0]
                xs += [o["center"][0] - sx / 2.0, o["center"][0] + sx / 2.0]
            xmin, xmax = min(xs), max(xs)
            cx = (xmin + xmax) / 2.0
            self.assertAlmostEqual(cam["position"][0], cx, places=6)
            self.assertAlmostEqual(cam["target"][0], cx, places=6)
            self.assertAlmostEqual(xmin, cx - half_h, places=6,
                                   msg="frame %d leaves a left margin" % frame_index)
            self.assertAlmostEqual(xmax, cx + half_h, places=6,
                                   msg="frame %d leaves a right margin" % frame_index)

    def test_table_spans_full_frame_width(self):
        scene = shaderlab_export.export_seismic()
        table = scene["objects"][0]
        half_h = self._frame_half_width(scene)
        cam = scene["camera"]
        self.assertAlmostEqual(table["center"][0] - table["size"][0] / 2.0,
                               cam["position"][0] - half_h, places=6)
        self.assertAlmostEqual(table["center"][0] + table["size"][0] / 2.0,
                               cam["position"][0] + half_h, places=6)


if __name__ == "__main__":
    unittest.main()
