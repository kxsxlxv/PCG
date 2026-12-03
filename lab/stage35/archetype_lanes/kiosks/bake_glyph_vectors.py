"""Authoring only: pinned OFL font → flattened contours → Blender scanfill.
Runtime compiler consumes the compact JSON; it needs neither TTF nor Blender.
Run: python bake_glyph_vectors.py FONT OUTPUT [--blender blender]
"""
import argparse, hashlib, json, math, subprocess, sys, tempfile
from pathlib import Path

SHA="1b5f2da6f4cadce4c05b9ecebe3a6fcd374eb95ae443605e799f4c3287978939"
ALPHABET="АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"

def extract(font_path):
    from fontTools.ttLib import TTFont
    from fontTools.pens.basePen import BasePen
    assert hashlib.sha256(font_path.read_bytes()).hexdigest()==SHA
    font=TTFont(font_path); gs=font.getGlyphSet(); cmap=font.getBestCmap()
    class Pen(BasePen):
        def __init__(self):
            super().__init__(gs);self.loops=[];self.current=[]
        def _moveTo(self,p):self.current=[tuple(p)]
        def _lineTo(self,p):
            if tuple(p)!=self.current[-1]:self.current.append(tuple(p))
        def _qCurveToOne(self,c,end):
            def split(a,b,c):
                # Max midpoint deviation; units ~4 mm at 0.21 m cap height.
                if math.hypot(b[0]-(a[0]+c[0])/2,b[1]-(a[1]+c[1])/2)<=45:
                    self._lineTo(c);return
                ab=((a[0]+b[0])/2,(a[1]+b[1])/2);bc=((b[0]+c[0])/2,(b[1]+c[1])/2)
                mid=((ab[0]+bc[0])/2,(ab[1]+bc[1])/2)
                split(a,ab,mid);split(mid,bc,c)
            split(self.current[-1],c,end)
        def _curveToOne(self,*a):raise ValueError("unexpected cubic")
        def _closePath(self):
            if self.current[0]==self.current[-1]:self.current.pop()
            self.loops.append([[round(x,3),round(y,3)] for x,y in self.current])
            self.current=[]
        def _endPath(self):raise ValueError("open outline")
    out=dict(source="Derived Cyrillic outlines, SIL OFL 1.1; see GLYPH_LICENSE.txt",
             sha256=SHA,units=font['head'].unitsPerEm,space_advance=gs[cmap[32]].width,glyphs={})
    for ch in ALPHABET:
        glyph=gs[cmap[ord(ch)]];p=Pen();glyph.draw(p)
        out["glyphs"][ch]=dict(advance=glyph.width,loops=p.loops)
    return out

def triangulate(src,dst):
    from mathutils import Vector
    from mathutils.geometry import tessellate_polygon
    data=json.loads(Path(src).read_text())
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for ch,g in data["glyphs"].items():
        loops=g["loops"];rs=[Vector((x,y,0)) for loop in loops for x,y in loop]
        def area(loop):return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(loop,loop[1:]+loop[:1]))/2
        def contains(loop,p):
            x,y=p;inside=False
            for a,b in zip(loop,loop[1:]+loop[:1]):
                if (a[1]>y)!=(b[1]>y) and x < a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
            return inside
        offsets=[];off=0
        for loop in loops:offsets.append(off);off+=len(loop)
        out=[]
        for i,outer in enumerate(loops):
            if area(outer)>0:continue
            ids=[i]+[j for j,hole in enumerate(loops) if area(hole)>0 and contains(outer,hole[0])]
            mapping=[offsets[j]+k for j in ids for k in range(len(loops[j]))]
            tri=tessellate_polygon([[Vector((x,y,0)) for x,y in loops[j]] for j in ids])
            for a,b,c in tri:
                a,b,c=mapping[a],mapping[b],mapping[c]
                if cross(rs[a],rs[b],rs[c])<0:b,c=c,b
                if cross(rs[a],rs[b],rs[c])==0:continue
                out.append([a,b,c])
        # Scanfill can use a long collinear edge across a T junction. Split
        # at every existing contour vertex so cap/side edges form a closed mesh.
        pending=out;out=[]
        while pending:
            t=pending.pop();split=False
            for k in range(3):
                a,b,c=t[k],t[(k+1)%3],t[(k+2)%3];u,v=rs[a],rs[b]
                for q,w in enumerate(rs):
                    if q in t:continue
                    if abs(cross(u,v,w))<.001 and (w-u).dot(w-v)<-.001:
                        pending.extend(([a,q,c],[q,b,c]));split=True;break
                if split:break
            if not split:out.append(t)
        want=abs(sum(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(loop,loop[1:]+loop[:1]))/2 for loop in loops))
        got=sum(cross(rs[a],rs[b],rs[c])/2 for a,b,c in out)
        assert abs(want-got)<max(.1,want*1e-6),(ch,want,got)
        g["triangles"]=out
    with Path(dst).open("x",encoding="utf8") as f:json.dump(data,f,ensure_ascii=False,separators=(",",":"))

if __name__=="__main__":
    if "--" in sys.argv:
        a=sys.argv[sys.argv.index("--")+1:];triangulate(*a)
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument("font",type=Path);p.add_argument("output",type=Path);p.add_argument("--blender",default="blender");a=p.parse_args()
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"outlines.json";src.write_text(json.dumps(extract(a.font),ensure_ascii=False),encoding="utf8")
            subprocess.run([a.blender,"-b","--python",str(Path(__file__).resolve()),"--",str(src),str(a.output.resolve())],check=True)
        assert a.output.is_file()
