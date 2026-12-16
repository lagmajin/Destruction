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
