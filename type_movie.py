"""Render three lettering presets at fixed ticks through the app's canvas."""

import base64
from pathlib import Path

from rebound_movie import export_movie


def frames(page):
    page.set_content(Path("lettering.html").read_text(encoding="utf-8"))
    for word, mode, color, reverse in [
        ("破砕", "burst", "#baff66", False),
        ("FRACTURE", "sweep", "#77dbff", False),
        ("再構築", "rise", "#ffab72", True),
    ]:
        page.evaluate(
            """p=>restore({...settings(),...p})""",
            {"word": word, "mode": mode, "ink": color, "reverse": reverse},
        )
        for i in range(120):
            data = page.evaluate(
                """i=>{
              draw(i);
              return screenCanvas.toDataURL('image/jpeg',.97).split(',')[1];
            }""",
                i,
            )
            yield base64.b64decode(data)


if __name__ == "__main__":
    export_movie(frames, "type-fx.mp4", 30)
