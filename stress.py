"""Reproducible parameter sweep for the single-panel simulation."""

import argparse
import math
import random
from multiprocessing import Pool

from fracture import MATERIALS
from impact import HZ, Impact


def sample(seed):
    rng = random.Random(seed)
    params = {
        "seed": seed,
        "material": tuple(MATERIALS)[seed % 3],
        "mass": rng.randint(1, 120),
        "velocity": rng.randint(0, 800),
        "x": rng.randint(300, 980),
    }
    sim = Impact(**params)
    assert abs(sum(v.area for v in sim.parts) - 832 * 68) < 0.01, params
    assert not sim.panel.unsupported(set()), params
    escaped = set()
    for i in range(3 * HZ):
        sim.step()
        if i % 48 == 0:
            for body in sim.space.bodies:
                assert all(
                    map(math.isfinite, (*body.position, *body.velocity, body.angle))
                ), params
                # A shard can fall off either end, then drift back underneath.
                # Its first sample below the surface must be outside the slab.
                if body.position.y > 650 and body not in escaped:
                    assert not 0 < body.position.x < 1280, params
                    escaped.add(body)
    assert sim.contact is not None, params
    assert len(sim.events) == len(sim.detached), params
    model = sim.secondary
    assert len(model.live) == len(sim.events) + len(model.splits), params
    areas = dict.fromkeys(sim.detached, 0.0)
    for shape, piece in model.live.items():
        areas[piece.root] += shape.area
    for root, area in areas.items():
        assert abs(area - sim.parts[root].area) < 0.01, params
    assert len({e["parent"] for e in model.splits}) == len(model.splits), params
    return (
        len(sim.events),
        len(model.splits),
        sum(e["kind"] == "floor" for e in model.splits),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=300)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.count < 1 or args.workers < 1 or not __debug__:
        parser.error("use positive counts and enable assertions")
    with Pool(args.workers) as pool:
        rows = pool.map(sample, range(args.count))
    print(f"PASS {len(rows)} runs; {sum(n > 0 for n, _, _ in rows)} with separation")
    print(f"Total splits {sum(r[1] for r in rows)}, floor {sum(r[2] for r in rows)}")
