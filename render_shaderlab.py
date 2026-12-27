"""Render a Destruction seismic frame through the local ShaderLab headless path tracer.

Dev/verification bridge. It runs only the prebuilt ShaderLab exe and its existing
``gen_scene.ps1``/``validate_scene.ps1`` tools; ShaderLab source is not modified.
The generated scene include is backed up and restored so the ShaderLab tree is
left byte-identical. The harness ``capture_headless.ps1`` has a BMP->PNG path bug
and exits 1 after a successful render, so we run the exe directly and convert the
BMP with Pillow. Set ``SHADERLAB_DIR`` to override the default checkout.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import shaderlab_export

SHADERLAB_DIR = Path(os.environ.get("SHADERLAB_DIR", r"J:\dev\ShaderLab"))
EXE = SHADERLAB_DIR / "build" / "Release" / "shaderlab.exe"
GEN_SCENE = SHADERLAB_DIR / "tools" / "gen_scene.ps1"
VALIDATE = SHADERLAB_DIR / "tools" / "validate_scene.ps1"
INCLUDE = SHADERLAB_DIR / "shaders" / "examples" / "scene_generated.hlsl"
SHADER = r"shaders\examples\31_generic_path.hlsl"


def run_ps_file(script, *args):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-File", str(script), *args]
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def render(frame=0, out_png=None, width=900, height=560):
    if not EXE.exists():
        raise SystemExit(f"ShaderLab exe not found: {EXE} (set SHADERLAB_DIR)")
    if not GEN_SCENE.exists():
        raise SystemExit(f"gen_scene.ps1 not found: {GEN_SCENE}")

    scene = shaderlab_export.export_seismic(frame)
    work = Path(tempfile.mkdtemp(prefix="shaderlab_render_"))
    scene_json = work / "seismic_scene.json"
    scene_json.write_text(json.dumps(scene, indent=2), encoding="utf-8")

    try:
        try:
            run_ps_file(VALIDATE, "-Path", str(scene_json))
        except subprocess.CalledProcessError as exc:
            sys.stdout.write(exc.stdout or "")
            sys.stderr.write(exc.stderr or "")
            raise SystemExit("scene validation failed")

        backup = work / "scene_generated.hlsl.bak"
        if INCLUDE.exists():
            shutil.copy2(INCLUDE, backup)

        run_ps_file(GEN_SCENE, "-Scene", str(scene_json), "-Out", str(INCLUDE))

        png_stub = work / "render.png"
        shader_abs = str(SHADERLAB_DIR / SHADER)
        arg_list = (f"--sand --pause --width={width} --height={height} --ss=1 "
                    f"--headless --frames=1 --out={png_stub} {shader_abs}")
        ps_script = (
            "Set-Location '%s'; "
            "$p = Start-Process -FilePath '%s' -ArgumentList '%s' "
            "-WorkingDirectory '%s' -PassThru -Wait; "
            "Write-Output ('exe exit=' + $p.ExitCode); "
            "if ($p.ExitCode -ne 0) { exit 1 }"
            % (str(SHADERLAB_DIR), str(EXE), arg_list, str(SHADERLAB_DIR))
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_script],
                       check=True)

        bmp = png_stub.with_suffix(".bmp")
        if not bmp.exists():
            raise SystemExit(f"renderer produced no BMP: {bmp}")

        from PIL import Image
        if out_png is None:
            out_dir = Path("renders")
            out_dir.mkdir(exist_ok=True)
            out_png = out_dir / f"seismic_f{frame}.png"
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        Image.open(bmp).save(out_png, "PNG")
        print("PNG:", out_png.resolve())
        return out_png
    finally:
        backup = work / "scene_generated.hlsl.bak"
        if backup.exists() and INCLUDE.exists():
            shutil.copy2(backup, INCLUDE)
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--width", type=int, default=900)
    ap.add_argument("--height", type=int, default=560)
    args = ap.parse_args(argv)
    render(args.frame, args.out, args.width, args.height)
    return 0


if __name__ == "__main__":
    sys.exit(main())
