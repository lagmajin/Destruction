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
