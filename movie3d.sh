#!/bin/sh
set -eu
cd "$(dirname "$0")"
owned=0
if [ -n "${1:-}" ]; then
    dir=$1
else
    dir=$(mktemp -d "${TMPDIR:-/tmp}/destruction-film.XXXXXX")
    owned=1
fi
mkdir -p "$dir"
echo "Frame directory: $dir"
python - "$dir/input.json" <<'PY'
import json
import sys
from pathlib import Path

from lab import settings, simulate

path = Path(sys.argv[1])
source = json.dumps(simulate(settings("mass=36"), stride=4))
if path.exists():
    if json.loads(path.read_text()) != json.loads(source):
        sys.exit("The existing animation has different input. Choose an empty directory.")
elif any(path.parent.glob("[0-9][0-9][0-9][0-9].png")):
    sys.exit("Unidentified images found. Choose an empty directory.")
else:
    path.write_text(source)
PY
BLENDER_USER_CONFIG="$dir/config" blender -b -t 4 --factory-startup --python-exit-code 1 -P studio.py -- "$dir/input.json" "$dir"
ffmpeg -v error -y -framerate 30 -i "$dir/%04d.png" -frames:v 230 -vf 'hqdn3d=1.5:1.2:2:1.5' -c:v libx264 -crf 16 -pix_fmt yuv420p -movflags +faststart studio.mp4

# Keep the frames for recovery if encoding or verification fails.
ffmpeg -v error -xerror -i studio.mp4 -f null -
frames=$(ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 studio.mp4)
[ "$frames" = 230 ] || { echo "Incomplete render, keeping frames" >&2; exit 1; }
if [ "$owned" = 1 ]; then
    python - "$dir" <<'PY'
import sys
from pathlib import Path

folder = Path(sys.argv[1])
for i in range(230):
    (folder / f"{i:04}.png").unlink(missing_ok=True)
(folder / "input.json").unlink(missing_ok=True)
if not any(folder.iterdir()):
    folder.rmdir()
PY
fi
