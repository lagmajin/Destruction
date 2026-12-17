"""Follow the ball through a rebound with a synchronized surface close-up."""

import base64
from pathlib import Path

from rebound_movie import export_movie


def frames(page):
    page.set_content(Path("replay.html").read_text(encoding="utf-8"))
    page.wait_for_function("data && particles.length")
    page.evaluate("""async ()=>{
      play(false);
      data=await unpack(presets.find(({params:p})=>p.mass===14 && p.seed===7 &&
        p.material==='glass' && !p.stack && !p.gap && p.secondary===1));
      particles=emitDust(data);duration=data.frames.at(-1)[0];
      window.film=document.createElement('canvas');
      film.width=1600;film.height=900;
    }""")
    for tick in [
        *range(0, 230, 5),
        *range(230, 295),
        *range(295, 340, 2),
        *range(340, 395),
        *range(395, 720, 3),
        *range(720, 1441, 8),
    ]:
        image = page.evaluate(
            """t=>{
          const g=film.getContext('2d');
          g.fillStyle='#0d1926';g.fillRect(0,0,1600,900);
          zoom=false;seek(t);
          const f=data.frames[index],q=data.frames[index+1]||f;
          const a=q===f?0:(tick-f[0])/(q[0]-f[0]);
          const x=f[1]+a*(q[1]-f[1]),y=f[2]+a*(q[2]-f[2]);
          if(t<230)g.drawImage(ctx.canvas,240,74,800,590,0,137,880,649);
          else g.drawImage(ctx.canvas,240,112,800,552,0,179,880,607);
          focalPoint=[x,y];zoom=true;draw();
          const cy=360+2.5*Math.max(0,y-600);
          g.drawImage(ctx.canvas,476,cy-164,328,328,910,138,648,648);
          const n=data.ballCracks.filter(c=>c.tick<=t).length;
          const label=(s,x,y,c,size)=>{
            g.font='bold '+size+'px sans-serif';g.fillStyle=c;g.fillText(s,x,y);
          };
          label('ガラス板   /   質量 14',42,85,'#a4eaff',34);
          label('球の表面',914,85,'#ffe2ad',34);
          label(n===0?'衝突前':n===1?'最初のひび':'再衝突でひびが伸びる',914,855,'#ffb774',31);
          label((t/480).toFixed(3)+' s',44,855,'#cbdeeb',30);
          g.fillStyle='#7eddf6';g.fillRect(0,896,1600*t/1440,4);
          return film.toDataURL('image/jpeg',.96).split(',')[1];
        }""",
            tick,
        )
        yield base64.b64decode(image)


if __name__ == "__main__":
    export_movie(frames, "ball-cracks.mp4", 48)
