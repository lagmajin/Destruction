"""Export the offline canvas using Chromium and FFmpeg at fixed simulation ticks."""

import base64
import shutil
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright


def shot(page, material, stack=0):
    page.evaluate(
        """async ([m,stack])=>{
      data=await unpack(presets.find(p=>p.params.secondary && p.params.material===m && p.params.mass===36 &&
                            p.params.stack===stack && !p.params.gap));
      particles=emitDust(data);
      duration=data.frames.at(-1)[0];
      seek(0);
    }""",
        [material, stack],
    )
    ticks = [
        *range(0, 240, 12),
        *range(240, 400, 3),
        *range(400, 680, 6),
        *range(680, 1441, 12),
    ]
    if stack:
        ticks = [*range(0, 240, 12), *range(240, 960, 5), *range(960, 1441, 12)]
    for tick in ticks:
        data = page.evaluate(
            """t=>{
          seek(t);
          return ctx.canvas.toDataURL('image/jpeg',.96).split(',')[1]
        }""",
            tick,
        )
        yield base64.b64decode(data)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_content(Path("replay.html").read_text(encoding="utf-8"))
        page.wait_for_function("data && particles.length")
        command = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "image2pipe",
            "-framerate",
            "30",
            "-vcodec",
            "mjpeg",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "dust.mp4",
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            for material, stack in [("concrete", 0), ("wood", 0), ("glass", 45)]:
                for frame in shot(page, material, stack):
                    proc.stdin.write(frame)
        browser.close()
        if proc.returncode:
            raise SystemExit(proc.returncode)
