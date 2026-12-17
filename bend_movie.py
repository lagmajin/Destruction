"""Unload two beams after the same impact and show permanent set."""

import math
import random
import subprocess

from PIL import Image, ImageColor, ImageDraw, ImageFont

from bending import HZ, Beam
from palette import BACKGROUND, BALL as BALL_STYLE, FLASH, MATERIALS
from render import ball_rim, font, hsl, mix, sphere

JP = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def jp(size):
    # Linux keeps the Noto CJK collection; Windows ships Gothic faces.
    for path in (JP, "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


BIG = jp(33)
SMALL = jp(23)
MONO = font(23)
INK = BACKGROUND
BALL = sphere()
CYAN = MATERIALS["elastic"][2]
LIME = MATERIALS["plastic"][2]


def draw(sim, color):
    img = Image.new("RGB", (1280, 720), INK)
    d = ImageDraw.Draw(img)
    for x in range(40, 1280, 40):
        for y in range(42, 640, 40):
            d.ellipse((x - 1, y - 1, x + 1, y + 1), "#26374c")
    for left, top, right, bottom in sim.blocks:
        if left == 0:
            continue
        x = (left + right) // 2
        d.polygon([(x, top - 8), (x - 28, top + 34), (x + 28, top + 34)], "#668098")
        d.rectangle((x - 42, top + 34, x + 42, top + 42), "#455b74")
    for i in range(0, len(sim.reference) - 1, 2):
        d.line(sim.reference[i : i + 2], "#8a9ba9", 3)
    points = sim.profile()
    d.line(points, "#334b60", 23, joint="curve")
    # Lit bevel along the upper-left edge, under the coloured segments.
    d.line(
        [(x - 1.2, y - 1.2) for x, y in points],
        mix(ImageColor.getrgb(color), (255, 255, 255), 0.4),
        4,
    )
    # Colour by local curvature: cool where the beam is straight, hot orange
    # where it bends or yields.
    bends = []
    for a, b, c in zip(points, points[1:], points[2:]):
        u = (b[0] - a[0], b[1] - a[1])
        v = (c[0] - b[0], c[1] - b[1])
        turn = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
        bends.append(abs(turn))
    peak = max([0.05, *bends])
    base = ImageColor.getrgb(color)
    for k, (a, b) in enumerate(zip(points, points[1:])):
        heat = min(1, bends[min(k, len(bends) - 1)] / peak) if bends else 0
        shade = mix(base, (255, 151, 92), 0.85 * heat)
        d.line((a, b), shade, 17)
        d.ellipse((b[0] - 8, b[1] - 8, b[0] + 8, b[1] + 8), fill=shade)
    heat = min(1, bends[0] / peak) if bends else 0
    shade = mix(base, (255, 151, 92), 0.85 * heat)
    d.ellipse((points[0][0] - 8, points[0][1] - 8, points[0][0] + 8, points[0][1] + 8), fill=shade)
    d.line([(x, y - 6) for x, y in points], "#e7fcff", 3, joint="curve")
    for j, joint in enumerate(sim.joints):
        if abs(joint.rest_angle) > 0.002:
            x, y = points[j + 1]
            d.ellipse((x - 6, y - 6, x + 6, y + 6), "#fa7944")
    # Curvature legend: straight (cool) to yielded (hot).
    lx, ly, lw, lh = 240, 320, 110, 8
    for k in range(lw):
        heat = k / (lw - 1)
        d.line((lx + k, ly, lx + k, ly + lh), fill=hsl(200 - 160 * heat, 88, 56 + 18 * heat))
    d.text((lx, ly - 6), "まっすぐ", font=jp(16), fill="#8ca6c0", anchor="ls")
    d.text((lx + lw, ly - 6), "降伏", font=jp(16), fill="#8ca6c0", anchor="rs")
    if sim.tick <= sim.unload:
        x, y = sim.ball.position
        # Faint afterimages behind the falling ball, as in the main renderer.
        for k in (3, 2, 1):
            ghost = sim.ball.position - sim.ball.velocity * (0.012 * k)
            radius = 48 - k * 7
            d.ellipse(
                (
                    ghost.x - radius,
                    ghost.y - radius,
                    ghost.x + radius,
                    ghost.y + radius,
                ),
                fill=mix(ImageColor.getrgb(INK), BALL_STYLE["ghost"], 0.22 / k),
            )
        img.paste(BALL, (round(x) - 49, round(y) - 49), BALL)
        ball_rim(d, round(x), round(y), 44, 3)
        sim.surface.paint(d, sim, x, y)
    if sim.contact is not None:
        age = sim.tick - sim.contact
        if 0 <= age < 26:
            # Impact sparks and dust where the ball meets the beam.
            bx, by = sim.ball.position
            near = min(points, key=lambda q: (q[0] - bx) ** 2 + (q[1] - by - 40) ** 2)
            k = age / 26
            rng = random.Random(sim.contact)
            for _ in range(5):
                angle = rng.uniform(0, 2 * math.pi)
                r0 = 4 + age * 1.7
                r1 = r0 + 5 + 5 * (1 - k)
                d.line(
                    (
                        near[0] + math.cos(angle) * r0,
                        near[1] + math.sin(angle) * r0,
                        near[0] + math.cos(angle) * r1,
                        near[1] + math.sin(angle) * r1,
                    ),
                    mix(ImageColor.getrgb(FLASH["hit"]), ImageColor.getrgb(BACKGROUND), k),
                    1,
                )
            for _ in range(4):
                angle = rng.uniform(0, 2 * math.pi)
                dist = (1.5 + rng.uniform(0, 2)) * age
                px = near[0] + math.cos(angle) * dist
                py = near[1] + math.sin(angle) * dist - age * 0.25
                r = 1.4 + rng.uniform(0, 1.6)
                d.ellipse(
                    (px - r, py - r, px + r, py + r),
                    fill=mix((201, 196, 184), ImageColor.getrgb(BACKGROUND), k),
                )
    return img


if __name__ == "__main__":
    pair = [Beam(yield_angle=3), Beam(yield_angle=0.045)]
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
        "1600x900",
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
        "bend.mp4",
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for step in [8] * 35 + [2] * 140 + [4] * 40 + [2] * 100 + [6] * 160 + [8] * 35:
            img = Image.new("RGB", (1600, 900), INK)
            d = ImageDraw.Draw(img)
            t = pair[0].tick
            d.text((48, 48), "曲げと復元", font=BIG, fill="white", anchor="lm")
            d.text(
                (1552, 48),
                f"{t / HZ:.3f} s    /    {step / 8:g}x",
                font=MONO,
                fill="#a1b7cb",
                anchor="rm",
            )
            for k, (sim, color) in enumerate(zip(pair, [CYAN, LIME])):
                x = 400 + k * 800
                img.paste(
                    draw(sim, color).resize((800, 450), Image.Resampling.LANCZOS),
                    (k * 800, 220),
                )
                d.text(
                    (x, 160),
                    ("弾性モデル", "塑性モデル")[k],
                    font=BIG,
                    fill=color,
                    anchor="mm",
                )
                d.text(
                    (x, 698),
                    f"中央の変位　{sim.displacement():+.1f} px",
                    font=BIG,
                    fill=color,
                    anchor="mm",
                )
                for _ in range(step):
                    sim.step()
            d.line((800, 120, 800, 745), "#29394d", 2)
            status = (
                "球の落下"
                if t < 292
                else "衝突後のたわみ"
                if t <= 720
                else "球を取り除いた後"
            )
            d.text((800, 810), status, font=SMALL, fill="white", anchor="mm")
            d.text(
                (800, 855),
                "破線は初期位置　　橙色の点は永久変形した接合部",
                font=SMALL,
                fill="#97aabc",
                anchor="mm",
            )
            proc.stdin.write(img.tobytes())
    if proc.returncode:
        raise SystemExit(proc.returncode)
