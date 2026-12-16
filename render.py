"""Headless movie export for the 2D fracture lab."""

import argparse
import subprocess

from PIL import Image, ImageDraw, ImageFont

from domino import Domino
from fracture import MATERIALS
from impact import Impact
from secondary import visible_fragments

PALETTE = {
    "glass": ((44, 171, 207), "#b2f6ff"),
    "wood": ((186, 112, 53), "#ffcf8c"),
    "concrete": ((141, 151, 166), "#e3e7f1"),
}


def font(size):
    return ImageFont.truetype("DejaVuSansMono.ttf", size)


def sphere():
    image = Image.new("RGBA", (98, 98))
    brush = ImageDraw.Draw(image)
    for i in range(49):
        brush.ellipse(
            (1 + i * 0.72, 1 + i * 0.55, 97 - i * 1.28, 97 - i * 1.45),
            (201 + min(54, i * 3), 47 + i * 3, 22 + i * 2),
        )
    return image


class Scene:
    def __init__(self, sim):
        self.sim = sim
        self.ball = sphere()
        self.color, self.edge = PALETTE[sim.material]
        self.base = Image.new("RGB", (1280, 720), "#0a1220")
        d = ImageDraw.Draw(self.base)
        for y in range(2, 642, 40):
            for x in range(0, 1280, 40):
                d.ellipse((x - 1, y - 1, x + 1, y + 1), "#223245")
        for x, y, r, b in sim.blocks:
            d.rectangle((x, y, r, b), "#1d2c40")
            d.rectangle((x, y, r, y + 3), "#546982")
            for i in range(x + 8, r, 16):
                d.line((i, y + 18, i + 8, y + 10), "#45566c", 3)
        self.local = [p.get_vertices() for p in sim.parts]

    def frame(self):
        sim = self.sim
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        for i, shape in enumerate(sim.parts):
            if i not in sim.detached:
                d.polygon(sim.panel.polys[i], self.color)
        for born, i, shape, _ in visible_fragments(sim):
            vertices = self.local[i] if i < len(self.local) else shape.get_vertices()
            pts = [tuple(shape.body.local_to_world(v)) for v in vertices]
            shade = (i * 17) % 53 - 25
            color = tuple(c + shade for c in self.color)
            age = sim.tick - born
            d.polygon(pts, color, "#071422")
            d.line(pts[:2], self.edge, 2)
            if age < 10:
                d.line(pts + [pts[0]], "#fff9e7", 2)
            if sim.material == "wood":
                a, b = max(
                    ((a, b) for a in pts for b in pts),
                    key=lambda pair: sum((v - w) ** 2 for v, w in zip(*pair)),
                )
                d.line((a, b), "#92502c", 1)
        if not sim.broken:
            d.rectangle((224, 306, 1056, 374), outline=self.edge, width=3)
        for start, end, a, b, i, j in sim.cracks:
            if sim.tick <= start or i in sim.detached or j in sim.detached:
                continue
            fraction = min(1, (sim.tick - start) / (end - start))
            tip = tuple(u + (v - u) * fraction for u, v in zip(a, b))
            d.line((a, tip), "#08182c", 3)
            d.line((a, tip), self.edge, 1)
        if isinstance(sim, Domino):
            w, h = sim.size
            corners = [
                (-w / 2, -h / 2),
                (w / 2, -h / 2),
                (w / 2, h / 2),
                (-w / 2, h / 2),
            ]
            for i, tile in enumerate(sim.tiles):
                d.polygon(
                    [tuple(tile.local_to_world(c)) for c in corners],
                    "#bdff72" if i % 2 == 0 else "#e8f6d7",
                    "#28404b",
                )
                d.line(
                    [tuple(tile.local_to_world((x, -26))) for x in (-w / 2, w / 2)],
                    "#23746b",
                    4,
                )
        x, y = sim.ball.position
        img.paste(self.ball, (round(x) - 49, round(y) - 49), self.ball)
        sim.surface.paint(d, sim, x, y)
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
            frame = Image.new("RGB", size, "#0a1220")
            d = ImageDraw.Draw(frame)
            for row, scene in enumerate(scenes):
                sim = scene.sim
                img = scene.frame()
                top = row * 360
                if multi:
                    frame.paste(
                        img.crop((100, 18, 1180, 678)).resize(
                            (576, 352), Image.Resampling.LANCZOS
                        ),
                        (350, top + 4),
                    )
                    d.line((40, top, 1240, top), "#304258")
                else:
                    frame.paste(img)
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
                    fill="#bdff72" if domino else scene.edge,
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
    args = parser.parse_args()
    if args.domino:
        if args.compare:
            parser.error("choose either domino or compare")
        movie(args.out, [Scene(Domino())])
        raise SystemExit(0)
    runs = [(args.material, args.mass)]
    if args.compare == "mass":
        runs = [(args.material, m) for m in (12, 18, 36)]
    elif args.compare == "material":
        runs = [(m, args.mass) for m in MATERIALS]
    movie(
        args.out,
        [Scene(Impact(args.seed, material=m, mass=w, x=args.x)) for m, w in runs],
    )
