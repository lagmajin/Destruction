"""Quasi-static, planar truss experiments with progressive member failure.

This is a visual model of load redistribution. Coordinates are pixels and
capacities are illustrative. It is unsuitable for engineering calculations.
"""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Member:
    a: int
    b: int
    kind: str
    stiffness: float
    tension: float
    compression: float


@dataclass
class Frame:
    nodes: list
    members: list
    supports: dict
    loads: list
    trigger: int


def solve_linear(matrix, rhs, tolerance=1e-9):
    """Solve a dense system with partial pivoting, or report a mechanism."""
    n = len(rhs)
    rows = [list(row) + [value] for row, value in zip(matrix, rhs)]
    scale = max((abs(v) for row in matrix for v in row), default=0)
    for col in range(n):
        pivot = max(range(col, n), key=lambda i: abs(rows[i][col]))
        if abs(rows[pivot][col]) <= tolerance * max(scale, 1):
            raise ValueError("mechanism")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for i in range(col + 1, n):
            factor = rows[i][col] / rows[col][col]
            if factor:
                for j in range(col + 1, n + 1):
                    rows[i][j] -= factor * rows[col][j]
                rows[i][col] = 0
    result = [0.0] * n
    for i in range(n - 1, -1, -1):
        result[i] = (rows[i][n] - sum(rows[i][j] * result[j] for j in range(i + 1, n))) / rows[i][i]
    return result


def make_frame(kind="building"):
    if kind not in ("building", "bridge", "wall"):
        raise ValueError("unknown structure")
    nodes, members, loads = [], [], []

    def node(x, y, load=0):
        nodes.append((x, y))
        loads.append((0, load))
        return len(nodes) - 1

    def member(a, b, kind):
        stiffness, tension, compression = {
            "column": (180000, 100, 75), "beam": (140000, 85, 70),
            "brace": (100000, 65, 55), "deck": (160000, 100, 80),
        }[kind]
        members.append(Member(a, b, kind, stiffness, tension, compression))
        return len(members) - 1

    if kind in ("building", "wall"):
        bays, floors = (4, 3) if kind == "building" else (3, 2)
        grid = [[node((c - bays / 2) * 90, -r * 72, 0 if r == 0 else 12)
                 for c in range(bays + 1)] for r in range(floors + 1)]
        supports = {i: (True, True) for i in grid[0]}
        trigger = None
        for r in range(floors):
            for c in range(bays + 1):
                index = member(grid[r][c], grid[r + 1][c], "column")
                if r == 0 and c == bays // 2:
                    trigger = index
            for c in range(bays):
                member(grid[r + 1][c], grid[r + 1][c + 1], "beam")
                a, b = (grid[r][c], grid[r + 1][c + 1]) if c % 2 == 0 else (grid[r][c + 1], grid[r + 1][c])
                member(a, b, "brace")
                if kind == "wall":
                    a, b = (grid[r][c + 1], grid[r + 1][c]) if c % 2 == 0 else (grid[r][c], grid[r + 1][c + 1])
                    member(a, b, "brace")
    else:
        bays = 6
        bottom = [node((c - bays / 2) * 70, 0, 10 if 0 < c < bays else 5) for c in range(bays + 1)]
        top = [node((c - bays / 2) * 70, -65, 0) for c in range(bays + 1)]
        supports = {bottom[0]: (True, True), bottom[-1]: (False, True)}
        trigger = None
        for c in range(bays):
            member(bottom[c], bottom[c + 1], "deck")
            member(top[c], top[c + 1], "beam")
            index = member(bottom[c] if c % 2 == 0 else bottom[c + 1],
                           top[c + 1] if c % 2 == 0 else top[c], "brace")
            if c == bays // 2:
                trigger = index
            member(bottom[c + 1] if c % 2 == 0 else bottom[c],
                   top[c] if c % 2 == 0 else top[c + 1], "brace")
        for c in range(bays + 1):
            member(bottom[c], top[c], "column")
    return Frame(nodes, members, supports, loads, trigger)


def analyze(frame, removed=(), load_scale=1.0, strength=1.0):
    if not all(math.isfinite(v) and v > 0 for v in (load_scale, strength)):
        raise ValueError("load and strength must be positive and finite")
    removed = set(removed)
    if not removed <= set(range(len(frame.members))):
        raise ValueError("unknown member")
    adjacency = [[] for _ in frame.nodes]
    for i, m in enumerate(frame.members):
        if i not in removed:
            adjacency[m.a].append(m.b)
            adjacency[m.b].append(m.a)
    held = set(frame.supports)
    stack = list(held)
    while stack:
        for node in adjacency[stack.pop()]:
            if node not in held:
                held.add(node)
                stack.append(node)
    unsupported = sorted(set(range(len(frame.nodes))) - held)
    free = [(i, axis) for i in sorted(held) for axis in (0, 1)
            if not frame.supports.get(i, (False, False))[axis]]
    index = {dof: k for k, dof in enumerate(free)}
    n = len(free)
    stiffness = [[0.0] * n for _ in range(n)]
    loads = [frame.loads[i][axis] * load_scale for i, axis in free]
    directions = {}
    for i, m in enumerate(frame.members):
        if i in removed or m.a not in held or m.b not in held:
            continue
        ax, ay = frame.nodes[m.a]
        bx, by = frame.nodes[m.b]
        length = math.hypot(bx - ax, by - ay)
        x, y = (bx - ax) / length, (by - ay) / length
        directions[i] = (x, y, length)
        vector = (-x, -y, x, y)
        dofs = ((m.a, 0), (m.a, 1), (m.b, 0), (m.b, 1))
        for p, dp in enumerate(dofs):
            if dp not in index:
                continue
            for q, dq in enumerate(dofs):
                if dq in index:
                    stiffness[index[dp]][index[dq]] += m.stiffness / length * vector[p] * vector[q]
    try:
        displacement = solve_linear(stiffness, loads)
    except ValueError:
        return {"mechanism": True, "unsupported": unsupported, "displacements": [], "forces": [], "ratios": []}
    motion = [[displacement[index[(i, a)]] if (i, a) in index else 0.0 for a in (0, 1)]
              for i in range(len(frame.nodes))]
    forces = [0.0] * len(frame.members)
    ratios = [0.0] * len(frame.members)
    for i, (x, y, length) in directions.items():
        m = frame.members[i]
        dx = motion[m.b][0] - motion[m.a][0]
        dy = motion[m.b][1] - motion[m.a][1]
        forces[i] = m.stiffness / length * (dx * x + dy * y)
        ratios[i] = abs(forces[i]) / ((m.tension if forces[i] >= 0 else m.compression) * strength)
    return {"mechanism": False, "unsupported": unsupported, "displacements": motion,
            "forces": forces, "ratios": ratios}


def release_support(frame):
    """Central footing for a building, right bearing for a bridge."""
    return min(frame.supports, key=lambda i: abs(frame.nodes[i][0])) if len(frame.supports) > 2 else max(
        frame.supports, key=lambda i: frame.nodes[i][0])


def collapse_sequence(frame, *, load_scale=1, strength=1, trigger=True, loss="member"):
    """Recalculate loads after each failure, removing the most overloaded member."""
    if loss not in ("member", "support"):
        raise ValueError("unknown failure type")
    removed, released = set(), set()
    triggered = not trigger
    working = Frame(frame.nodes, frame.members, dict(frame.supports), frame.loads, frame.trigger)
    stages = []
    for step in range(len(frame.members) + 1):
        result = analyze(working, removed, load_scale, strength)
        stages.append({"removed": sorted(removed), "released": sorted(released), **result})
        if result["mechanism"] or result["unsupported"]:
            break
        candidates = [(ratio, i) for i, ratio in enumerate(result["ratios"])
                      if i not in removed and ratio >= 1]
        if candidates:
            removed.add(max(candidates)[1])
        elif not triggered:
            triggered = True
            if loss == "member":
                removed.add(frame.trigger)
            else:
                node = release_support(frame)
                released.add(node)
                del working.supports[node]
        else:
            break
    return stages


def structure_playback(*, kind="building", strength=.52, load_scale=1, loss="member"):
    """Animate the staged failures with a constrained particle truss.

    The static solver selects failures. The animation uses a separate rigid
    length model to show the motion after support paths are lost.
    """
    import pymunk as pm

    if not all(math.isfinite(v) for v in (strength, load_scale)) or not (
        .2 <= strength <= 3 and .2 <= load_scale <= 3
    ):
        raise ValueError("invalid structure parameters")
    frame = make_frame(kind)
    stages = collapse_sequence(frame, strength=strength, load_scale=load_scale, loss=loss)
    space = pm.Space()
    space.gravity = (0, 180 * load_scale)
    space.iterations = 80
    bodies, support_joints = [], {}
    for i, position in enumerate(frame.nodes):
        support = frame.supports.get(i, (False, False))
        mass = 1 + frame.loads[i][1] / 12
        body = pm.Body(mass, float("inf"))
        body.position = position
        space.add(body)
        if all(support):
            support_joints[i] = pm.PivotJoint(space.static_body, body, position)
            space.add(support_joints[i])
        elif support == (False, True):
            x, y = position
            support_joints[i] = pm.GrooveJoint(space.static_body, body, (x - 500, y), (x + 500, y), (0, 0))
            space.add(support_joints[i])
        shape = pm.Circle(body, 3)
        shape.filter = pm.ShapeFilter(categories=1, mask=2)
        space.add(shape)
        bodies.append(body)
    floor = 80 if kind == "bridge" else 30
    ground = pm.Segment(space.static_body, (-2000, floor), (2000, floor), 1)
    ground.filter = pm.ShapeFilter(categories=2, mask=1)
    space.add(ground)
    joints = []
    for member in frame.members:
        joint = pm.PinJoint(bodies[member.a], bodies[member.b], (0, 0), (0, 0))
        space.add(joint)
        joints.append(joint)
    schedule = [0] + [round(480 * (.4 + (i - 1) * min(.22, .9 / max(1, len(stages) - 1))))
                      for i in range(1, len(stages))]
    frames, stage = [], 0
    for tick in range(961):
        while stage + 1 < len(stages) and tick >= schedule[stage + 1]:
            stage += 1
            previous = set(stages[stage - 1]["removed"])
            for i in set(stages[stage]["removed"]) - previous:
                space.remove(joints[i])
            for i in set(stages[stage]["released"]) - set(stages[stage - 1]["released"]):
                space.remove(support_joints[i])
        if tick % 16 == 0:
            frames.append({"nodes": [[round(b.position.x, 2), round(b.position.y, 2)] for b in bodies],
                           "stage": stage})
        if tick < 960:
            space.step(1 / 480)
    return {"fps": 30, "frames": frames, "members": [(m.a, m.b, m.kind) for m in frame.members],
            "supports": list(frame.supports), "floor": floor,
            "stages": [{"removed": s["removed"], "released": s["released"], "ratios": [round(r, 3) for r in s["ratios"]],
                        "mechanism": s["mechanism"], "unsupported": s["unsupported"]} for s in stages],
            "params": {"kind": kind, "strength": strength, "load_scale": load_scale, "loss": loss}}
