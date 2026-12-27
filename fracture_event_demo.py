"""Reproduce the diagnostic still. No saved intermediate frames."""
import json
import math
from pathlib import Path
from statistics import median
from timeit import repeat

from PIL import Image, ImageDraw, ImageFont
from sphere3d import sphere_cells
from fracture_event import release, plus, minus, scale, cross


def main():
    root = Path(__file__).resolve().parent
    event = json.loads((root / 'examples/fracture-event.json').read_text())
    cells, edges, seams = sphere_cells()
    mesh = "sphere3d.level0.core0.6"
    side = max(range(len(cells)), key=lambda i: cells[i].center[0])
    configurations = [
        event | dict(broken_edges=[0], separation_j=0),
        event | dict(broken_edges=[i for i,e in enumerate(edges) if side in e]),
        event,
    ]
    im = Image.new("RGB", (1140, 502), "#102235")
    d = ImageDraw.Draw(im)

    def text(x, y, value, size=16, tint="#d5e8f4"):
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", size)
        except OSError:
            font = ImageFont.load_default(size=size)
        d.text((x, y), value, font=font, fill=tint)

    text(26, 15, "Fracture event    /    3D rigid fragments", 26)
    text(26, 55, "35 ms after release    |    Co-moving view    |    SI units    |    Orange marks exposed internal faces")
    for panel, record in enumerate(configurations):
        def run():
            return release(cells, edges, record, mesh_id=mesh)
        pieces = run()
        ms = median(repeat(run, number=50, repeat=7))*20
        momentum = [sum(p.mass_kg*minus(p.velocity_m_s, event['velocity_m_s'])[k]
                        for p in pieces) for k in range(3)]
        ke = sum(.5*p.mass_kg*math.dist(p.velocity_m_s, event['velocity_m_s'])**2 for p in pieces)
        print(len(pieces), ms, sum(p.mass_kg for p in pieces), math.hypot(*momentum),
              abs(ke-record["separation_j"]))
        x = 380*panel+16
        d.rounded_rectangle((x,97,x+348,478),radius=10,fill="#182f45")
        text(x+16,110,f"{len(pieces)} component(s)   /   {len(record['broken_edges'])} cuts",18)
        text(x+16,445,f"Separation energy   {ke:.2f} J",16)
        labels = {i:j for j,p in enumerate(pieces) for i in p.cell_ids}
        hidden = {face for pair in seams if labels[pair[0][0]]==labels[pair[1][0]] for face in pair}
        internal = {face for pair in seams for face in pair}
        queue = []
        for i,cell in enumerate(cells):
            p = pieces[labels[i]]
            offset = scale(.035, minus(p.velocity_m_s, event['velocity_m_s']))
            pts = [plus(plus(cell.center,v),offset) for v in cell.vertices]
            for k,face in enumerate(cell.faces):
                if (i,k) in hidden:
                    continue
                vs=[pts[j] for j in face]
                normal=cross(minus(vs[1],vs[0]),minus(vs[2],vs[0]))
                if normal[2]*.6-normal[1]*.8<=0:
                    continue
                light=.48+.52*max(0.,(-.35*normal[0]-.5*normal[1]+.78*normal[2])/math.hypot(*normal))
                color=(248,162,83) if (i,k) in internal else (98,204,228)
                depth=sum(.6*c-.8*b for a,b,c in vs)/len(vs)
                queue.append((depth,[(x+174+850*a,284-850*(.6*b+.8*c)) for a,b,c in vs],
                              tuple(round(v*light) for v in color)))
        for _,ps,color in sorted(queue):
            d.polygon(ps,fill=color,outline="#253b4d")
    out=root / "renders/fracture_event.png"
    out.parent.mkdir(exist_ok=True)
    im.save(out)
    with Image.open(out) as result:
        result.load()


if __name__ == "__main__":
    main()
