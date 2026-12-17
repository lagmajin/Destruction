"""Shared material palette: label, fill and edge colour.

The browser UI, the Pillow renderers and the movie scripts all read this one
table, so a material looks the same everywhere.

What belongs here: anything tied to a material, the ball, the domino tiles,
dust, sparks, rims or the 3D studio. Scene chrome stays local to each
renderer: backgrounds (INK/BG), grid dots, walls and supports, text and
labels, impact-flash and hinge-marker accents. Those are deliberate art
choices per scene, not material identity. See docs/render-colours.md for the
full split.
"""

# Scene background, shared by every renderer.
BACKGROUND = "#0a121e"

MATERIALS = {
    "elastic": ("弾性", "#68c3e3", "#7fe6fc"),
    "plastic": ("塑性", "#a5ca71", "#c0f980"),
    "glass": ("ガラス", "#38bbdb", "#adf6ff"),
    "wood": ("木材", "#b4743c", "#ffd294"),
    "concrete": ("コンクリート", "#8995a3", "#d5dce3"),
}

# Fragment rim colours, shared by every renderer.
RIMS = {
    "wood": "#6b3a1e",
    "grain": "#92502c",
    "concrete": "#c9d0d8",
    "glass": "#eaffff",
    "glass_dark": "#1c3a4a",
}

# Impact and rebound flash colours, shared by the browser and the movies.
FLASH = {
    "hit": "#ffd18a",
    "return": "#ffb46b",
}

# Lettering ink palette: editable ink and background, fixed glow and spark.
LETTERING = {
    "ink": "#baff66",
    "bg": "#101624",
    "glow": "#eaffff",
    "spark": "#d2fbff",
}

# Label accents for the two split kinds in the comparison movie.
SPLIT_LABELS = {"pair": "#ffad66", "floor": "#c4ff85"}

# Shared stroke and flash colours for fragments and cracks.
EFFECTS = {
    "outline": "#071422",
    "crack_core": "#08182c",
    "birth_flash": "#fff9e7",
    "fresh_contact": "#f2feff",
}

# Domino tiles alternate between these two faces, with a dark inlay band.
DOMINO = {
    "dark": "#bafa78",
    "light": "#def4d1",
    "stripe": "#35734b",
    "spark": "#d2fbff",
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


# The ball's shared look: three-stop ramp, upper-left rim and motion ghost.
BALL = {
    "stops": ((0.0, "#ffe6ac"), (0.56, "#ff8043"), (1.0, "#c63523")),
    "rim": "#ffe9c2",
    "ghost": (255, 128, 67),
    "crack_halo": "#ffb35c",
    "crack_dark": "#471d1b",
    "crack_branch": "#752c20",
    "crack_bright": "#ffcc83",
}
BALL_RINGS = 49


def ball_rim_rgb():
    return tuple(int(BALL["rim"][1:][k : k + 2], 16) for k in (0, 2, 4))


def ball_color(t):
    """Sample the ball ramp at t in [0, 1]: 0 is the centre, 1 the edge."""
    t = min(1.0, max(0.0, t))
    stops = [
        (position, tuple(int(hue[1:][k : k + 2], 16) for k in (0, 2, 4)))
        for position, hue in BALL["stops"]
    ]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            weight = (t - t0) / (t1 - t0)
            return tuple(round(a + (b - a) * weight) for a, b in zip(c0, c1))
    return stops[-1][1]


# Linear RGB props for the 3D studio: floor, steel, inlay stripe, ball.
STUDIO_PROPS = {
    "world": (0.085, 0.116, 0.18),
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
        "Inner glaze": srgb_linear(mix_hex(fill, BACKGROUND, 0.25)),
    }
