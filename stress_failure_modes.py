"""Reproducible parameter sweeps for normalized material experiments."""
import argparse
import math
import random

from failure_modes import failure_playback


def check(mode, params):
    data = failure_playback(mode, **params)
    frames = data["frames"]
    previous = set()
    for frame in frames:
        broken = set(frame.get("broken", []))
        if not previous <= broken:
            raise ValueError("fracture healed")
        previous = broken
        if mode == "combustion":
            for s in frame["segments"]:
                if not 0 <= s["ash"] <= s["char"] <= 1:
                    raise ValueError("invalid layer fraction")
        elif mode == "compression":
            if any(not math.isfinite(v) for p in frame["positions"] for v in p):
                raise ValueError("invalid position")
        elif mode == "thermal":
            if any(not 0 <= t <= 1 for t in frame["temperature"]):
                raise ValueError("invalid temperature")
        elif mode == "blast":
            if any(not math.isfinite(v) for p in frame["positions"] for v in p):
                raise ValueError("invalid position")
            wave = frame.get("wave")
            if wave and (not all(math.isfinite(x) for x in wave) or wave[2] < 0):
                raise ValueError("invalid shock wave")
        elif mode == "penetration":
            if any(not math.isfinite(v) for p in frame["positions"] for v in p):
                raise ValueError("invalid position")
            tool = frame.get("tool")
            if tool and (not all(math.isfinite(x) for x in tool) or tool[2] <= 0 or tool[4] not in (0, 1, 2)):
                raise ValueError("invalid projectile state")
        elif mode == "terrain":
            proj = frame.get("projectile")
            if proj and (not all(math.isfinite(x) for x in proj) or proj[2] <= 0 or proj[4] not in (0, 1)):
                raise ValueError("invalid terrain projectile")
            if any(not math.isfinite(h) for h in frame.get("surface", [])):
                raise ValueError("invalid bed surface")
            if any(not math.isfinite(x) for e in frame.get("ejecta", []) for x in e):
                raise ValueError("invalid ejecta")
        elif mode == "flow":
            if any(not math.isfinite(v) for p in frame["positions"] for v in p):
                raise ValueError("invalid flow position")
        elif mode == "seismic":
            if any(not math.isfinite(v) for p in frame["positions"] for v in p):
                raise ValueError("invalid position")
            if not all(math.isfinite(x) for b in frame.get("boxes", []) for x in b):
                raise ValueError("invalid block pose")
            if not all(math.isfinite(x) for x in frame.get("table", [])):
                raise ValueError("invalid table motion")
        elif any(not math.isfinite(a) for a in frame["angles"]):
            raise ValueError("invalid rotation")
    return len(previous) if mode != "combustion" else sum(s["ash"] for s in frames[-1]["segments"])


def cases(seed):
    rng = random.Random(seed)
    yield "compression", dict(material=rng.choice(["stone", "concrete"]), seed=seed,
                              strain=rng.uniform(.03, .35), strength=rng.uniform(.5, 2),
                              confinement=rng.choice([True, False]))
    yield "torsion", dict(material=rng.choice(["brittle", "ductile"]), waist=rng.uniform(.5, 1),
                          turns=rng.uniform(.1, 3), strength=rng.uniform(.5, 2))
    yield "thermal", dict(material=rng.choice(["glass", "ceramic"]), seed=seed,
                          direction=rng.choice(["heat", "cool"]), surface=rng.choice(["edges", "left"]),
                          shock=rng.uniform(.5, 2), rate=rng.uniform(.2, 3))
    yield "combustion", dict(material=rng.choice(["wood", "paper"]), seed=seed,
                             side=rng.choice(["top", "bottom"]), exposure=rng.uniform(.5, 2))
    yield "blast", dict(seed=seed, charge=rng.uniform(.5, 2.5), strength=rng.uniform(.5, 2))
    yield "penetration", dict(seed=seed, speed=rng.uniform(10, 38), strength=rng.uniform(.5, 2))
    yield "terrain", dict(seed=seed, speed=rng.uniform(10, 38), strength=rng.uniform(.5, 2))
    yield "flow", dict(seed=seed, speed=rng.uniform(10, 38), strength=rng.uniform(.5, 2))
    yield "seismic", dict(seed=seed, amplitude=rng.uniform(.2, 2.5))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.count <= 10000:
        parser.error("count must be 1..10000")
    ranges = {}
    for seed in range(args.count):
        for mode, params in cases(seed):
            try:
                value = check(mode, params)
            except Exception as exc:
                raise RuntimeError((seed, mode, params)) from exc
            lo, hi = ranges.get(mode, (value, value))
            ranges[mode] = min(lo, value), max(hi, value)
        if (seed+1) % 500 == 0:
            print(seed+1, ranges, flush=True)
    print("PASS", args.count*9, ranges)
