"""Controlled 2D comparison and a loaded panel. Exports an H.264 short."""

import math
import random
import subprocess

from PIL import Image, ImageColor, ImageDraw, ImageFont

from collisions import Collision
from impact import HZ, Impact
from palette import BACKGROUND, MATERIALS, RIMS
from render import MATERIAL_EDGE, Scene, farthest_pair, font, mix

W, H = 1600, 900
BG = BACKGROUND
JP = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def jp(size):
    for path in (JP, "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


LARGE = jp(39)
NORMAL = jp(28)
SMALL = jp(20)
MONO = font(22)
GREEN = "#c7fa83"
CYAN = "#79e7ff"
WHITE = "#e8f5ff"
MUTED = "#8ea7bc"
ORANGE = "#ffb677"


def base(index, title):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 40):
        for y in range(132, 786, 40):
            d.ellipse((x - 1, y - 1, x + 1, y + 1), "#24384a")
    d.text((50, 54), f"0{index}   /   03", font=MONO, fill=GREEN, anchor="lm")
    d.text((245, 54), title, font=LARGE, fill=WHITE, anchor="lm")
    d.text((1545, 54), "DESTRUCTION    /    2D", font=MONO, fill=MUTED, anchor="rm")
    d.line((50, 109, 1550, 109), "#2b4052", 2)
    d.line((50, 794, 1550, 794), "#2b4052", 2)
    return img


def burst(d, x, y, age, floor, material="glass"):
    if age < 0 or age > 0.53:
        return
    tint = ImageColor.getrgb(MATERIAL_EDGE.get(material, MATERIALS["glass"][2]))
    rng = random.Random(11)
    for _ in range(64):
        angle = rng.uniform(math.pi, 2 * math.pi) if floor else rng.random() * math.tau
        speed = rng.uniform(60, 510)
        t = (1 - math.exp(-3 * age)) / 3
        u = x + speed * math.cos(angle) * t
        v = y + speed * math.sin(angle) * t + 180 * age**2
        if floor and v > y:
            continue
        alpha = max(0, 1 - age / 0.53)
        color = tuple(int(a + (b - a) * alpha) for a, b in zip((9, 18, 30), tint))
        d.line((u, v, u + math.cos(angle) * 6, v + math.sin(angle) * 6), color, 2)


def shard(d, pts, born, age, material="glass", flash=1):
    # Fill and highlight from the shared palette; odd and even pieces keep a
    # small brightness difference so neighbours stay readable.
    base = ImageColor.getrgb(MATERIALS.get(material, MATERIALS["glass"])[1])
    color = mix(base, (255, 255, 255), 0.12 if born % 2 == 0 else 0.04)
    d.polygon(
        [(x + 2, y + 7) for x, y in pts],
        mix(base, ImageColor.getrgb(BG), 0.65),
        BG,
        2,
    )
    # Offset highlight leaves a lit bevel on the upper-left edge.
    d.polygon(
        [(x - 1.2, y - 1.2) for x, y in pts],
        mix(color, (255, 255, 255), 0.3),
    )
    d.polygon(pts, color, BG, 2)
    middle = tuple(sum(v) / len(pts) for v in zip(*pts))
    d.polygon([pts[0], pts[1], middle], mix(base, (255, 255, 255), 0.35))
    # Material rim, matching lab.html and render.py.
    if material == "wood":
        d.line(pts + [pts[0]], RIMS["wood"], 2)
        d.line(pts[:2], MATERIALS[material][2], 1)
        grain = farthest_pair(pts)
        if grain:
            d.line(grain, RIMS["grain"], 1)
    elif material == "concrete":
        d.line(pts + [pts[0]], RIMS["concrete"], 2)
    else:
        d.line(pts + [pts[0]], RIMS["glass_dark"], 1)
        d.line(pts[:2], RIMS["glass"], 2)
    if age < 0.045:
        # Birth flash, wider for splits that released more energy.
        d.line(pts + [pts[0]], "#e1ffff", 2 + round(2 * flash))


def comparison(kind):
    floor = kind == "floor"
    sims = [Collision(kind, False), Collision(kind, True)]
    contacts = []
    for sim in sims:
        while sim.contact is None:
            sim.step()
        contacts.append(sim.contact)
    sims = [Collision(kind, False), Collision(kind, True)]
    canvas = base(2 if floor else 1, "床への落下" if floor else "破片同士の衝突")
    brush = ImageDraw.Draw(canvas)
    brush.line((800, 140, 800, 762), "#2b4052", 2)
    for i, sim in enumerate(sims):
        cx = i * 800 + 400
        brush.text(
            (cx, 158),
            ("低速", "高速")[i],
            font=NORMAL,
            fill=(CYAN, ORANGE)[i],
            anchor="mm",
        )
        if floor:
            brush.rectangle((cx - 324, 716, cx + 324, 756), "#253549")
            brush.line((cx - 324, 716, cx + 324, 716), "#6687a4", 3)
            for k in range(-8, 9):
                brush.line((cx + 36 * k, 741, cx + 36 * k + 10, 729), "#475e73", 2)
        else:
            for h in range(220, 730, 24):
                brush.line((cx, h, cx, h + 9), "#37495d", 2)
    lead = max(contacts)
    # Align the instant of contact on both sides. A low drop begins later.
    for rel in [
        *range(-lead, -60, 6),
        *range(-60, 120),
        *range(120, 360, 3),
        *range(360, 580, 7),
    ]:
        img = canvas.copy()
        d = ImageDraw.Draw(img)
        for i, sim in enumerate(sims):
            cx = i * 800 + 400
            while sim.tick < contacts[i] + rel:
                sim.step()
            scale = 0.985 if floor else 1.10

            def project(p, cx=cx, scale=scale):
                return (
                    cx + (p[0] - 640) * scale,
                    716 + (p[1] - 580) * scale if floor else 472 + (p[1] - 360) * scale,
                )

            active = list(sim.secondary.live.values())
            peak = max((sp["ratio"] for sp in sim.secondary.splits), default=1)
            for piece in active:
                pts = [
                    project(piece.shape.body.local_to_world(v))
                    for v in piece.shape.get_vertices()
                ]
                ratio = 1
                if piece.generation:
                    split = sim.secondary.splits[
                        (piece.id - sim.secondary.roots) // 2
                    ]
                    ratio = split["ratio"]
                shard(
                    d,
                    pts,
                    piece.id,
                    rel / HZ if piece.generation else 1,
                    piece.material,
                    min(1, ratio / peak),
                )
            if sim.secondary.splits:
                split = sim.secondary.splits[0]
                u, v = project(split["point"])
                material = sim.material
                offset = split["children"][0] - sim.secondary.roots
                if 0 <= offset < len(sim.secondary.children):
                    material = sim.secondary.children[offset].material
                burst(d, u, v, rel / HZ, floor, material)
            count = len(active)
            start = len(sim.parts)
            message = "接触前" if rel < 0 else "分裂" if count > start else "反発"
            d.text(
                (cx - 332, 846),
                message,
                font=NORMAL,
                fill=GREEN if count > start else WHITE,
                anchor="lm",
            )
            d.text(
                (cx + 332, 846),
                f"{start}  →  {count} 片",
                font=NORMAL,
                fill=WHITE,
                anchor="rm",
            )
        d.text((800, 846), f"{rel / HZ:+.3f} s", font=MONO, fill=MUTED, anchor="mm")
        yield img


def split_rings(d, sim, t, ox=160, oy=116):
    """Fading split rings: material edge colour, dashed for floor contacts."""
    for event in sim.secondary.splits:
        age = t - event["tick"]
        if not 0 <= age < 32:
            continue
        x, y = event["point"]
        r = 5 + age * 0.62
        material = sim.material
        child = event["children"][0]
        offset = child - sim.secondary.roots
        if 0 <= offset < len(sim.secondary.children):
            material = sim.secondary.children[offset].material
        color = mix(
            ImageColor.getrgb(BG),
            ImageColor.getrgb(MATERIAL_EDGE.get(material, MATERIALS["glass"][2])),
            1 - age / 32,
        )
        box = (ox + x - r, oy + y - r, ox + x + r, oy + y + r)
        if event["kind"] == "floor":
            for start in range(0, 360, 60):
                d.arc(box, start + age * 2, start + 32 + age * 2, fill=color, width=2)
        else:
            d.ellipse(box, outline=color, width=2)


def panel():
    sim = Impact(mass=36)
    scene = Scene(sim)
    canvas = base(3, "ガラス板の二次破砕")
    for t in [
        *range(0, 240, 6),
        *range(240, 330),
        *range(330, 520, 3),
        *range(520, 710, 2),
        *range(710, 1300, 6),
    ]:
        while sim.tick < t:
            sim.step()
        img = canvas.copy()
        d = ImageDraw.Draw(img)
        source = scene.frame()
        img.paste(source.crop((0, 0, 1280, 670)), (160, 116))
        split_rings(d, sim, t)
        events = sim.secondary.splits
        num = sum(e["kind"] == "floor" for e in events)
        d.text(
            (106, 846),
            f"破片同士   {len(events) - num} 回",
            font=NORMAL,
            fill=ORANGE,
            anchor="lm",
        )
        d.text(
            (800, 846), f"床との衝突   {num} 回", font=NORMAL, fill=GREEN, anchor="mm"
        )
        d.text(
            (1494, 846),
            f"現在の破片   {len(sim.secondary.live)} 片",
            font=NORMAL,
            fill=WHITE,
            anchor="rm",
        )
        yield img


def export():
    cmd = [
        "ffmpeg",
        "-v",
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
        "2",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "secondary.mp4",
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for seq in (comparison("pair"), comparison("floor"), panel()):
            for frame in seq:
                proc.stdin.write(frame.tobytes())
    if proc.returncode:
        raise SystemExit(proc.returncode)


if __name__ == "__main__":
    export()
