"""Local JSON API and portable replay bundle. No external web dependencies."""

import argparse
import base64
import gzip
import html
import json
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from bending import beam_playback
from cascade import Cascade
from composite import composite_playback
from crack_network import crack_junctions
from domino import Domino
from ductile import ductile_playback
from dynamic_structure import dynamic_structure_playback
from fracture import MATERIALS
from hollow import hollow_playback
from impact import HZ, Impact
from palette import (
    BACKGROUND,
    BALL,
    DOMINO,
    DUST,
    EFFECTS,
    FLASH,
    LETTERING,
    MATERIALS as MATERIAL_STYLES,
    RIMS,
    SPARK_ACCENTS,
    SPARK_BASES,
)
from playback import SecondaryTracks, flatten_fields, pose
from structure import structure_playback
from vessel3d import vessel3d_playback
from vessel_gltf import playback_glb, vessel_glb
from sphere3d import sphere3d_playback
from brittle_lattice import brittle_playback
from fatigue import fatigue_playback
from failure_modes import failure_playback

ROOT = Path(__file__).parent


def vessel_parameters(query):
    params = dict(parse_qsl(query, strict_parsing=True, max_num_fields=8))
    if params.keys() - {"kind", "material", "thickness", "speed", "height", "azimuth", "failure_model", "toughness"}:
        raise ValueError("unknown vessel parameter")
    return {k: v if k in ("kind", "material", "failure_model") else float(v) for k, v in params.items()}


def settings(query):
    raw = dict(parse_qsl(query, strict_parsing=True, max_num_fields=12))
    if raw.keys() - {
        "material",
        "x",
        "mass",
        "velocity",
        "seed",
        "drops",
        "stack",
        "gap",
        "secondary",
        "trial",
        "grain_angle",
        "drag",
    }:
        raise ValueError("unknown setting")
    material = raw.pop("material", "glass")
    drag_raw = raw.pop("drag", None)
    params = {key: int(value) for key, value in raw.items()}
    try:
        drag = 0.0 if drag_raw is None else float(drag_raw)
    except (TypeError, ValueError):
        raise ValueError("invalid drag")
    if not 0.0 <= drag <= 2.0:
        raise ValueError("drag outside 0-2")
    params["drag"] = drag
    angle = params.get("grain_angle", 0)
    if not -90 <= angle <= 90 or (angle and (
        material != "wood" or any(params.get(k, 0) for k in ("stack", "gap", "trial"))
    )):
        raise ValueError("grain angle is available for single wood panels")
    if not angle:
        params.pop("grain_angle", None)
    if params.get("secondary", 1) not in (0, 1):
        raise ValueError("invalid secondary flag")
    if params.get("trial", 0) not in (0, 1, 2, 3, 4):
        raise ValueError("unknown collision trial")
    if params.get("trial") and (
        material not in MATERIALS
        or any(
            params.get(k, v) != v
            for k, v in {
                "x": 640,
                "mass": 24,
                "seed": 7,
                "drops": 1,
                "velocity": 0,
                "stack": 0,
                "gap": 0,
            }.items()
        )
    ):
        raise ValueError("incompatible collision trial")
    if material in ("elastic", "plastic"):
        if any(
            params.get(k, v) != v
            for k, v in {
                "x": 640,
                "velocity": 0,
                "seed": 7,
                "drops": 1,
                "stack": 0,
                "gap": 0,
            }.items()
        ):
            raise ValueError("invalid beam scene")
        if not 8 <= params.get("mass", 24) <= 36:
            raise ValueError("beam mass outside 8-36")
    elif material not in MATERIALS or not 0 <= params.get("seed", 7) <= 9999:
        raise ValueError("invalid preset")
    if params.get("gap"):
        if (
            not 24 <= params["gap"] <= 46
            or params.get("stack")
            or params.get("drops", 1) != 1
        ):
            raise ValueError("invalid domino scene")
        if params.get("x", 640) != 640 or params.get("velocity", 0) != 0:
            raise ValueError("the ledge fixes ball position and initial speed")
    if params.get("stack", 0) not in (0, 45, 100):
        raise ValueError("unknown stack")
    if params.get("stack") and params.get("drops", 1) != 1:
        raise ValueError("choose a single drop in stack mode")
    return {
        "material": material,
        "x": 640,
        "mass": 24,
        "velocity": 0,
        "seed": 7,
        "drops": 1,
        "stack": 0,
        "gap": 0,
        "secondary": 1,
        "trial": 0,
        "drag": 0.0,
    } | params


def simulate(params, stride=8):
    if stride < 1:
        raise ValueError("invalid sampling stride")
    if params["material"] in ("elastic", "plastic"):
        return beam_playback(params, stride)
    controls = params.copy()
    trial = controls.pop("trial", 0)
    if trial:
        from collisions import collision_playback

        return collision_playback(params, stride)
    strength = controls.pop("stack", 0)
    gap = controls.pop("gap", 0)
    if gap:
        sim = Domino(
            seed=controls["seed"],
            material=controls["material"],
            mass=controls["mass"],
            gap=gap,
            secondary=controls["secondary"],
        )
    elif strength:
        controls.pop("drops", None)
        sim = Cascade(
            (controls.pop("material"), "wood", "concrete"),
            resilience=strength / 100,
            **controls,
        )
    else:
        sim = Impact(**controls)
    layers = [sim, *getattr(sim, "lower", [])]
    centers, polys, parts, levels = [], [], [], []
    for layer in layers:
        levels.append({"start": len(parts), "material": layer.material})
        dy = getattr(layer, "offset", 0)
        centers.extend(c + (0, dy) for c in layer.panel.centers)
        polys.extend([[p + (0, dy) for p in poly] for poly in layer.panel.polys])
        parts.extend(layer.parts)
    bodies = [part.body for part in parts]
    cursors = [0] * len(layers)
    events = []
    tracks = SecondaryTracks(sim.secondary)
    angles = []
    frames = []
    tiles = []
    # Only transmit transforms for moving pieces. The event order is stable.
    while True:
        tick = sim.tick
        for k, layer in enumerate(layers):
            for t, i, cause in layer.events[cursors[k] :]:
                events.append((t, levels[k]["start"] + i, cause))
            cursors[k] = len(layer.events)
        sample = (
            tick == sim.duration
            or tick % stride == 0
            or (sim.contact is not None and tick - sim.contact <= 100)
            or (sim.returns and tick - sim.returns[-1]["tick"] <= 50)
        )
        tracks.update(tick, sample)
        if sample:
            row = [tick, round(sim.ball.position.x, 2), round(sim.ball.position.y, 2)]
            for _, i, _ in events:
                row.extend((0, 0, 0) if i in tracks.removed else pose(bodies[i]))
            angles.append(round(sim.ball.angle, 5))
            frames.append(row)
            if gap:
                tiles.append([pose(t) for t in sim.tiles])
        if tick == sim.duration:
            break
        sim.step()
    if not sim.hits:
        raise ValueError("ball did not reach the panel")
    # Collected after stepping: each layer fills its arrival map as it fails.
    amplitudes = [0.0] * len(parts)
    for layer, level in zip(layers, levels):
        for i, amp in getattr(layer, "arrival", {}).items():
            if 0 <= i < len(layer.panel.polys):
                amplitudes[level["start"] + i] = max(
                    amplitudes[level["start"] + i], amp
                )
    fields = flatten_fields(layers, levels, len(parts))
    return {
        "version": 2,
        **tracks.result(),
        "tiles": tiles,
        "hitX": getattr(sim, "hit_x", sim.origin[0]),
        "params": params,
        "hz": HZ,
        "blocks": sim.blocks,
        "contact": sim.hits[0]["tick"],
        "hits": sim.hits,
        "returns": sim.returns,
        "cracks": sim.cracks,
        "crackJunctions": crack_junctions(sim.cracks),
        "amplitudes": [round(a, 3) for a in amplitudes],
        "fields": fields,
        "centers": centers,
        "polys": polys,
        "events": events,
        "levels": levels,
        "height": getattr(sim, "height", 720),
        "markers": sorted(
            {h["tick"] for h in sim.hits + sim.returns}
            | {layer.events[0][0] for layer in layers[1:] if layer.events}
        ),
        "ballAngles": angles,
        "ballCracks": sim.surface.cracks,
        "frames": frames,
    }


def page(presets):
    materials = {name: list(style) for name, style in MATERIAL_STYLES.items()}
    lettering = (ROOT / "lettering.html").read_text(encoding="utf-8").replace(
        "/*LETTERING*/{}", json.dumps(LETTERING, separators=(",", ":"))
    )
    return (
        (ROOT / "lab.html")
        .read_text(encoding="utf-8")
        .replace("<!--TYPEFX-->", html.escape(lettering))
        .replace("/*PRESETS*/[]", json.dumps(presets, separators=(",", ":")))
        .replace(
            "/*MATERIALS*/{}",
            json.dumps(materials, ensure_ascii=False, separators=(",", ":")),
        )
        .replace("/*DOMINO*/{}", json.dumps(DOMINO, separators=(",", ":")))
        .replace("/*RIMS*/{}", json.dumps(RIMS, separators=(",", ":")))
        .replace("/*FLASH*/{}", json.dumps(FLASH, separators=(",", ":")))
        .replace("/*EFFECTS*/{}", json.dumps(EFFECTS, separators=(",", ":")))
        .replace("/*BACKGROUND*/'#09111c'", repr(BACKGROUND))
        .replace("/*BACKGROUND*/#09111c", BACKGROUND)
        .replace("/*BALL*/{}", json.dumps(BALL, separators=(",", ":")))
        .replace("/*DUST*/{}", json.dumps(DUST, separators=(",", ":")))
        .replace("/*SPARKBASES*/{}", json.dumps(SPARK_BASES, separators=(",", ":")))
        .replace(
            "/*SPARKACCENTS*/[]", json.dumps(SPARK_ACCENTS, separators=(",", ":"))
        )
    )


def preset_queries():
    """Yield initial setups; run each fracture scene both with and without secondary splits."""
    for seed in (7, 1, 8):
        for material in MATERIALS:
            for mass in (12, 13, 14, 18, 24, 36, 48):
                yield f"material={material}&mass={mass}&seed={seed}"
    for material, mass in zip(MATERIALS, (12, 14, 17)):
        yield f"material={material}&mass={mass}&drops=8"
    for strength in (45, 100):
        yield f"mass=36&stack={strength}"
    yield "gap=36"
    for trial in range(1, 5):
        for material in MATERIALS:
            yield f"trial={trial}&material={material}"


def pack(run):
    raw = json.dumps(run, separators=(",", ":"), allow_nan=False).encode()
    return {
        "params": run["params"],
        "gzip": base64.b64encode(gzip.compress(raw, 5, mtime=0)).decode(),
    }


def bundle():
    for query in preset_queries():
        for enabled in (1, 0):
            yield pack(simulate(settings(f"{query}&secondary={enabled}")))
    for model in ("elastic", "plastic"):
        yield pack(simulate(settings(f"material={model}")))


@lru_cache(maxsize=8)
def encoded(query):
    return gzip.compress(
        json.dumps(simulate(settings(query)), separators=(",", ":")).encode(), 3
    )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            data = page([]).encode()
            mime = "text/html; charset=utf-8"
        elif url.path == "/hollow":
            data = (ROOT / "hollow.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/composite":
            data = (ROOT / "composite.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/ductile":
            data = (ROOT / "ductile.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/structure":
            data = (ROOT / "structure.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/vessel3d":
            data = (ROOT / "vessel3d.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/brittle":
            data = (ROOT / "brittle.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/fatigue":
            data = (ROOT / "fatigue.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/failure-modes":
            data = (ROOT / "failure_modes.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path == "/api/failure-modes":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=8))
                mode = params.pop("mode", "compression")
                if "confinement" in params and params["confinement"] not in ("0", "1"):
                    raise ValueError("invalid confinement")
                values = {k: (v if k in ("material", "side", "direction", "surface") else v == "1" if k == "confinement"
                              else int(v) if k == "seed" else float(v)) for k, v in params.items()}
                data = json.dumps(failure_playback(mode, **values), separators=(",", ":"),
                                  allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path == "/sphere3d":
            data = (ROOT / "sphere3d.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif url.path in ("/api/sphere3d", "/api/sphere3d.glb"):
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=6))
                if params.keys() - {"height", "speed", "core", "level", "toughness", "material"}:
                    raise ValueError("unknown sphere parameter")
                values = {k: v if k == "material" else int(v) if k == "level" else float(v)
                          for k, v in params.items()}
                result = sphere3d_playback(**values)
                data = playback_glb(result) if url.path.endswith(".glb") else json.dumps(
                    result, separators=(",", ":"), allow_nan=False).encode()
            except ModuleNotFoundError:
                self.send_error(503, "Install requirements-3d.txt")
                return
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "model/gltf-binary" if url.path.endswith(".glb") else "application/json"
        elif url.path == "/api/fatigue":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=4))
                if params.keys() - {"material", "speed", "cycles", "fatigue"}:
                    raise ValueError("unknown fatigue parameter")
                if "fatigue" in params and params["fatigue"] not in ("0", "1"):
                    raise ValueError("invalid fatigue flag")
                values = {k: (v if k == "material" else int(v) == 1 if k == "fatigue"
                              else int(v) if k == "cycles" else float(v)) for k, v in params.items()}
                data = json.dumps(fatigue_playback(**values), separators=(",", ":"),
                                  allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path == "/api/brittle":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=13))
                if params.keys() - {"notch", "speed", "strength", "disorder", "seed", "twin", "load_time",
                                    "grain_angle", "strength_ratio", "stiffness_ratio", "loading", "pulse", "pulse_x"}:
                    raise ValueError("unknown lattice parameter")
                if "twin" in params and params["twin"] not in ("true", "false"):
                    raise ValueError("invalid twin setting")
                values = {k: (v if k == "loading" else v == "true" if k == "twin" else int(v) if k == "seed" else float(v))
                          for k, v in params.items()}
                data = json.dumps(brittle_playback(**values), separators=(",", ":"),
                                  allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path in ("/api/vessel3d", "/api/vessel3d.glb"):
            try:
                params = vessel_parameters(url.query)
                if url.path.endswith(".glb"):
                    data = vessel_glb(**params)
                else:
                    data = json.dumps(vessel3d_playback(**params), separators=(",", ":"),
                                      allow_nan=False).encode()
            except ModuleNotFoundError as error:
                self.send_error(503, "Install requirements-3d.txt to enable the 3D experiment")
                return
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "model/gltf-binary" if url.path.endswith(".glb") else "application/json"
        elif url.path == "/api/structure":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=5))
                if params.keys() - {"kind", "loss", "strength", "load_scale", "mode"}:
                    raise ValueError("unknown structure parameter")
                mode = params.pop("mode", "staged")
                if mode not in ("staged", "dynamic"):
                    raise ValueError("unknown structure mode")
                playback = dynamic_structure_playback if mode == "dynamic" else structure_playback
                data = json.dumps(playback(**{k: v if k in ("kind", "loss") else float(v)
                                              for k, v in params.items()}),
                                  separators=(",", ":"), allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path == "/api/ductile":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=4))
                if params.keys() - {"mass", "velocity", "yield_strain", "tear"}:
                    raise ValueError("unknown ductile parameter")
                data = json.dumps(ductile_playback(**{k: float(v) for k, v in params.items()}),
                                  separators=(",", ":"), allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path == "/api/composite":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=4))
                if params.keys() - {"layup", "mass", "interface", "velocity"}:
                    raise ValueError("unknown composite parameter")
                data = json.dumps(composite_playback(**{k: v if k == "layup" else float(v)
                                                       for k, v in params.items()}),
                                  separators=(",", ":"), allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path == "/api/hollow":
            try:
                params = dict(parse_qsl(url.query, strict_parsing=True, max_num_fields=4))
                if params.keys() - {"kind", "thickness", "impulse", "angle"}:
                    raise ValueError("unknown hollow parameter")
                data = json.dumps(hollow_playback(**{k: v if k == "kind" else float(v)
                                                    for k, v in params.items()}),
                                  separators=(",", ":"), allow_nan=False).encode()
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        elif url.path == "/api/run":
            try:
                data = encoded(url.query)
            except ValueError as error:
                self.send_error(400, str(error))
                return
            mime = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        if url.path == "/api/sphere3d.glb":
            self.send_header("Content-Disposition", 'attachment; filename="sphere-fracture.glb"')
        if url.path == "/api/vessel3d.glb":
            self.send_header("Content-Disposition", 'attachment; filename="vessel-fracture.glb"')
        if url.path == "/api/run":
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    if args.bundle:
        args.bundle.write_text(page(list(bundle())), encoding="utf-8")
    else:
        HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
