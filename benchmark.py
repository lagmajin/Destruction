"""Measure median wall times for three seconds of simulation and track sampling."""

import argparse
import gc
import statistics
import time

from fracture import _layout
from lab import settings, simulate

QUERIES = (
    "mass=12",
    "mass=36",
    "material=wood&mass=36",
    "material=concrete&mass=36",
    "mass=36&stack=45",
    "mass=36&stack=100",
)


def measure(query, repeats, cold):
    params = settings(query)
    elapsed = []
    for _ in range(repeats + 1):
        gc.collect()
        if cold:
            _layout.cache_clear()
        start = time.perf_counter()
        run = simulate(params)
        elapsed.append(time.perf_counter() - start)
        counts = len(run["events"]), len(run["splits"])
        del run
    return statistics.median(elapsed[1:]), *counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--cold", action="store_true", help="clear Voronoi cache before each run"
    )
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("runs must be positive")
    print("condition,secondary,seconds,detached,splits")
    for case in QUERIES:
        for flag in (0, 1):
            seconds, first, extra = measure(
                f"{case}&secondary={flag}", args.runs, args.cold
            )
            print(f"{case},{flag},{seconds:.4f},{first},{extra}", flush=True)
