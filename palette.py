"""Shared material palette: label, fill and edge colour.

The browser UI, the Pillow renderers and the movie scripts all read this one
table, so a material looks the same everywhere.
"""

MATERIALS = {
    "elastic": ("弾性", "#68c3e3", "#7fe6fc"),
    "plastic": ("塑性", "#a5ca71", "#c0f980"),
    "glass": ("ガラス", "#38bbdb", "#adf6ff"),
    "wood": ("木材", "#b4743c", "#ffd294"),
    "concrete": ("コンクリート", "#8995a3", "#d5dce3"),
}

# Domino tiles alternate between these two faces, with a dark inlay band.
DOMINO = {
    "dark": "#bafa78",
    "light": "#def4d1",
    "stripe": "#35734b",
}

# Dust grains per material, and the spark base/accent colours.
DUST = {
    "concrete": {"rgb": (208, 198, 182), "clouds": 3, "grains": 6, "life": 2.4},
    "wood": {"rgb": (236, 169, 94), "clouds": 1, "grains": 5, "life": 1.45},
    "glass": {"rgb": (167, 232, 255), "clouds": 0, "grains": 2, "life": 0.86},
}
SPARK_BASES = {
    "glass": (167, 232, 255),
    "wood": (236, 169, 94),
    "concrete": (208, 198, 182),
}
SPARK_ACCENTS = (
    (255, 224, 150),
    (255, 150, 190),
    (150, 230, 255),
    (205, 165, 255),
)


def mix_hex(a, b, t):
    """Blend two sRGB hex colours."""
    pa, pb = (int(v[1:], 16) for v in (a, b))
    return "#" + "".join(
        f"{round((pa >> shift & 255) + ((pb >> shift & 255) - (pa >> shift & 255)) * t):02x}"
        for shift in (16, 8, 0)
    )


def srgb_linear(hex_color):
    """sRGB hex to linear RGB, the space Blender's Base Color expects."""
    value = int(hex_color[1:], 16)

    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return tuple(round(channel(value >> shift & 255), 4) for shift in (16, 8, 0))


# Ball sprite gradient: each ring brightens by step, with red capped.
BALL_GRADIENT = {
    "rings": 49,
    "start": (201, 47, 22),
    "step": (3, 3, 2),
    "red_cap": 54,
}


def ball_stop(i):
    start, step = BALL_GRADIENT["start"], BALL_GRADIENT["step"]
    return (
        start[0] + min(BALL_GRADIENT["red_cap"], i * step[0]),
        start[1] + i * step[1],
        start[2] + i * step[2],
    )


# Linear RGB props for the 3D studio: floor, steel, inlay stripe, ball.
STUDIO_PROPS = {
    "floor": (0.027, 0.041, 0.07),
    "steel": (0.11, 0.16, 0.24),
    "stripe": (0.59, 0.85, 0.88),
    "orange": (0.98, 0.094, 0.014),
}


def studio_materials():
    """Blender material colours for the 3D export, derived from the glass."""
    fill, edge = MATERIALS["glass"][1], MATERIALS["glass"][2]
    return {
        "Glaze": srgb_linear(fill),
        "Core": srgb_linear(edge),
        "Fresh surface": srgb_linear(mix_hex(edge, "#ffffff", 0.35)),
        "Inner glaze": srgb_linear(mix_hex(fill, "#0a121e", 0.25)),
    }
