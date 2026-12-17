"""Japanese slow-motion breakdown of three different impact energies."""

import subprocess
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw, ImageFont

from impact import HZ, Impact
from palette import BACKGROUND, BALL as BALL_STYLE, MATERIALS, RIMS
from render import ball_rim, farthest_pair, font, mix, sphere
from secondary import visible_fragments

W, H = 1600, 900
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def jp(size):
    for path in (BOLD, "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


TITLE = jp(40)
BODY = jp(25)
LABEL = font(22)
BALL = sphere().resize((490, 490), Image.Resampling.BICUBIC)
INK = BACKGROUND
INK_RGB = ImageColor.getrgb(INK)
ACCENT = "#bafa78"


def ease(t):
    x = min(1, max(0, t))
    return x * x * (3 - 2 * x)


@lru_cache(8)
def ball(size):
    return BALL.resize((size, size), Image.Resampling.LANCZOS)


def frame(sim, time, chapter, text, zoom, rate):
    img = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(img)
    scale = 1.25 * zoom

    def project(pt):
        return round(W / 2 + (pt[0] - 640) * scale), round(
            H / 2 + (pt[1] - 337) * scale
        )

    for x in range(0, 1280, 40):
        for y in range(0, 642, 40):
            u, v = project((x, y))
            if 0 < u < W and 0 < v < H:
                d.ellipse((u - 1, v - 1, u + 1, v + 1), "#2a4050")
    for left, top, right, bottom in sim.blocks:
        a, b = project((left, top)), project((right, bottom))
        d.rectangle((a, b), "#213041")
        d.line((a, (b[0], a[1])), "#577287", 4)
    panel_fill = ImageColor.getrgb(MATERIALS[sim.material][1])
    panel_rim = {
        "wood": mix(panel_fill, ImageColor.getrgb(RIMS["wood"]), 0.6),
        "concrete": mix(panel_fill, ImageColor.getrgb(RIMS["concrete"]), 0.5),
    }.get(sim.material, mix(panel_fill, ImageColor.getrgb(RIMS["glass"]), 0.5))
    for i, poly in enumerate(sim.panel.polys):
        if i not in sim.detached:
            cell = [project(v) for v in poly]
            # Offset highlight leaves a lit bevel on the upper-left edge.
            d.polygon(
                [(x - 1.2 * scale, y - 1.2 * scale) for x, y in cell],
                mix(panel_fill, (255, 255, 255), 0.3),
            )
            d.polygon(cell, panel_fill, panel_rim, 1)
    crack_edge = ImageColor.getrgb(MATERIALS[sim.material][2])
    crack_ink = mix(INK_RGB, crack_edge, 0.35)
    for start, end, a, b, i, j in sim.cracks:
        if time <= start or i in sim.detached or j in sim.detached:
            continue
        t = min(1, (time - start) / (end - start))
        tip = project(tuple(u + t * (v - u) for u, v in zip(a, b)))
        d.line((project(a), tip), crack_ink, max(2, int(scale * 1.8)))
        d.line((project(a), tip), crack_edge, max(1, int(scale * 0.6)))
        if t < 1:
            u, v = tip
            d.ellipse((u - 4, v - 4, u + 4, v + 4), "white")
    arrival = getattr(sim, "arrival", {})
    peak = max(arrival.values(), default=0.0)
    split_flash = {}
    if sim.secondary and sim.secondary.splits:
        peak_ratio = max(split["ratio"] for split in sim.secondary.splits)
        for split in sim.secondary.splits:
            for child in split["children"]:
                split_flash[child] = split["ratio"] / peak_ratio
    for tick, i, shape, material in visible_fragments(sim):
        pts = [project(shape.body.local_to_world(v)) for v in shape.get_vertices()]
        k = i * 19 % 54
        fill = (23 + k, 141 + k, 193 + k)
        age = time - tick
        strength = max(
            arrival.get(i, 0.0) / peak if peak else 0.0,
            split_flash.get(i, 0.0),
        )
        flash = max(0.0, 1 - age / 12) * strength
        if flash:
            fill = mix(fill, (255, 255, 255), 0.45 * flash)
        # Offset highlight leaves a lit bevel on the upper-left edge.
        d.polygon(
            [(x - 1.2 * scale, y - 1.2 * scale) for x, y in pts],
            mix(fill, (255, 255, 255), 0.3),
        )
        d.polygon(pts, fill, INK, max(1, int(scale * 0.65)))
        # Material rim, matching the other renderers.
        if material == "wood":
            d.line(pts + [pts[0]], RIMS["wood"], max(1, int(scale * 0.7)))
            d.line(pts[:2], MATERIALS[material][2], max(1, int(scale * 0.8)))
            grain = farthest_pair(pts)
            if grain:
                d.line(grain, RIMS["grain"], max(1, int(scale * 0.5)))
        elif material == "concrete":
            d.line(pts + [pts[0]], RIMS["concrete"], max(1, int(scale * 0.7)))
        else:
            d.line(pts + [pts[0]], RIMS["glass_dark"], max(1, int(scale * 0.5)))
            d.line(pts[:2], RIMS["glass"], max(1, int(scale * 0.8)))
        if flash > 0.05:
            d.line(
                pts + [pts[0]], "white", max(1, int(scale * (0.4 + 1.2 * flash)))
            )
    size = round(scale * 98)
    x, y = project(sim.ball.position)
    stamp = ball(size)
    # Faint afterimages behind the ball, scaled with the stamp.
    velocity = sim.ball.velocity
    for k in (3, 2, 1):
        ghost = sim.ball.position - velocity * (0.012 * k)
        gx, gy = project(ghost)
        radius = size * (48 - k * 7) / 98
        d.ellipse(
            (gx - radius, gy - radius, gx + radius, gy + radius),
            fill=mix(INK_RGB, BALL_STYLE["ghost"], 0.22 / k),
        )
    img.paste(stamp, (x - size // 2, y - size // 2), stamp)
    ball_rim(d, x, y, size * 0.449, max(1, round(scale * 3)))
    sim.surface.paint(d, sim, x, y, scale)
    d.rectangle((0, 0, W, 108), INK)
    d.rectangle((0, 806, W, H), INK)
    d.text((60, 50), f"0{chapter}  /  03", font=LABEL, fill=ACCENT, anchor="lm")
    d.text((240, 50), text, font=TITLE, fill="#e5f4fa", anchor="lm")
    d.text(
        (1540, 50),
        f"質量  {int(sim.ball.mass)}     分離  {len(sim.events):03d} / 108",
        font=BODY,
        fill="#88e3f3",
        anchor="rm",
    )
    d.text(
        (60, 850), "DESTRUCTION    /    GLASS", font=LABEL, fill="#9eb9cd", anchor="lm"
    )
    d.text(
        (800, 850),
        f"{(time - 255) / HZ * 1000:+07.1f} ms",
        font=LABEL,
        fill="white",
        anchor="mm",
    )
    d.text(
        (1540, 850),
        f"{rate}    /    {zoom:.1f}x ZOOM",
        font=LABEL,
        fill=ACCENT,
        anchor="rm",
    )
    return img


def shots():
    for chapter, (mass, title) in enumerate(
        [(12, "亀裂が残る"), (18, "中央が抜ける"), (36, "全面に広がる")], 1
    ):
        sim = Impact(mass=mass)
        for n in range(280):
            if n < 30:
                time, rate = 8 * n, "1x"
            elif n < 46:
                time, rate = 240 + n - 30, "1/8x"
            elif n < 110:
                time, rate = 256 + (n - 46) / 4, "1/32x"
            elif n < 170:
                time, rate = 272 + n - 110, "1/8x"
            elif n < 220:
                time, rate = 332 + 4 * (n - 170), "1/2x"
            else:
                time, rate = 532 + 8 * (n - 220), "1x"
            while sim.tick < int(time):
                sim.step()
            zoom = 1 + 2.8 * ease((n - 15) / 30) * (1 - ease((n - 110) / 83))
            yield frame(sim, time, chapter, title, zoom, rate)


if __name__ == "__main__":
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
        f"{W}x{H}",
        "-r",
        "60",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "closeup.mp4",
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for image in shots():
            proc.stdin.write(image.tobytes())
    if proc.returncode:
        raise SystemExit(proc.returncode)
