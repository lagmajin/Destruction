"""Compare two stacked panels experiments side by side."""

import subprocess

from PIL import Image, ImageColor, ImageDraw, ImageFont

from cascade import HZ, Cascade
from palette import BACKGROUND, BALL as BALL_STYLE, RIMS
from playback import flatten_fields
from render import (
    PALETTE,
    Scene,
    ball_rim,
    farthest_pair,
    font,
    hsl,
    mix,
    sphere,
)
from secondary import visible_fragments

INK = BACKGROUND
INK_RGB = ImageColor.getrgb(INK)
LIGHT = "#eef4fa"
MUTED = "#8799ae"
ACCENT = "#bafa78"
BALL = sphere()
LABEL = font(23)
JP = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def jp(size):
    for path in (JP, "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


TITLE = jp(35)
SMALL = jp(21)


def draw(sim, snapshot=None):
    img = Image.new("RGB", (1280, sim.height), INK)
    d = ImageDraw.Draw(img)
    for x in range(40, 1280, 40):
        for y in range(42, sim.height - 80, 40):
            d.ellipse((x - 1, y - 1, x + 1, y + 1), "#243346")
    for x, y, r, b in sim.blocks:
        d.rectangle((x, y, r, b), "#203043")
        d.rectangle((x, y, r, y + 4), "#526782")
        if y < sim.height - 78:
            for k in range(y + 25, b, 32):
                d.line((x + 6, k, x + 24, k), "#496078", 3)
    layers = [sim, *sim.lower]
    starts, total = [], 0
    for layer in layers:
        starts.append(total)
        total += len(layer.panel.polys)
    if snapshot is None:
        amps = [0.0] * total
        for layer, start in zip(layers, starts):
            for i, amp in getattr(layer, "arrival", {}).items():
                if 0 <= i < len(layer.panel.polys):
                    amps[start + i] = amp
    else:
        fields = flatten_fields(layers, [{"start": start} for start in starts], total)
        if not 0 <= snapshot < len(fields):
            raise ValueError("snapshot index outside the recorded fields")
        amps = fields[snapshot]["amps"]
    peak = max(amps, default=0.0)
    for level, (layer, start) in enumerate(zip(layers, starts)):
        color, edge = PALETTE[layer.material]
        offset = getattr(layer, "offset", 0)
        for i, poly in enumerate(layer.panel.polys):
            if i not in layer.detached:
                heat = min(1.0, amps[start + i] / peak) if peak else 0.0
                fill = (
                    mix(color, hsl(200 - 160 * heat, 90, 56 + 18 * heat), 0.3 * heat)
                    if heat
                    else color
                )
                pts = [(x, y + offset) for x, y in poly]
                # Offset highlight and a quiet material rim, as in render.py.
                d.polygon(
                    [(x - 1.2, y - 1.2) for x, y in pts],
                    mix(fill, (255, 255, 255), 0.3),
                )
                rim = {
                    "wood": mix(fill, ImageColor.getrgb(RIMS["wood"]), 0.6),
                    "concrete": mix(fill, ImageColor.getrgb(RIMS["concrete"]), 0.5),
                }.get(layer.material, mix(fill, ImageColor.getrgb(RIMS["glass"]), 0.5))
                d.polygon(pts, fill, rim, 1)
        d.text((104, 340 + offset), f"0{level + 1}", font=TITLE, anchor="mm", fill=edge)
        count = len(layer.detached)
        d.text((1178, 340 + offset), str(count), font=TITLE, anchor="mm", fill=edge)
        if layer.events:
            age = sim.tick - layer.events[0][0]
            if age < 70:
                d.line((128, 298 + offset, 128, 382 + offset), ACCENT, 6)
    if any(getattr(layer, "arrival", {}) for layer in [sim, *sim.lower]):
        Scene._stress_legend(d, 1)
    # Separation dust for every storey, tinted by that storey's material.
    for level, layer in enumerate([sim, *sim.lower]):
        for t, i, _ in layer.events:
            age = sim.tick - t
            if 0 <= age < 22:
                Scene._puff(d, layer.parts[i].body.position, layer.material, age,
                            i * 7 + level * 131, 1)
    # Fast floor contacts puff as well, with the landing piece's material.
    if sim.secondary:
        for t, ident, _, point, _, material in sim.secondary.landings:
            age = sim.tick - t
            if 0 <= age < 24:
                Scene._puff(d, point, material, age, ident, 1)
    for t, i, shape, material in visible_fragments(sim):
        color, edge = PALETTE[material]
        pts = [tuple(shape.body.local_to_world(v)) for v in shape.get_vertices()]
        shade = i * 19 % 48 - 24
        fill = tuple(c + shade for c in color)
        # Offset highlight leaves a lit bevel on the upper-left edge.
        d.polygon(
            [(x - 1.2, y - 1.2) for x, y in pts], mix(fill, (255, 255, 255), 0.3)
        )
        d.polygon(pts, fill)
        # Material rims, matching lab.html and render.py.
        if material == "wood":
            d.line(pts + [pts[0]], RIMS["wood"], 2)
            d.line(pts[:2], mix(ImageColor.getrgb(edge), (255, 214, 150), 0.2), 1)
            grain = farthest_pair(pts)
            if grain:
                d.line(grain, RIMS["grain"], 1)
        elif material == "concrete":
            d.line(pts + [pts[0]], RIMS["concrete"], 2)
        else:
            d.line(pts + [pts[0]], mix(INK_RGB, ImageColor.getrgb(RIMS["glass"]), 0.45), 1)
            d.line(pts[:2], ImageColor.getrgb(RIMS["glass"]), 1)
        if sim.tick - t < 7:
            d.line(pts + [pts[0]], "white", 2)
    x, y = sim.ball.position
    # Faint afterimages behind the ball, as in the main renderer.
    velocity = sim.ball.velocity
    for k in (3, 2, 1):
        ghost = sim.ball.position - velocity * (0.012 * k)
        radius = 48 - k * 7
        d.ellipse(
            (ghost.x - radius, ghost.y - radius, ghost.x + radius, ghost.y + radius),
            fill=mix(INK_RGB, BALL_STYLE["ghost"], 0.22 / k),
        )
    img.paste(BALL, (round(x) - 49, round(y) - 49), BALL)
    ball_rim(d, round(x), round(y), 44, 3)
    sim.surface.paint(d, sim, x, y)
    return img


def movie(snapshot=None, path="chain.mp4"):
    pair = [Cascade(resilience=r) for r in (0.45, 1)]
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
        "1920x1080",
        "-r",
        "60",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-threads",
        "2",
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
        for step in [8] * 28 + [2] * 135 + [4] * 60 + [2] * 90 + [6] * 100:
            img = Image.new("RGB", (1920, 1080), INK)
            d = ImageDraw.Draw(img)
            for k, sim in enumerate(pair):
                img.paste(
                    draw(sim, snapshot=snapshot).resize(
                        (880, 899), Image.Resampling.LANCZOS
                    ),
                    (40 + 960 * k, 97),
                )
                d.text(
                    (55 + 960 * k, 60),
                    ["下段が崩れる", "下段が持ちこたえる"][k],
                    font=TITLE,
                    fill=LIGHT,
                    anchor="lm",
                )
                d.text(
                    (895 + 960 * k, 60),
                    ["0.45", "1.00"][k] + "   /   RESISTANCE",
                    font=LABEL,
                    fill=ACCENT,
                    anchor="rm",
                )
                for _ in range(step):
                    sim.step()
            d.line((960, 40, 960, 1005), "#29384a", 2)
            d.text(
                (55, 1030),
                "DESTRUCTION   /   03    +    CASCADE",
                font=LABEL,
                fill=MUTED,
                anchor="lm",
            )
            d.text(
                (960, 1030),
                f"{(sim.tick - step) / HZ:.3f} s",
                font=LABEL,
                fill=LIGHT,
                anchor="mm",
            )
            d.text(
                (1855, 1030),
                "段番号  /  右の数字は分離した破片数",
                font=SMALL,
                fill=MUTED,
                anchor="rm",
            )
            proc.stdin.write(img.tobytes())
    if proc.returncode:
        raise SystemExit(proc.returncode)
    for sim in pair:
        print([(len(s.events), s.events[:1]) for s in [sim, *sim.lower]])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snapshot",
        type=int,
        help="show one recorded storey-failure field instead of the history",
    )
    parser.add_argument("--out", default="chain.mp4")
    args = parser.parse_args()
    movie(args.snapshot, args.out)
