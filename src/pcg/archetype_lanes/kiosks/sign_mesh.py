"""Shared procedural extruded lettering, generated from pinned OFL glyph contours."""
from functools import lru_cache
import json
import math
from pathlib import Path
from .signs import canonical_text
from .geometry import Mesh

DEPTH=.028
BEVEL=.0008
WIDTH=3.15
HEIGHT=.28

@lru_cache(maxsize=1)
def vectors():
    return json.loads(Path(__file__).with_name("kiosk_glyph_vectors.json").read_text(encoding="utf8"))

def layout(text):
    data=vectors(); cursor=0; placed=[]
    for c in canonical_text(text):
        if c==" ":cursor+=data["space_advance"];continue
        g=data["glyphs"][c];placed.append((cursor,g))
        cursor+=g["advance"]+24
    points=[(x+dx,z) for dx,g in placed for loop in g["loops"] for x,z in loop]
    lo_x=min(x for x,z in points);hi_x=max(x for x,z in points)
    lo_z=min(z for x,z in points);hi_z=max(z for x,z in points)
    scale=min(2.925/(hi_x-lo_x),.232/(hi_z-lo_z))
    if scale*(hi_z-lo_z)<.115:raise ValueError("sign cannot fit legibly")
    return [(g, [[((x+dx-(lo_x+hi_x)/2)*scale,(z-lo_z)*scale-.116) for x,z in loop] for loop in g["loops"]]) for dx,g in placed]

def expanded(loop):
    out=[]
    # TTF contours: occupied region is on the right; outward is left, including holes.
    for i,(x,z) in enumerate(loop):
        a=loop[i-1];b=loop[(i+1)%len(loop)]
        def left(dx,dz):
            n=math.hypot(dx,dz);return (-dz/n,dx/n)
        u=left(x-a[0],z-a[1]);v=left(b[0]-x,b[1]-z)
        denom=max(.45,1+u[0]*v[0]+u[1]*v[1])
        nx,nz=(u[0]+v[0])/denom,(u[1]+v[1])/denom
        n=max(1,math.hypot(nx,nz)/2)
        out.append((x+BEVEL*nx/n,z+BEVEL*nz/n))
    return out

def mesh(text):
    m=Mesh()
    def xyz(p,y):return (p[0],y,p[1])
    def cap_uv(p):return (.5+p[0]/WIDTH,.5+p[1]/HEIGHT)
    for g,loops in layout(text):
        outer=[expanded(loop) for loop in loops]
        front=[p for loop in loops for p in loop]
        back=[p for loop in outer for p in loop]
        for a,b,c in g["triangles"]:
            ps=[front[k] for k in (a,b,c)]
            m.triangle([xyz(p,-DEPTH/2) for p in ps],[cap_uv(p) for p in ps],"sign_face","sign")
            ps=[back[k] for k in (c,b,a)]
            m.triangle([xyz(p,DEPTH/2) for p in ps],[cap_uv(p) for p in ps],"sign_body","sign")
        for loop,extr in zip(loops,outer):
            for i,a in enumerate(loop):
                j=(i+1)%len(loop);b=loop[j];ea,eb=extr[i],extr[j]
                m.quad([xyz(a,-DEPTH/2),xyz(b,-DEPTH/2),xyz(eb,-DEPTH/2+BEVEL),xyz(ea,-DEPTH/2+BEVEL)],"sign_body","sign",((0,0),(1,0),(1,1),(0,1)))
                m.quad([xyz(ea,-DEPTH/2+BEVEL),xyz(eb,-DEPTH/2+BEVEL),xyz(eb,DEPTH/2),xyz(ea,DEPTH/2)],"sign_body","sign",((0,0),(1,0),(1,1),(0,1)))
    return m.tris
