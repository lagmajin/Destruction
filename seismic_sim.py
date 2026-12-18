"""Kinematic shake-table base excitation of rigid blocks (Pymunk).

A horizontal kinematic table oscillates beneath a row of tall free blocks.
Table friction transmits the motion; block inertia produces inter-story shear,
rocking and toppling. This is the rigid-contact alternative to the hand-rolled
lattice boundary loader: Pymunk's solver supplies stable friction, contacts
and kinematic-body velocity integration. Normalized VFX experiment, not a
code-based seismic design or site-motion prediction.
"""

import math

import pymunk as pm

from impact import HZ

FLOOR_Y = 580.0
DT = 1.0 / HZ
GRAVITY = 1250.0
BLOCK_W, BLOCK_H, MASS = 16.0, 80.0, 8.0
GAP = 30.0
N_BLOCKS = 8
TICKS = 720
SAMPLE = 16
TABLE_HALF_H = 20.0
TABLE_FRICTION = 0.9
BLOCK_FRICTION = 0.8
ELASTICITY = 0.08
CHAR_FREQ = 1.2
AMP_SCALE = 9.0
TIP_ANGLE = math.pi / 4


def seismic_playback(*, amplitude=.9, freq=CHAR_FREQ, seed=7):
    if not (.2 <= amplitude <= 2.5 and .5 <= freq <= 3 and type(seed) is int
            and 0 <= seed <= 9999):
        raise ValueError("invalid seismic parameters")
    A = amplitude * AMP_SCALE
    f = float(freq)

    space = pm.Space()
    space.iterations = 24
    space.gravity = (0, GRAVITY)

    table_body = pm.Body(body_type=pm.Body.KINEMATIC)
    table_body.position = (640, FLOOR_Y)
    table = pm.Poly.create_box(table_body, (1280, 40))
    table.friction = TABLE_FRICTION
    table.elasticity = ELASTICITY
    space.add(table_body, table)

    x0 = 640 - (N_BLOCKS - 1) * GAP / 2
    cy = FLOOR_Y - TABLE_HALF_H - BLOCK_H / 2
    blocks = []
    for i in range(N_BLOCKS):
        body = pm.Body(MASS, pm.moment_for_box(MASS, (BLOCK_W, BLOCK_H)))
        body.position = (x0 + i * GAP, cy)
        shape = pm.Poly.create_box(body, (BLOCK_W, BLOCK_H), radius=.4)
        shape.friction = BLOCK_FRICTION
        shape.elasticity = ELASTICITY
        space.add(body, shape)
        blocks.append(body)

    omega = 2 * math.pi * f
    fallen = set()
    frames = []

    for tick in range(TICKS):
        t = tick * DT
        phase = omega * t
        ug = A * math.sin(phase)
        vg = A * omega * math.cos(phase)
        ag = A * omega * omega * math.sin(phase)
        table_body.velocity = (vg, 0.0)
        table_body.angular_velocity = 0.0

        space.step(DT)

        for i, b in enumerate(blocks):
            if i in fallen:
                continue
            if (abs(b.angle) > TIP_ANGLE or b.position.y > FLOOR_Y + 30
                    or abs(b.position.x - 640) > 720):
                fallen.add(i)

        if tick % SAMPLE == 0:
            frames.append({
                "positions": [[round(b.position.x, 3), round(b.position.y, 3)] for b in blocks],
                "broken": sorted(fallen),
                "boxes": [[round(b.position.x, 3), round(b.position.y, 3), round(b.angle, 4)]
                          for b in blocks],
                "table": [round(ug, 3), round(ag, 1), round(A, 2)],
            })

    return {
        "mode": "seismic",
        "fps": HZ / SAMPLE,
        "frames": frames,
        "bonds": [],
        "rest": [[x0 + i * GAP, cy] for i in range(N_BLOCKS)],
        "blocks": {"w": BLOCK_W, "h": BLOCK_H, "tableY": FLOOR_Y,
                   "tableHalfH": TABLE_HALF_H, "x0": x0, "gap": GAP, "n": N_BLOCKS},
        "params": {"amplitude": amplitude, "freq": freq, "seed": seed},
    }
