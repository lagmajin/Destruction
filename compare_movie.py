"""Synchronize two glass runs, using identical framing and simulation time."""

import base64
from pathlib import Path

from palette import BACKGROUND, SPLIT_LABELS
from rebound_movie import export_movie


def frames(page):
    page.set_content(Path("replay.html").read_text(encoding="utf-8"))
    page.wait_for_function("data && particles.length")
    page.evaluate("""async ()=>{
      play(false);
      window.runs=await Promise.all([0,1].map(async enabled=>{
        const run=await unpack(presets.find(({params:p})=>p.mass===36 && p.seed===7 &&
          p.material==='glass' && !p.stack && !p.gap && p.secondary===enabled));
        return {run,dust:emitDust(run)};
      }));
      window.film=document.createElement('canvas');
      film.width=1600;film.height=900;
      $('dust').value=80;
    }""")
    for tick in [
        *range(0, 220, 5),
        *range(220, 370),
        *range(370, 500, 2),
        *range(500, 700),
        *range(700, 1000, 3),
        *range(1000, 1440, 5),
        *[1440] * 55,
    ]:
        script = """t=>{
          const g=film.getContext('2d');
          // #0e1925 is the composite frame's own chrome, not the replay ink.
          g.fillStyle='#0e1925';g.fillRect(0,0,1600,900);
          const smooth=v=>{v=Math.min(1,Math.max(0,v));return v*v*(3-2*v)};
          const follow=smooth((t-300)/230), wide=smooth((t-800)/580);
          const width=516+wide*380, height=width*.75;
          const bottom=480+follow*180;
          const text=(s,x,y,color,size)=>{
            g.font='bold '+size+'px sans-serif';g.fillStyle=color;g.fillText(s,x,y);
          };
          runs.forEach(({run,dust},i)=>{
            data=run;particles=dust;seek(t);
            const x=800*i;
            const n=run.frames[index].length/3-1;
            const a=+$('pairCount').textContent,b=+$('floorCount').textContent;
            g.fillStyle=SCENE_INK;g.fillRect(x,112,800,600);
            const h=Math.min(bottom-75,height);
            g.drawImage(ctx.canvas,640-width/2,bottom-h,width,h,x,712-h*800/width,800,h*800/width);
            const accent=i?'#95edfc':'#a5b6c9';
            text('二次破砕  '+(i?'ON':'OFF'),x+40,73,accent,34);
            text((n+a+b)+' 片',x+620,73,'#f2f8ff',34);
            text('板から分離  '+n,x+40,776,'#dde6ef',26);
            text('破片同士  +'+a,x+312,776,PAIR_LABEL,26);
            text('床  +'+b,x+594,776,FLOOR_LABEL,26);
          });
          g.fillStyle='#344a60';g.fillRect(799,18,2,780);
          g.fillRect(40,815,1520,3);
          g.fillStyle='#95edfc';g.fillRect(40,815,1520*t/1440,3);
          text('ガラス板　 /　 質量 36　 /　 シード 7',40,870,'#b9c9da',25);
          text('同一時刻で比較',700,870,'#b9c9da',24);
          text((t/480).toFixed(3)+' s',1430,870,'#95edfc',26);
          return film.toDataURL('image/jpeg',.97).split(',')[1];
        }""".replace("SCENE_INK", repr(BACKGROUND)).replace(
            "PAIR_LABEL", repr(SPLIT_LABELS["pair"])
        ).replace("FLOOR_LABEL", repr(SPLIT_LABELS["floor"]))
        image = page.evaluate(script, tick)
        yield base64.b64decode(image)


if __name__ == "__main__":
    export_movie(frames, "comparison.mp4", 60)
