"""Topology of completed panel crack segments in the display model."""

from collections import Counter
from collections import defaultdict


def crack_junctions(cracks):
    """Return visible junctions with the arrival time and cells of each arm."""
    arms = defaultdict(dict)
    for start, end, a, b, i, j in cracks:
        a, b = tuple(a), tuple(b)
        if a == b:
            continue
        edge = tuple(sorted((a, b)))
        arms[a][edge] = min(arms[a].get(edge, (float("inf"), i, j)), (start, i, j))
        arms[b][edge] = min(arms[b].get(edge, (float("inf"), i, j)), (end, i, j))
    return [(point, sorted(edges.values())) for point, edges in sorted(arms.items())
            if len(edges) >= 3]


def crack_network(cracks):
    """Measure junctions and joins as complete seams become visible.

    Endpoints are the canonical coordinates produced by Panel.shared. A join
    connects two previously separate networks. A closure connects endpoints
    already in the same network. Simultaneous completions use coordinate order.
    """
    parent = {}
    degree = Counter()
    joins, closures = [], []
    seen = set()

    def find(point):
        while parent[point] != point:
            parent[point] = parent[parent[point]]
            point = parent[point]
        return point

    for end, a, b in sorted(
        (end, *sorted((tuple(a), tuple(b))))
        for _, end, a, b, *_ in cracks
    ):
        if a == b or (a, b) in seen:
            continue
        seen.add((a, b))
        known_a, known_b = a in parent, b in parent
        if known_a and known_b:
            if find(a) == find(b):
                closures.append((end, a, b))
            else:
                joins.append((end, a, b))
        parent.setdefault(a, a)
        parent.setdefault(b, b)
        parent[find(b)] = find(a)
        degree.update((a, b))

    return {
        "segments": len(seen),
        "components": len({find(point) for point in parent}),
        "tips": sum(n == 1 for n in degree.values()),
        "junctions": sorted(point for point, n in degree.items() if n >= 3),
        "joins": joins,
        "closures": closures,
    }


if __name__ == "__main__":
    import argparse
    import json

    from impact import Impact

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mass", type=float, default=12)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--material", choices=("glass", "wood", "concrete"), default="glass")
    parser.add_argument("--ticks", type=int, default=450)
    args = parser.parse_args()
    if args.ticks < 0:
        parser.error("ticks must be nonnegative")
    sim = Impact(mass=args.mass, seed=args.seed, material=args.material)
    for _ in range(args.ticks):
        sim.step()
    result = crack_network(sim.cracks)
    result["junctions"] = len(result["junctions"])
    result["joins"] = len(result["joins"])
    result["closures"] = len(result["closures"])
    print(json.dumps(result, indent=2))
