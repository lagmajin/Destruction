"""Export a Destruction (seismic) playback to a ShaderLab generic-scene JSON.

The first renderer only supports sphere/box/plane primitives, PBR materials,
sun/point/ambient lights, atmosphere and height fog. Destruction 2D data is
mapped onto thin axis-aligned boxes (plate thickness in Z) with Y-up world
coordinates (Destruction y-down is negated), which is an approximation of
the original shapes; see docs for the known limits.
"""

import argparse
import json
import sys

import seismic_sim


def _scene():
    return {
        "version": 1,
        "units": "meter",
        "up": [0, 1, 0],
        "camera": {
            "position": [640.0, -560.0, -800.0],
            "target": [640.0, -560.0, 0.0],
            "up": [0, 1, 0],
            "focalLengthMm": 50.0,
            "sensorHeightMm": 24.0,
            "fNumber": 2.8,
            "focusDistance": 800.0,
            "exposureEV100": 3.3,
            "exposureComp": 0.0,
            "shutterAngle": 180.0,
        },
        "environment": {
            "type": "atmosphere",
            "rayleighScattering": [5.8e-6, 13.5e-6, 33.1e-6],
            "mieScattering": 3.2e-6,
            "mieExtinction": 3.6e-6,
            "mieAnisotropy": 0.76,
            "sunDirection": [-0.16, 0.10, 1.0],
            "sunIntensity": 70.0,
            "steps": 24,
        },
        "materials": {
            "stone": {"albedo": [0.5, 0.5, 0.5], "metal": 0.0, "rough": 0.8,
                      "emission": [0, 0, 0], "emissionStrength": 0.0},
            "ground": {"albedo": [0.2, 0.2, 0.2], "metal": 0.0, "rough": 0.9,
                       "emission": [0, 0, 0], "emissionStrength": 0.0},
        },
        "lights": [
            {"type": "sun", "direction": [-0.16, 0.10, 1.0], "color": [1.0, 1.0, 1.0],
             "intensity": 70.0, "angularRadius": 0.006},
            {"type": "ambient", "color": [0.05, 0.08, 0.16], "intensity": 1.0},
        ],
        "volume": {"type": "height_fog", "density": 0.018, "extinctionScale": 1.35,
                   "heightScale": 2.4, "anisotropy": 0.58, "color": [1.0, 1.0, 1.0]},
        "animation": {"fps": 24, "duration": 0.0, "time": 0.0},
    }


def export_seismic(frame_index=0):
    sim = seismic_sim.seismic_playback()
    frame = sim["frames"][frame_index]
    blocks = sim["blocks"]
    scene = _scene()
    table_y = blocks["tableY"]
    objects = [{"name": "table", "type": "box",
                 "center": [640.0, -table_y, 0.0],
                 "size": [1280.0, 40.0, 0.2], "material": "ground"}]
    broken = set(frame["broken"])
    for i, (x, y) in enumerate(frame["positions"]):
        if i in broken:
            continue
        objects.append({"name": "block_%d" % i, "type": "box",
                        "center": [x, -y, 0.0],
                        "size": [blocks["w"], blocks["h"], 0.2],
                        "material": "stone"})
    scene["objects"] = objects
    return scene


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    scene = export_seismic(args.frame)
    with open(args.out, "w") as fh:
        json.dump(scene, fh, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
