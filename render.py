"""Headless movie export for the 2D fracture lab."""

import argparse
import math
import random
import subprocess

from PIL import Image, ImageColor, ImageDraw, ImageFont

from domino import Domino
from fracture import MATERIALS
from impact import HZ, Impact
from secondary import visible_fragments

from palette import (
    BACKGROUND,
    BALL,
    BALL_RINGS,
    DOMINO,
    EFFECTS,
    FLASH,
    MATERIALS,
    RIMS,
    SPARK_ACCENTS,
    SPARK_BASES,
    ball_color,
    ball_rim_rgb,
)

RIM_RGB = {name: ImageColor.getrgb(value) for name, value in RIMS.items()}

PALETTE = {
    name: (ImageColor.getrgb(fill), edge)
    for name, (_, fill, edge) in MATERIALS.items()
}
INK = ImageColor.getrgb(BACKGROUND)
MATERIAL_SPARK = SPARK_BASES
# Ring colours share the same edge values as the fragment rims.
MATERIAL_EDGE = {name: edge for name, (_, _, edge) in MATERIALS.items()}


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def hsl(h, s, l):
    """HSL to RGB, matching the browser's hue-200-to-40 stress ramp."""
    h %= 360
    s, l = s / 100, l / 100
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs(h / 60 % 2 - 1))
    m = l - c / 2
    sector = int(h // 60) % 6
    r, g, b = (
        (c, x, 0),
        (x, c, 0),
        (0, c, x),
        (0, x, c),
        (x, 0, c),
        (c, 0, x),
    )[sector]
    return tuple(round((v + m) * 255) for v in (r, g, b))


def font(size):
    # Linux keeps DejaVu installed; Windows ships Consolas.
    for path in ("DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def sphere():
    image = Image.new("RGBA", (98, 98))
    brush = ImageDraw.Draw(image)
    for i in range(BALL_RINGS):
        brush.ellipse(
            (1 + i * 0.72, 1 + i * 0.55, 97 - i * 1.28, 97 - i * 1.45),
            ball_color(1 - i / (BALL_RINGS - 1)),
        )
    return image


def farthest_pair(pts):
    """The two points furthest apart, used by comparison movies."""
    return max(((a, b) for i, a in enumerate(pts) for b in pts[i + 1:]),
               key=lambda pair: sum((x - y) ** 2 for x, y in zip(*pair)), default=None)


def grain_line(pts, angle):
    """Intersect a line through the convex fragment with its boundary."""
    cx, cy = (sum(p[k] for p in pts) / len(pts) for k in (0, 1))
    dx, dy = math.cos(angle), math.sin(angle)
    hits = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        denominator = dx * ey - dy * ex
        if abs(denominator) < 1e-9:
            continue
        qx, qy = a[0] - cx, a[1] - cy
        u = (qx * dy - qy * dx) / denominator
        if -1e-9 <= u <= 1 + 1e-9:
            hits.append((qx * ey - qy * ex) / denominator)
    if len(hits) < 2:
        return None
    return tuple((cx + t * dx, cy + t * dy) for t in (min(hits), max(hits)))


def ball_rim(d, x, y, radius, width=3):
    """Warm crescent on the ball's upper-left edge."""
    d.arc(
        (x - radius, y - radius, x + radius, y + radius),
        185,
        265,
        fill=mix(INK, ball_rim_rgb(), 0.55),
        width=width,
    )


class Scene:
    def __init__(self, sim, ss=1, snapshot=None):
        # ss>1 renders at supersampled size for antialiased edges; callers
        # downscale with LANCZOS. The default keeps the 1280x720 contract.
        if ss < 1:
            raise ValueError("supersampling factor must be positive")
        self.sim = sim
        self.ss = ss
        # None shows the max-arrival history; an index picks one hit's field.
        self.snapshot = snapshot
        self.ball = sphere()
        self.ball_img = (
            self.ball
            if ss == 1
            else self.ball.resize((98 * ss, 98 * ss), Image.Resampling.LANCZOS)
        )
        self.color, self.edge = PALETTE[sim.material]
        self.edge_rgb = ImageColor.getrgb(self.edge)
        self.base = Image.new("RGB", (1280 * ss, 720 * ss), BACKGROUND)
        d = ImageDraw.Draw(self.base)
        for y in range(2, 642, 40):
            for x in range(0, 1280, 40):
                d.ellipse(((x - 1) * ss, (y - 1) * ss, (x + 1) * ss, (y + 1) * ss), "#223245")
        for x, y, r, b in sim.blocks:
            d.rectangle((x * ss, y * ss, r * ss, b * ss), "#1d2c40")
            d.rectangle((x * ss, y * ss, r * ss, (y + 3) * ss), "#546982")
            for i in range((x + 8) * ss, r * ss, 16 * ss):
                d.line(
                    (i, (y + 18) * ss, i + 8 * ss, (y + 10) * ss),
                    "#45566c",
                    max(1, round(3 * ss)),
                )
        self.local = [p.get_vertices() for p in sim.parts]
        self._tile_state = None

    def _split_material(self, split):
        child = split["children"][0]
        offset = child - self.sim.secondary.roots
        if 0 <= offset < len(self.sim.secondary.children):
            return self.sim.secondary.children[offset].material
        return self.sim.material

    def _separation_dust(self, d, s):
        """Puffs at wave releases and secondary splits, tinted by material."""
        sim = self.sim
        for t, i, cause in sim.events:
            if cause == "wave":
                self._puff(d, sim.parts[i].body.position, sim.material, sim.tick - t, i, s)
        if not sim.secondary:
            return
        for split in sim.secondary.splits:
            self._puff(
                d,
                split["point"],
                self._split_material(split),
                sim.tick - split["tick"],
                split["children"][0],
                s,
            )

    def _sparks(self, d, s):
        """Short material-tinted streaks at fast fragment contacts."""
        sim = self.sim
        if not sim.secondary:
            return
        for split in sim.secondary.splits:
            age = sim.tick - split["tick"]
            if 0 <= age < 9 and split["speed"] >= 450:
                self._spark(
                    d, split["point"], self._split_material(split), age,
                    split["children"][0], s,
                )
        for t, ident, _, point, speed, material in sim.secondary.landings:
            age = sim.tick - t
            if 0 <= age < 9 and speed >= 900:
                self._spark(d, point, material, age, ident, s)

    @staticmethod
    def _spark(d, point, material, age, ident, s):
        rng = random.Random(ident * 977 + 31)
        base = MATERIAL_SPARK.get(material, MATERIAL_SPARK["concrete"])
        fade = 1 - age / 9
        for k in range(5):
            accent = SPARK_ACCENTS[k % 4]
            colour = mix(base, accent, 0.35)
            angle = rng.uniform(0, 2 * math.pi)
            inner = 2 + age * 2.4
            outer = inner + rng.uniform(3, 9)
            d.line(
                (
                    point[0] * s + math.cos(angle) * inner * s,
                    point[1] * s + math.sin(angle) * inner * s,
                    point[0] * s + math.cos(angle) * outer * s,
                    point[1] * s + math.sin(angle) * outer * s,
                ),
                mix(INK, colour, fade),
                max(1, round(s)),
            )

    @staticmethod
    def _puff(d, point, material, age, ident, s):
        if not 0 <= age < 22:
            return
        rng = random.Random(ident * 131 + 17)
        k = age / 22
        fade = (1 - k) * 0.75
        if material == "wood":
            colour = mix(INK, (196, 132, 74), fade)
            for _ in range(6):
                angle = rng.uniform(0, 2 * math.pi)
                dist = rng.uniform(1.5, 4.0) * age
                px = point[0] + math.cos(angle) * dist
                py = point[1] + math.sin(angle) * dist
                dx, dy = math.cos(angle) * 3, math.sin(angle) * 3
                d.line(
                    (px * s, py * s, (px + dx) * s, (py + dy) * s),
                    colour,
                    max(1, round(s)),
                )
            return
        if material == "glass":
            colour, base = (214, 250, 255), 1.6
        else:
            colour, base = (188, 186, 178), 2.4
        for _ in range(7):
            angle = rng.uniform(0, 2 * math.pi)
            dist = rng.uniform(1.0, 3.2) * age
            px = point[0] + math.cos(angle) * dist
            py = point[1] + math.sin(angle) * dist
            radius = base * (1 - k * 0.5) * s
            d.ellipse(
                (px * s - radius, py * s - radius, px * s + radius, py * s + radius),
                fill=mix(INK, colour, fade),
            )

    @staticmethod
    def _stress_legend(d, s):
        """Small weak-to-strong ramp above the panel, matching the browser."""
        x, y, width, height = 892, 282, 120, 8
        for k in range(width):
            heat = k / (width - 1)
            d.line(
                ((x + k) * s, y * s, (x + k) * s, (y + height) * s),
                fill=hsl(200 - 160 * heat, 90, 56 + 18 * heat),
            )
        small = font(max(1, round(12 * s)))
        d.text(
            (x * s - 6 * s, (y + height / 2) * s),
            "WEAK",
            font=small,
            fill="#8ca6c0",
            anchor="rm",
        )
        d.text(
            ((x + width) * s + 6 * s, (y + height / 2) * s),
            "STRONG",
            font=small,
            fill="#8ca6c0",
            anchor="lm",
        )

    @staticmethod
    def _impact_sparks(d, x, y, material, age, ident, s):
        """Material-tinted sparks at the ball's hit and rebounds."""
        base = MATERIAL_SPARK.get(material, MATERIAL_SPARK["concrete"])
        rng = random.Random(ident * 977 + 31)
        fade = 1 - age / 10
        for k in range(5):
            accent = SPARK_ACCENTS[k % 4]
            colour = mix(base, accent, 0.35)
            angle = rng.uniform(0, 2 * math.pi)
            inner = 4 + age * 2.4
            outer = inner + 5 + 6 * fade
            d.line(
                (
                    (x + math.cos(angle) * inner) * s,
                    (y + math.sin(angle) * inner) * s,
                    (x + math.cos(angle) * outer) * s,
                    (y + math.sin(angle) * outer) * s,
                ),
                mix(INK, colour, fade),
                max(1, round(s)),
            )

    @staticmethod
    def _impact_dust(d, x, y, material, age, ident, s):
        """Material-tinted dust drifting out from a ball contact."""
        base = MATERIAL_SPARK.get(material, MATERIAL_SPARK["concrete"])
        rng = random.Random(ident * 977 + 53)
        fade = 1 - age / 20
        for _ in range(6):
            angle = rng.uniform(0, 2 * math.pi)
            dist = (1.5 + rng.uniform(0, 2)) * age
            px = x + math.cos(angle) * dist
            py = y + math.sin(angle) * dist - age * 0.3
            radius = (1.2 + rng.uniform(0, 1.5)) * (1 + age / 25) * s
            d.ellipse(
                (px * s - radius, py * s - radius, px * s + radius, py * s + radius),
                fill=mix(INK, base, fade * 0.45),
            )

    @staticmethod
    def _domino_contact(d, s, tile, heat, i, tick):
        """Sparks at a turning tile's top edge and dust at its base."""
        rng = random.Random(i * 131 + tick // 5)
        tip = tile.local_to_world((0, -44))
        for _ in range(4):
            angle = rng.uniform(0, 2 * math.pi)
            inner = 3.0
            outer = inner + 4 + 7 * heat
            d.line(
                (
                    (tip.x + math.cos(angle) * inner) * s,
                    (tip.y + math.sin(angle) * inner) * s,
                    (tip.x + math.cos(angle) * outer) * s,
                    (tip.y + math.sin(angle) * outer) * s,
                ),
                mix(INK, ImageColor.getrgb(DOMINO["spark"]), heat),
                max(1, round(s)),
            )
        base = tile.local_to_world((0, 44))
        for _ in range(3):
            px = base.x + rng.uniform(-7, 7)
            py = base.y - rng.uniform(0, 4)
            radius = (1.5 + rng.uniform(0, 2)) * s
            d.ellipse(
                (px * s - radius, py * s - radius, px * s + radius, py * s + radius),
                fill=mix(INK, (196, 188, 170), 0.3 * heat),
            )

    def frame(self):
        sim = self.sim
        s = self.ss
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        arrival = getattr(sim, "arrival", {})
        if self.snapshot is not None:
            fields = getattr(sim, "fields", [])
            if not 0 <= self.snapshot < len(fields):
                raise ValueError("snapshot index outside the recorded fields")
            arrival = fields[self.snapshot]["amps"]
        peak = max(arrival.values(), default=0.0)
        # Children of a secondary split flash with their split's ratio.
        split_flash = {}
        if sim.secondary and sim.secondary.splits:
            peak_ratio = max(sp["ratio"] for sp in sim.secondary.splits)
            for split in sim.secondary.splits:
                for child in split["children"]:
                    split_flash[child] = split["ratio"] / peak_ratio
        for i, shape in enumerate(sim.parts):
            if i not in sim.detached:
                heat = min(1.0, arrival.get(i, 0.0) / peak) if peak else 0.0
                colour = (
                    mix(self.color, hsl(200 - 160 * heat, 90, 56 + 18 * heat), 0.3 * heat)
                    if heat
                    else self.color
                )
                # A quiet version of the fragment rim for the intact panel.
                rim = {
                    "wood": mix(colour, RIM_RGB["wood"], 0.6),
                    "concrete": mix(colour, RIM_RGB["concrete"], 0.5),
                }.get(sim.material, mix(colour, RIM_RGB["glass"], 0.5))
                d.polygon(
                    [(v[0] * s, v[1] * s) for v in sim.panel.polys[i]],
                    colour,
                    outline=rim,
                    width=max(1, round(s)),
                )
        if peak:
            self._stress_legend(d, s)
        for born, i, shape, _ in visible_fragments(sim):
            vertices = self.local[i] if i < len(self.local) else shape.get_vertices()
            pts = [
                (p[0] * s, p[1] * s)
                for p in (tuple(shape.body.local_to_world(v)) for v in vertices)
            ]
            shade = (i * 17) % 53 - 25
            color = tuple(c + shade for c in self.color)
            generation = 0
            root = i
            material = sim.material
            if sim.secondary:
                piece = sim.secondary.live.get(shape)
                if piece:
                    generation = piece.generation
                    root = piece.root
                    material = piece.material
            age = sim.tick - born
            velocity = shape.body.velocity
            # Later generations and fast shards catch the light.
            heat = min(1.0, velocity.length / 900)
            lift = 0.18 * heat + (
                0.10 if generation > 1 else 0.05 if generation else 0
            )
            color = mix(color, (235, 245, 255), lift)
            if material == "glass":
                # Translucent glass blends toward the background in RGB.
                color = mix(INK, color, 0.78 - 0.05 * min(generation, 2))
            # Detached fragments keep the stress tint of their root cell.
            stress = min(1.0, arrival.get(root, 0.0) / peak) if peak else 0.0
            if stress:
                color = mix(
                    color, hsl(200 - 160 * stress, 90, 56 + 18 * stress), 0.3 * stress
                )
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            if material == "concrete":
                # Pits inside the shard: centroid-to-vertex points stay inside.
                rng = random.Random(i * 53 + 7)
                for k in range(3):
                    v = pts[(k * 5 + 2) % len(pts)]
                    t = 0.32 + rng.uniform(0, 0.3)
                    px = cx + (v[0] - cx) * t
                    py = cy + (v[1] - cy) * t
                    r = (0.7 + rng.uniform(0, 0.8)) * s
                    d.ellipse(
                        (px - r, py - r, px + r, py + r),
                        fill=mix(
                            INK,
                            (228, 232, 238) if k % 2 else (125, 135, 148),
                            0.35,
                        ),
                    )
            elif material == "glass":
                # Inner reflection along the first edge, inset toward the centre.
                a, b = pts[0], pts[1]
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                dx, dy = cx - mx, cy - my
                length = math.hypot(dx, dy) or 1
                ox, oy = dx / length * 2.2 * s, dy / length * 2.2 * s
                d.line(
                    (a[0] + ox, a[1] + oy, b[0] + ox, b[1] + oy),
                    mix(INK, RIM_RGB["glass"], 0.5),
                    max(1, round(s)),
                )
            # A newly separated cell flashes with the amplitude that broke it;
            # split children use the ratio of their split.
            strength = min(1.0, arrival.get(i, 0.0) / peak) if peak else 0.0
            strength = max(strength, split_flash.get(i, 0.0))
            flash = max(0.0, 1 - age / 12) * strength
            if flash:
                color = mix(color, (255, 255, 255), 0.45 * flash)
            if velocity.length > 60:
                # Short tapered afterimage behind fast shards, fading to ink.
                head = shape.body.position
                tail = head - velocity * 0.03
                for t, width in ((0.0, 3), (0.4, 2), (0.75, 1)):
                    a = tail + (head - tail) * t
                    b = tail + (head - tail) * (t + 0.3)
                    d.line(
                        (a.x * s, a.y * s, b.x * s, b.y * s),
                        mix(INK, color, 0.25 + 0.3 * t),
                        width * s,
                    )
            # Offset highlight leaves a lit bevel on the upper-left edge.
            d.polygon(
                [(p[0] - 1.2 * s, p[1] - 1.2 * s) for p in pts],
                mix(color, (255, 255, 255), 0.3),
            )
            if s == 1:
                d.polygon(pts, color, EFFECTS["outline"])
            else:
                # Wide polygon outlines take a slow path in Pillow; a closed
                # line is equivalent here and much faster when supersampled.
                d.polygon(pts, color)
                d.line(pts + [pts[0]], EFFECTS["outline"], s)
            # Each material gets its own rim: glass a bright thin edge, wood a
            # dark warm outline, concrete a pale grey one.
            if material == "wood":
                d.line(
                    pts + [pts[0]],
                    RIMS["wood"],
                    max(1, round((1.6 - 0.3 * heat + 2 * flash) * s)),
                )
                d.line(
                    pts[:2],
                    mix(self.edge_rgb, (255, 214, 150), 0.2),
                    max(1, round(s)),
                )
                grain = grain_line(pts, shape.body.angle + sim.panel.grain_angle)
                if grain:
                    d.line(grain, RIMS["grain"], max(1, round(s)))
            elif material == "concrete":
                d.line(
                    pts + [pts[0]],
                    mix(RIM_RGB["concrete"], (255, 255, 255), 0.2 * heat),
                    max(1, round((1.8 - 0.3 * heat + 2 * flash) * s)),
                )
            else:
                d.line(
                    pts[:2],
                    mix(RIM_RGB["glass"], (255, 255, 255), 0.3 * heat),
                    max(1, round((1.2 - 0.3 * heat + 2 * flash) * s)),
                )
                d.line(
                    pts + [pts[0]],
                    mix(INK, RIM_RGB["glass"], 0.45),
                    max(1, round(s)),
                )
            if age < 10:
                d.line(
                    pts + [pts[0]], EFFECTS["birth_flash"], max(1, round((1 + 2 * flash) * s))
                )
            if sim.material == "wood":
                a, b = max(
                    ((a, b) for a in pts for b in pts),
                    key=lambda pair: sum((v - w) ** 2 for v, w in zip(*pair)),
                )
                d.line((a, b), RIMS["grain"], s)
        if not sim.broken:
            d.rectangle(
                (224 * s, 306 * s, 1056 * s, 374 * s), outline=self.edge, width=3 * s
            )
        for start, end, a, b, i, j in sim.cracks:
            if sim.tick <= start or i in sim.detached or j in sim.detached:
                continue
            fraction = min(1, (sim.tick - start) / (end - start))
            tip = tuple(u + (v - u) * fraction for u, v in zip(a, b))
            line = ((a[0] * s, a[1] * s), (tip[0] * s, tip[1] * s))
            # Soft halo, dark core, bright opening, then the advancing tip.
            d.line(line, mix(INK, self.edge_rgb, 0.3), 5 * s)
            d.line(line, EFFECTS["crack_core"], 3 * s)
            d.line(line, self.edge, s)
            if fraction < 1:
                d.ellipse(
                    (
                        tip[0] * s - 2 * s,
                        tip[1] * s - 2 * s,
                        tip[0] * s + 2 * s,
                        tip[1] * s + 2 * s,
                    ),
                    fill=RIMS["glass"],
                )
        flashes = [
            (h["tick"], sim.origin[0], 306, FLASH["hit"], True, False)
            for h in sim.hits
        ]
        flashes += [
            (r["tick"], r["x"], r["y"], FLASH["return"], True, False)
            for r in sim.returns
        ]
        if sim.secondary:
            flashes += [
                (
                    split["tick"],
                    split["point"][0],
                    split["point"][1],
                    MATERIAL_EDGE.get(
                        self._split_material(split), MATERIALS["glass"][2]
                    ),
                    False,
                    split["kind"] == "floor",
                )
                for split in sim.secondary.splits
            ]
        for t, x, y, color, spark, dashed in flashes:
            age = sim.tick - t
            if not 0 <= age < 28:
                continue
            k = age / 28
            radius = (8 + age * 4.2) * s
            box = (x * s - radius, y * s - radius, x * s + radius, y * s + radius)
            shade = mix(INK, ImageColor.getrgb(color), 1 - k)
            width = max(1, round((2.2 - k * 1.5) * s))
            if dashed:
                # Floor contacts keep the browser's dashed ring.
                for start in range(0, 360, 60):
                    d.arc(
                        box,
                        start + age * 2,
                        start + 32 + age * 2,
                        fill=shade,
                        width=width,
                    )
            else:
                d.ellipse(box, outline=shade, width=width)
            if age < 6:
                core = 3.5 * s
                d.ellipse(
                    (x * s - core, y * s - core, x * s + core, y * s + core),
                    fill=mix(INK, (255, 244, 216), 1 - age / 6),
                )
            if age < 9:
                burst = mix(INK, ImageColor.getrgb(color), (1 - age / 9) * 0.55)
                for r in range(6):
                    angle = r * math.pi / 3 + 0.3
                    inner = 6 + age * 2.2
                    outer = inner + 7 + age * 1.6
                    d.line(
                        (
                            x * s + math.cos(angle) * inner * s,
                            y * s + math.sin(angle) * inner * s,
                            x * s + math.cos(angle) * outer * s,
                            y * s + math.sin(angle) * outer * s,
                        ),
                        burst,
                        s,
                    )
            if spark and age < 10:
                self._impact_sparks(d, x, y, sim.material, age, t, s)
            if spark and age < 20:
                self._impact_dust(d, x, y, sim.material, age, t, s)
        if sim.secondary:
            # Fast floor contacts raise a short-lived puff whose look follows
            # the material: glass glints, wood splinters, concrete powder.
            for t, ident, _, point, _, material in sim.secondary.landings:
                age = sim.tick - t
                if not 0 <= age < 24:
                    continue
                k = age / 24
                rng = random.Random(t * 31 + ident)
                fade = (1 - k) * 0.7
                if material == "wood":
                    for _ in range(7):
                        px = point[0] + rng.uniform(-16, 16) * (0.4 + k)
                        py = point[1] - rng.uniform(2, 16) * (0.4 + k)
                        dx = rng.uniform(-5, 5) * (1 + k)
                        dy = rng.uniform(-4, 4) * (1 + k)
                        d.line(
                            (px * s, py * s, (px + dx) * s, (py + dy) * s),
                            mix(INK, (196, 132, 74), fade),
                            max(1, round(s)),
                        )
                    continue
                if material == "glass":
                    colour, count, scale = (214, 250, 255), 9, 0.75
                else:
                    colour, count, scale = (188, 186, 178), 7, 1.35
                for _ in range(count):
                    px = point[0] + rng.uniform(-18, 18) * (0.4 + k)
                    py = point[1] - rng.uniform(2, 18) * (0.4 + k)
                    radius = (1.4 + rng.uniform(0, 2)) * scale * (1 + 1.5 * k) * s
                    d.ellipse(
                        (px * s - radius, py * s - radius, px * s + radius, py * s + radius),
                        fill=mix(INK, colour, fade),
                    )
        self._separation_dust(d, s)
        self._sparks(d, s)
        if isinstance(sim, Domino):
            w, h = sim.size
            corners = [
                (-w / 2, -h / 2),
                (w / 2, -h / 2),
                (w / 2, h / 2),
                (-w / 2, h / 2),
            ]
            previous = self._tile_state
            angles_now = [t.angle for t in sim.tiles]
            for i, tile in enumerate(sim.tiles):
                tile_pts = [
                    (p[0] * s, p[1] * s)
                    for p in (tuple(tile.local_to_world(c)) for c in corners)
                ]
                tile_fill = DOMINO["dark"] if i % 2 else DOMINO["light"]
                velocity = tile.velocity
                if velocity.length > 40:
                    # Tapered afterimage behind the falling tile.
                    head = tile.position
                    tail = head - velocity * 0.06
                    fill_rgb = ImageColor.getrgb(tile_fill)
                    for t, width in ((0.0, 5), (0.4, 3), (0.75, 2)):
                        a = tail + (head - tail) * t
                        b = tail + (head - tail) * (t + 0.3)
                        d.line(
                            (a.x * s, a.y * s, b.x * s, b.y * s),
                            mix(INK, fill_rgb, 0.25 + 0.3 * t),
                            width * s,
                        )
                tile_rim = MATERIAL_EDGE.get(sim.material, MATERIALS["glass"][2])
                # Offset highlight leaves a lit bevel on the upper-left edge.
                d.polygon(
                    [(px - 1.2 * s, py - 1.2 * s) for px, py in tile_pts],
                    mix(ImageColor.getrgb(tile_fill), (255, 255, 255), 0.3),
                )
                if s == 1:
                    d.polygon(tile_pts, tile_fill, tile_rim)
                else:
                    d.polygon(tile_pts, tile_fill)
                    d.line(tile_pts + [tile_pts[0]], tile_rim, s)
                d.line(
                    [
                        (p[0] * s, p[1] * s)
                        for p in (
                            tuple(tile.local_to_world((x, -26))) for x in (-w / 2, w / 2)
                        )
                    ],
                    DOMINO["stripe"],
                    4 * s,
                )
                if previous is None or previous[0] >= sim.tick:
                    continue
                # A tile that turned since the last output frame is in
                # contact: sparks at the top edge, dust at the base.
                span = abs(angles_now[i] - previous[1][i])
                spin = span / ((sim.tick - previous[0]) / HZ)
                if spin <= 0.5:
                    continue
                self._domino_contact(d, s, tile, min(1.0, spin / 3), i, sim.tick)
            self._tile_state = (sim.tick, angles_now)
        x, y = sim.ball.position
        # Faint afterimages behind the ball, fading with age and radius.
        for k in (3, 2, 1):
            ghost = sim.ball.position - sim.ball.velocity * (0.012 * k)
            radius = 48 - k * 7
            d.ellipse(
                (
                    (ghost.x - radius) * s,
                    (ghost.y - radius) * s,
                    (ghost.x + radius) * s,
                    (ghost.y + radius) * s,
                ),
                fill=mix(INK, BALL["ghost"], 0.22 / k),
            )
        img.paste(self.ball_img, (round(x) * s - 49 * s, round(y) * s - 49 * s), self.ball_img)
        ball_rim(d, round(x) * s, round(y) * s, 44 * s, max(1, round(3 * s)))
        sim.surface.paint(d, sim, x * s, y * s, scale=s)
        return img


def movie(path, scenes):
    multi = len(scenes) > 1
    size = (1280, 1080 if multi else 720)
    small, large = font(19), font(29)
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{size[0]}x{size[1]}",
        "-r",
        "60",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        path,
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        domino = isinstance(scenes[0].sim, Domino)
        steps = [8] * 28 + [1] * 192 + [4] * 72 + [8] * 108
        if domino:
            steps = [8] * 152 + [1] * 168 + [4] * 72 + [8] * 90
        for step in steps:
            frame = Image.new("RGB", size, BACKGROUND)
            d = ImageDraw.Draw(frame)
            for row, scene in enumerate(scenes):
                sim = scene.sim
                img = scene.frame()
                top = row * 360
                if multi:
                    ss = scene.ss
                    frame.paste(
                        img.crop((100 * ss, 18 * ss, 1180 * ss, 678 * ss)).resize(
                            (576, 352), Image.Resampling.LANCZOS
                        ),
                        (350, top + 4),
                    )
                    d.line((40, top, 1240, top), "#304258")
                else:
                    frame.paste(
                        img
                        if scene.ss == 1
                        else img.resize((1280, 720), Image.Resampling.LANCZOS)
                    )
                y = top + 130 if multi else 42
                label_x = 802 if domino else 48
                label = (
                    f"DOMINO   {sim.toppled():02d}/10"
                    if domino
                    else sim.material.upper()
                )
                d.text(
                    (label_x, y),
                    label,
                    font=large,
                    fill=DOMINO["dark"] if domino else scene.edge,
                )
                d.text(
                    (label_x, y + 44),
                    f"MASS  {sim.ball.mass:3.0f}",
                    font=small,
                    fill="#bdcce0",
                )
                d.text(
                    (1230, y),
                    f"{len(sim.detached):03d} / {len(sim.parts)}",
                    anchor="ra",
                    font=large,
                    fill=scene.edge,
                )
                d.text(
                    (1230, y + 44), "RELEASED", anchor="ra", font=small, fill="#bdcce0"
                )
                for _ in range(step):
                    sim.step()
            d.text(
                (48, size[1] - 50), "DESTRUCTION    /    02", font=small, fill="#8ca6c0"
            )
            d.text(
                (1230, size[1] - 50),
                f"{step / 8:g}x",
                font=small,
                anchor="ra",
                fill="#ff975c",
            )
            proc.stdin.write(frame.tobytes())
    if proc.returncode:
        raise SystemExit(proc.returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", choices=["mass", "material"])
    parser.add_argument("--material", choices=MATERIALS, default="glass")
    parser.add_argument("--mass", type=float, default=36)
    parser.add_argument("--x", type=float, default=640)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", default="impact-v2.mp4")
    parser.add_argument(
        "--domino", action="store_true", help="fixed glass domino scene"
    )
    parser.add_argument(
        "--ss",
        type=int,
        default=2,
        help="supersampling factor for antialiased movie frames (default 2)",
    )
    parser.add_argument(
        "--snapshot",
        type=int,
        help="show one recorded hit field instead of the max-arrival history",
    )
    args = parser.parse_args()
    if args.ss < 1:
        parser.error("--ss must be positive")
    if args.domino:
        if args.compare or args.snapshot is not None:
            parser.error("choose either domino or compare, without snapshot")
        movie(args.out, [Scene(Domino(), ss=args.ss)])
        raise SystemExit(0)
    runs = [(args.material, args.mass)]
    if args.compare == "mass":
        runs = [(args.material, m) for m in (12, 18, 36)]
    elif args.compare == "material":
        runs = [(m, args.mass) for m in MATERIALS]
    movie(
        args.out,
        [
            Scene(
                Impact(args.seed, material=m, mass=w, x=args.x),
                ss=args.ss,
                snapshot=args.snapshot,
            )
            for m, w in runs
        ],
    )
