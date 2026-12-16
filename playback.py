"""Capture additional rigid bodies without changing primary event indices."""


def pose(body):
    x, y = body.position
    return round(x, 2), round(y, 2), round(body.angle, 4)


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
                self.live[child] = (piece.shape.body, track)
        self.seen += len(new)
        if not sample and not new:
            return
        for body, track in self.live.values():
            if not sample and track["birth"] != tick:
                continue
            rows = track["poses"]
            p = pose(body)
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
