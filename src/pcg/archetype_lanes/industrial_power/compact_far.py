"""Experimental A07 compact Far: planar multi-bay sections and continuous posts.
No change to the default generator or the PCG2 layout. Requires V-repeat sampler.
"""
from .geometry import (Mesh,Primitive,Vertex,generate,beam,shell,polar,radius_slope,
                       panel_levels,structural_levels,unit,add,TAU)
from .far_cutout import card,ROLE,mask_base,mip_chain,SIZE
import math

def bounded(q,H):
    zs=[v.position[2] for t in q.triangles for v in t]
    lo,hi=min(zs),max(zs)
    if lo>=-1e-9 and hi<=H+1e-9:return q
    a,b=max(0.,lo),min(H,hi)
    f=(b-a)/(hi-lo)
    if f<=0:raise ValueError("compact member bounds")
    return Primitive(q.role,q.name,tuple(tuple(Vertex((v.position[0],v.position[1],a+(v.position[2]-lo)*f),
        unit((v.normal[0],v.normal[1],v.normal[2]/f)),v.uv) for v in t) for t in q.triangles))

def section(name,a,b,c,d,repeats):
    q=card(name,a,b,c,d)
    return Primitive(ROLE,name,tuple(tuple(Vertex(v.position,v.normal,(v.uv[0],v.uv[1]*repeats))
                                for v in tri) for tri in q.triangles))

def compact_candidate(p, *, refined=False):
    f=p.spec.family; H=p.spec.height; R=p.spec.diameter/2
    if f not in ("CT02","CH03"):raise ValueError("compact family")
    base=generate(p,"Far"); steel="a07_ind_steel"
    prim=[]
    if f=="CT02":
        N=p.bays; w=R*.023; ts=panel_levels(p.intake,.4,1.,max(3,p.levels-2))
        spans=(p.intake,.4,1.)
        def node(t,j):return polar(radius_slope(p,t)[0]+w*.60,TAU*(j%N)/N,H*t)
        # Main cladding and basin exact; crown paint is still on the cladding.
        # Remove distant raised flashing, fill perimeter and minor fill slats.
        prim=[q for q in base.primitives if q.name.startswith(("cladding/","basin/","support/")) or q.name in ("fill_slats/0","fill_slats/2","fill_slats/4")]
    else:
        N=4;w=R*.075;ts=structural_levels(0.,.90,p.levels,(.20,));spans=(0.,.20,.90)
        def node(t,j):return polar(radius_slope(p,t)[0],TAU*(j%N)/N,H*t)
        prim=[q for q in base.primitives if q.name.startswith(("shoe/","pedestal/"))]
        rr=R*(.20 if p.flues==1 else .135)
        offsets=(0.,) if p.flues==1 else (-R*.17,R*.17)
        # Preserve both open bores, radius, height; six sides per Far flue.
        for j,dx in enumerate(offsets):
            for q in shell(f"flue/{j}",steel,"a07_ind_inner",((0.,rr,0.),(H,rr,0.)),6,max(.025,rr*.08),rr):
                prim.append(Primitive(q.role,q.name,tuple(tuple(Vertex(add(v.position,(dx,0.,0.)),v.normal,v.uv)
                    for v in tri) for tri in q.triangles)))
    for j in range(N):
        for k,(a,b) in enumerate(zip(spans,spans[1:])):
            lo,right=node(a,j),node(a,j+1); hi,hi_right=node(b,j),node(b,j+1)
            start=lo
            if f=="CH03" and k==0:
                shoe=min(H*ts[1]*.25,w)
                start=(lo[0],lo[1],shoe)
                lo=(lo[0],lo[1],shoe+w);right=(right[0],right[1],shoe+w)
            # One closed beam per straight profile section; retain the profile kink.
            prim.append(bounded(beam(f"compact_post/{j}/{k}",steel,start,hi,w,3),H))
            count=sum(a-1e-10<=t<b-1e-10 for t in ts)
            if count<1:raise AssertionError("section bays")
            prim.append(section(f"compact_card/{j}/{k}",lo,right,hi_right,hi,count))
    if refined and f=="CT02":
        # Lightweight outward-facing skirt at the intake edge. No aperture cap.
        # Maintain the original lower belt centreline and width.
        for j in range(N):
            a,b=node(p.intake,j),node(p.intake,j+1)
            dz=w*.425
            q=card(f"intake_belt/{j}",add(a,(0.,0.,-dz)),add(b,(0.,0.,-dz)),
                   add(b,(0.,0.,dz)),add(a,(0.,0.,dz)))
            prim.append(Primitive(steel,q.name,q.triangles))
    return Mesh(f,"Far",tuple(prim))

def compact_mask(f, *, refined=False):
    if f not in ("CT02","CH03"):raise ValueError("compact mask family")
    # Repeat along V; the upper belt becomes the adjacent lower belt at seams.
    # CT02 uses proven V2 coverage and its native opacity boost. CH03 limits
    # coarse coverage to avoid heavy knots seen in the last native test.
    base=mask_base("hybrid")
    if f=="CT02":return mip_chain(base,SIZE,mode="hybrid")
    levels=list(mip_chain(base,SIZE))
    for i,level in enumerate(levels):
        n=SIZE>>i
        if n in (16,8):
            levels[i]=bytes(max(level[y*n+x],200 if min(abs(x-y),n-1-y)==0 else 0)
                            for y in range(n) for x in range(n))
    if refined:
        # Intermediate 4px footprint: retain the diagonal, not an opaque
        # horizontal knot. Keep the 8/16px levels and the base unchanged.
        i=6;n=SIZE>>i
        levels[i]=bytes(max(levels[i][y*n+x],175 if x==y else 96 if y==n-1 else 0)
                        for y in range(n) for x in range(n))
    return tuple(levels)
