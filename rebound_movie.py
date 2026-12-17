"""Side-by-side replay of a single drop, including the natural return."""

import base64
import shutil
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

from palette import BACKGROUND


def frames(page):
    page.set_content(Path("replay.html").read_text(encoding="utf-8"))
    page.wait_for_function("data && particles.length")
    page.evaluate("""async ()=>{
      play(false);
      window.pair=await Promise.all([1,8].map(async seed=>{
        const run=await unpack(presets.find(r=>r.params.secondary && r.params.seed===seed&&r.params.material==='glass'&&r.params.mass===14));
        return {run,dust:emitDust(run)};
      }));
      window.film=document.createElement('canvas');
      film.width=1600;film.height=900;
    }""")
    for tick in [
        *range(0, 220, 6),
        *range(220, 290),
        *range(290, 394, 2),
        *range(394, 489),
        *range(489, 620),
        *range(620, 720, 3),
        *range(720, 1250, 6),
    ]:
        script = """t=>{
          const g=film.getContext('2d');
          g.fillStyle=SCENE_INK;g.fillRect(0,0,1600,900);
          pair.forEach(({run,dust},i)=>{
            data=run;particles=dust;index=0;seek(t);
            const x=800*i;
            const hit=run.returns[0];
            const count=run.events.filter(e=>e[0]<t).length;
            const y=30+113*Math.min(1,t/230);
            g.drawImage(ctx.canvas,440,y,400,340,x,106,800,680);
            g.font='bold 32px sans-serif';g.fillStyle='#a9edff';
            g.fillText('ガラス    /    質量 '+run.params.mass+'    /    シード '+run.params.seed,x+40,68);
            g.fillStyle='#eff5fc';g.fillText('分離 '+count+' 片',x+590,68);
            g.fillStyle=t>=hit.tick?'#ffba78':'#c0ff78';
            g.fillText(t<run.contact?'落下':t<hit.tick?'初回衝突 → 跳ね返り':
              '再衝突　'+(hit.failed && count===hit.first?'亀裂の進展':hit.failed?'追加で '+(count-hit.first)+' 片が分離':'追加の分離なし'),x+40,850);
            g.font='23px monospace';g.fillStyle='#adbed4';
            g.fillText((t/480).toFixed(3)+' s',x+635,850);
          });
          g.fillStyle='#3b5369';g.fillRect(799,20,2,860);
          return film.toDataURL('image/jpeg',.97).split(',')[1];
        }""".replace("SCENE_INK", repr(BACKGROUND))
        image = page.evaluate(script, tick)
        yield base64.b64decode(image)


def export_movie(render, filename, fps=30):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "image2pipe",
            "-framerate",
            str(fps),
            "-vcodec",
            "mjpeg",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            filename,
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for frame in render(page):
                proc.stdin.write(frame)
        browser.close()
        if proc.returncode:
            raise SystemExit(proc.returncode)


if __name__ == "__main__":
    export_movie(frames, "rebound.mp4")
