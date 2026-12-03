"""Experimental Far cutout lane, not default generate() and not native acceptance.
Cards are fixed in the actual frame planes, never camera-facing.
Existing PCG2 wire is unchanged. Open cards intentionally separate from solid topology.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import struct
from .geometry import (Mesh, Plan, Primitive, Vertex, generate, panel_levels,
                       structural_levels, radius_slope, polar, sub, cross, unit, TAU)

ROLE="a07_ind_cutout"
MODES=("hybrid","panel")
SIZE=256

@dataclass(frozen=True)
class CutoutResult:
    mesh: Mesh
    reference_triangles: int
    removed_triangles: int
    cards: int
    mode: str

def card(name, a,b,c,d):
    # Diagonal from (0,0) to (1,1) is precisely the triangulation diagonal.
    # This preserves the straight brace centerline in a tapered trapezoid.
    pts=(a,b,c,d); uv=((0.,0.),(1.,0.),(1.,1.),(0.,1.))
    n=unit(cross(sub(b,a),sub(c,a)))
    # One analytic plane normal, same float32 bits at shared edge.
    if abs(sum(x*y for x,y in zip(n,sub(d,a))))>1e-8:
        raise ValueError("nonplanar cutout")
    v=tuple(Vertex(pt,n,st) for pt,st in zip(pts,uv))
    return Primitive(ROLE,name,((v[0],v[1],v[2]),(v[0],v[2],v[3])))

def far_candidate(p:Plan, mode="hybrid")->CutoutResult:
    if p.spec.family not in ("CT02","CH03") or mode not in MODES:
        raise ValueError("cutout family/mode")
    base=generate(p,"Far"); H=p.spec.height; R=p.spec.diameter/2
    tower=p.spec.family=="CT02"
    if tower:
        N=p.bays; w=R*.023
        ts=panel_levels(p.intake,.4,1.,max(3,p.levels-2))
        def node(t,j): return polar(radius_slope(p,t)[0]+w*.60,TAU*(j%N)/N,H*t)
    else:
        N=4; w=R*.075
        ts=structural_levels(0.,.90,p.levels,(.20,))
        def node(t,j): return polar(radius_slope(p,t)[0],TAU*(j%N)/N,H*t)
    # Preserve main legs on CH03 in both candidates. CT02 panel candidate
    # additionally replaces external ribs but retains base supports.
    def replace(name):
        if name.startswith(("brace/","cross/")): return True
        if name.startswith("belt/"): return not name.endswith("/0")
        return tower and mode=="panel" and name.startswith("rib/")
    removed=[q for q in base.primitives if replace(q.name)]
    kept=[q for q in base.primitives if not replace(q.name)]
    cards=[]
    for j in range(N):
        for k,(a,b) in enumerate(zip(ts,ts[1:])):
            lo=node(a,j); right=node(a,j+1)
            if not tower and k==0:
                # Match original brace start above the vertical shoe.
                shoe=min(H*b*.25,w)
                lo=(lo[0],lo[1],shoe+w); right=(right[0],right[1],shoe+w)
            cards.append(card(f"cutout/{j}/{k}",lo,right,node(b,j+1),node(b,j)))
    mesh=Mesh(base.family,"Far",tuple(kept+cards))
    removed_triangles=sum(len(q.triangles) for q in removed)
    if mesh.triangles!=base.triangles-removed_triangles+2*len(cards):
        raise AssertionError("triangle ledger")
    return CutoutResult(mesh,base.triangles,removed_triangles,len(cards),mode)

def mask_at(u,v,mode):
    """Fixed shared pattern; widths normalized to the actual tapered bay.
    Upper belt on each panel retains the Near visual rhythm.
    Panel mode adds edge ribs; hybrid retains the real ribs.
    """
    if mode not in MODES: raise ValueError("mode")
    return abs(u-v)<.025 or v>.977 or (mode=="panel" and (u<.018 or u>.982))

def mask_base(mode,size=SIZE):
    if size<32 or size&(size-1): raise ValueError("power of two")
    # 4x4 box supersampling like Stage17. V up; native PCG2 UV readback uses matching DDS row order.
    return bytes(round(255*sum(mask_at((x+(a+.5)/4)/size,(y+(b+.5)/4)/size,mode)
                       for a in range(4) for b in range(4))/16)
                 for y in range(size) for x in range(size))

def coverage(a): return sum(x>=128 for x in a)/len(a)

def mip_chain(base,size, *, mode=None):
    if len(base)!=size*size: raise ValueError("mask dimensions")
    if mode is not None and mode not in MODES: raise ValueError("mode")
    target=coverage(base); levels=[base]; src=[x/255 for x in base]; n=size
    while n>1:
        m=n//2
        src=[sum(src[(2*y+j)*n+2*x+i] for j in range(2) for i in range(2))/4
             for y in range(m) for x in range(m)]
        n=m
        # Choose scalar minimizing threshold coverage error. Never feed scaled
        # values into the next level. Tiny mips are quantization-limited.
        thresholds=sorted(set((127.5/255)/x for x in src if x>0))
        choices=[1.]+[min(64.,k*(1+1e-8)) for k in thresholds if k<=64.]
        def error(k):
            count=sum(x*k>=127.5/255 for x in src)
            return abs(count/len(src)-target),abs(k-1.)
        # Histogram of box-filtered samples keeps this bounded for 256².
        from collections import Counter
        hist=Counter(src)
        def fast_error(k):
            return abs(sum(c for x,c in hist.items() if x*k>=127.5/255)/len(src)-target),abs(k-1.)
        k=min(choices,key=fast_error)
        alpha=bytes(round(255*min(1.,x*k)) for x in src)
        # Native V1 at 600m loses braces despite global coverage correction.
        # Keep their connected centerline at coarse mips; preserve a soft
        # one-texel shoulder for bilinear/trilinear filtering. Do not feed
        # this intentional inflation back into subsequent box filtering.
        if mode is not None and 4<=n<=16:
            alpha=bytes(max(alpha[y*n+x],coarse_floor(x,y,n,mode))
                        for y in range(n) for x in range(n))
        levels.append(alpha)
    return tuple(levels)

def coarse_floor(x,y,n,mode):
    """Minimum connected alpha footprint in texels, not a solid billboard."""
    distance=min(abs(x-y),n-1-y)
    if mode=="panel": distance=min(distance,x,n-1-x)
    return 255 if distance==0 else (96 if distance==1 else 0)

def dds(levels,size):
    """Legacy uncompressed BGRA8 DDS, explicit full mip chain.
    RGB remains constant through transparent texels to avoid dark fringes.
    PCG2 direct UV convention: DDS row zero corresponds to v=0.
    V1 reversed rows and native frames showed reversed diagonals and bottom belts.
    """
    if len(levels)!=int(math.log2(size))+1: raise ValueError("mip count")
    header=[124,0x1|0x2|0x4|0x8|0x1000|0x20000,size,size,size*4,0,len(levels)]+[0]*11+[32,0x41,0,32,0xff0000,0xff00,0xff,0xff000000,0x1000|0x8|0x400000,0,0,0,0]
    rows=[]
    for i,level in enumerate(levels):
        n=size>>i
        if len(level)!=n*n: raise ValueError("mip size")
        rows.extend(bytes((91,89,85,level[y*n+x])) for y in range(n) for x in range(n))
    return b"DDS "+struct.pack("<31I",*header)+b"".join(rows)
