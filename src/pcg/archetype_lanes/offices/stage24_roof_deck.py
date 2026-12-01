"""P3 shallow inset membrane deck within existing flat-roof height envelope.
Private office geometry only, existing roof material and semantic key.
Keep outer shell boundary and all apertures, leave economy Far byte-exact.
"""
from collections import Counter
from copy import deepcopy
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.massing import _flat
from .occupied_bridge import TIERS,volume,norm

def edges(tris):
    e=Counter((tuple(a),tuple(b)) for t in tris for a,b in zip(t,t[1:]+t[:1]))
    return {k:n-e[k[::-1]] for k,n in e.items() if n>e[k[::-1]]}

def tops(poly,z):
    fp=Footprint("p3-roof",list(poly.exterior.coords)[:-1],[list(h.coords)[:-1] for h in poly.interiors])
    sh=_flat(fp,1.)
    roles={s.id:s.role for s in sh.surfaces}
    return [tuple((sh.vertices[i][0],sh.vertices[i][1],z) for i in ids) for sid,ids in sh.triangles() if roles[sid]=="roof"]

def roof_deck(part,depth=.24,inset=.36):
    old=[tuple(tuple(v) for v in t) for t in part["triangles"]]
    heights={v[2] for t in old for v in t}
    if len(heights)!=1 or any(norm(t)[2]<.99999 for t in old):return None
    z=next(iter(heights))
    polys=[Polygon([(x,y) for x,y,_ in t]) for t in old]
    outer=unary_union(polys)
    if outer.geom_type!="Polygon" or not outer.is_valid or outer.interiors or outer.area<45:return None
    if abs(sum(p.area for p in polys)-outer.area)>1e-7:return None
    inner=outer.buffer(-inset,join_style=2)
    if inner.geom_type!="Polygon" or not inner.is_valid or inner.interiors or inner.area<.65*outer.area:return None
    ring=outer.difference(inner)
    if ring.geom_type!="Polygon" or len(ring.interiors)!=1:return None
    try:
        cap=tops(ring,z);deck=tops(inner,z-depth)
    except (ValueError,RuntimeError):return None
    # Inward-facing vertical closure. Derive directed deck boundary from the
    # actual cap triangulation rather than floating-point ring reconstruction.
    walls=[]
    for (a,b),count in edges(deck).items():
        if count!=1:return None
        A=(a[0],a[1],z);B=(b[0],b[1],z)
        walls.extend([(b,a,A),(b,A,B)])
    new=cap+deck+walls
    if edges(new)!=edges(old):return None
    if abs((volume(old)-volume(new))-inner.area*depth)>max(.0001,inner.area*depth*1e-7):return None
    if any(norm(t)[2]<-1e-7 for t in new):return None
    result=deepcopy(part)
    result["triangles"]=[[list(v) for v in t] for t in new]
    # Existing planar roof UVs; vertical coping interior uses metric Z.
    result["uv"]=[[[v[0],v[1]] if abs(norm(t)[2])>.5 else
                     [v[0] if abs(norm(t)[1])>abs(norm(t)[0]) else v[1],v[2]]
                   for v in t] for t in new]
    return result,dict(deck_area_m2=inner.area,depth_m=depth,inset_m=inset,delta_triangles=len(new)-len(old),removed_volume_m3=inner.area*depth)

def apply(recipes):
    if set(recipes)!=set(TIERS):raise ValueError("Complete tier set required")
    arch=recipes["Near"]["plan"]["architecture"]
    if any(recipes[t]["plan"]["architecture"]!=arch for t in TIERS):raise ValueError("Architecture tier drift")
    out=deepcopy(recipes);parts=recipes["Near"]["plan"]["parts"]
    top=max(v[2] for p in parts if p["kind"]=="shell" for t in p["triangles"] for v in t)
    # Reserve existing opening headroom, never lower the external wall.
    opening_top=max((o["z"]+o["height"] for f in arch["facades"] for o in f["openings"]),default=0.)
    depth=min(.24,top-opening_top-.08)
    if depth<.12:return out,dict(decision="skip: insufficient top clearance")
    candidates=[p for p in parts if p["role"]=="roof" and p["kind"]=="shell" and all(abs(v[2]-top)<1e-8 for t in p["triangles"] for v in t)]
    if len(candidates)!=1:return out,dict(decision="skip: unsupported roof partition")
    p=candidates[0]
    if any([q for q in recipes[t]["plan"]["parts"] if q["module"]==p["module"]]!=[p] for t in TIERS):return out,dict(decision="skip: roof tier drift")
    # Do not recess a roof supporting existing modules, even if inferred.
    footprint=unary_union([Polygon([(x,y) for x,y,_ in t]) for t in p["triangles"]])
    for q in parts:
        if q["kind"]=="shell":continue
        vs=[v for t in q["triangles"] for v in t]
        if max(v[2] for v in vs)>top-depth and min(v[2] for v in vs)<=top+.01:
            from shapely.geometry import MultiPoint
            if MultiPoint([(v[0],v[1]) for v in vs]).convex_hull.intersects(footprint.buffer(-.36,join_style=2)):
                return out,dict(decision="skip: roof occupied or adjacent trim")
    r=roof_deck(p,depth)
    if r is None:return out,dict(decision="skip: no exact boundary-preserving roof deck")
    new,report=r
    if not 0<report["delta_triangles"]<=72:return out,dict(decision="skip: incremental triangle budget")
    for t,cap in (("Near",2200),("Lite",733)):
        if sum(len(q["triangles"]) for q in recipes[t]["plan"]["parts"])+report["delta_triangles"]>cap:
            return deepcopy(recipes),dict(decision="skip: tier budget")
        pp=out[t]["plan"]["parts"];j=next(i for i,q in enumerate(pp) if q["module"]==p["module"]);pp[j]=deepcopy(new)
    return out,dict(decision="recessed",module=p["module"],top_m=top,**report,far_unchanged=True,source="inferred flat membrane deck")
