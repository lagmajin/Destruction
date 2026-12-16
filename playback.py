"""Capture additional rigid bodies without changing primary event indices."""

import math


def pose(body):
    x, y = body.position
    return round(x, 2), round(y, 2), round(body.angle, 4)


def piece_pose(body, local):
    """Pose of a fragment frame, offset inside a welded body when merged."""
    if local is None:
        return pose(body)
    dx, dy, dangle = local
    c, s = math.cos(body.angle), math.sin(body.angle)
    return (
        round(body.position.x + c * dx - s * dy, 2),
        round(body.position.y + s * dx + c * dy, 2),
        round(body.angle + dangle, 4),
    )


class SecondaryTracks:
    def __init__(self, secondary):
        self.model = secondary
        self.tracks = []
        self.live = {}
        self.removed = {}
        self.seen = 0

    def update(self, tick, sample):
        model = self.model
        if not model:
            return
        new = model.splits[self.seen :] if len(model.splits) > self.seen else ()
        for collision in new:
            parent = collision["parent"]
            self.removed[parent] = tick
            self.live.pop(parent, None)
            for child in collision["children"]:
                piece = model.children[child - model.roots]
                track = {
                    "id": child,
                    "poly": [tuple(v) for v in piece.shape.get_vertices()],
                    "root": piece.root,
                    "birth": tick,
                    "poses": [],
                }
                self.tracks.append(track)
                self.live[child] = (piece, track)
        self.seen += len(new)
        if not sample and not new:
            return
        for piece, track in self.live.values():
            if not sample and track["birth"] != tick:
                continue
            rows = track["poses"]
            p = piece_pose(piece.shape.body, piece.local)
            if len(rows) > 1 and rows[-2][1:] == p == rows[-1][1:]:
                rows[-1] = (tick, *p)
            else:
                rows.append((tick, *p))

    def result(self):
        return {
            "landings": self.model.landings if self.model else [],
            "splits": self.model.splits if self.model else [],
            "children": self.tracks,
        }
