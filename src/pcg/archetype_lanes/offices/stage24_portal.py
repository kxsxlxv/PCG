"""Stage24 P2 private portal study on occupied office release.
Re-profile the existing closed canopy rather than add repeated geometry.
No aperture, wall, roof, semantic key or triangle-count changes.
"""
from copy import deepcopy
from shapely.geometry import Polygon, MultiPoint, box
from .stage24_facades import TIERS, frame, rect
from .occupied_bridge import volume

def extents(part,f):
    a,t,n=frame(f)
    uv=[];depth=[]
    for tri in part["triangles"]:
        for x,y,z in tri:
            dx=x-a[0];dy=y-a[1]
            uv.append((dx*t[0]+dy*t[1],z));depth.append(dx*n[0]+dy*n[1])
    return (min(x for x,z in uv),min(z for x,z in uv),max(x for x,z in uv),max(z for x,z in uv)),(min(depth),max(depth))

def footprint(part):
    return MultiPoint([(v[0],v[1]) for tri in part["triangles"] for v in tri]).convex_hull

def height(part):
    z=[v[2] for tri in part["triangles"] for v in tri]
    return min(z),max(z)

def reprofile(recipes,spec):
    if set(recipes)!=set(TIERS):raise ValueError("Missing complete LOD set")
    old=recipes["Near"]["plan"];arch=old["architecture"]
    if any(recipes[t]["plan"]["architecture"]!=arch for t in TIERS):raise ValueError("LOD aperture drift")
    entries=[(f,o) for f in arch["facades"] for o in f["openings"] if o["role"]=="door" and o["floor"]==0 and not f["party"] and not f["courtyard"]]
    if len(entries)!=1:return deepcopy(recipes),dict(decision="skip: no unique existing entrance")
    f,door=entries[0];a,t,n=frame(f)
    canopies=[]
    for tier in TIERS:
        cand=[]
        for part in recipes[tier]["plan"]["parts"]:
            if part["role"]!="canopy" or part["kind"]!="detail":continue
            q,d=extents(part,f)
            if q[0]<=door["u"]+1e-5 and q[2]>=door["u"]+door["width"]-1e-5 and abs(q[1]-door["z"]-door["height"]-.045)<1e-4 and abs(d[0]+.02)<1e-4:
                cand.append(part)
        if len(cand)!=1:return deepcopy(recipes),dict(decision="skip: ambiguous canopy")
        canopies.append(cand[0])
    if not all(p==canopies[0] for p in canopies):return deepcopy(recipes),dict(decision="skip: inconsistent canopy tiers")
    part=canopies[0];q,d=extents(part,f);u,z,U,Z=q;back,front=d
    if len(part["triangles"])!=12 or not .07<=u<U<=f["length"]-.07 or Z>f["Z"] or Z-z<.12 or front<.6:
        return deepcopy(recipes),dict(decision="skip: nonstandard original canopy")
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in spec.get("obstacles",[])]
    host=Polygon(spec["footprint"]["exterior"],spec["footprint"].get("holes",[]))
    if not host.is_valid or any(not p.is_valid for p in obs):raise ValueError("Invalid GIS envelope")
    def xy(x,y):return (a[0]+t[0]*x+n[0]*y,a[1]+t[1]*x+n[1]*y)
    # A thin front edge with a deeper overhang, continuously attached along
    # the original rear. Keep side supports and existing entry void unchanged.
    # Limit unsupported cantilever to 2.15m, never shift an existing window.
    for depth in (min(2.15,front+.55),min(2.0,front+.30),front):
        envelope=Polygon([xy(u,.002),xy(U,.002),xy(U,depth),xy(u,depth)])
        if host.intersection(envelope).area>1e-7 or any(p.intersection(envelope).area>1e-7 for p in obs):continue
        if any(rect(o).buffer(.035).intersects(box(u,z,U,Z)) for o in f["openings"]):continue
        collision=False
        for tier in TIERS:
            for other in recipes[tier]["plan"]["parts"]:
                if other["module"]==part["module"] or other["kind"]=="shell":continue
                lo,hi=height(other)
                if min(hi,Z)-max(lo,z)>1e-5 and footprint(other).intersection(envelope).area>1e-7:
                    collision=True;break
            if collision:break
        if collision:continue
        def vertex(v):
            x,y,h=v;dx=x-a[0];dy=y-a[1]
            lateral=dx*t[0]+dy*t[1];olddepth=dx*n[0]+dy*n[1]
            k=max(0.,min(1.,(olddepth-back)/(front-back)))
            nd=back+k*(depth-back)
            # Top slopes down towards front, flat soffit retains head clearance.
            nh=z+(h-z)*(1-.48*k)
            xx,yy=xy(lateral,nd)
            return [xx,yy,nh]
        new=deepcopy(part)
        new["triangles"]=[[vertex(v) for v in tri] for tri in part["triangles"]]
        new["uv"]=[[[v[0],v[1]] for v in tri] for tri in new["triangles"]]
        if volume(new["triangles"])<=1e-6:raise ValueError("Nonpositive canopy volume")
        out=deepcopy(recipes)
        for tier in TIERS:
            parts=out[tier]["plan"]["parts"]
            j=next(i for i,p in enumerate(parts) if p["module"]==part["module"])
            parts[j]=deepcopy(new)
        return out,dict(decision="reprofiled",module=part["module"],door=door["id"],depth_before=front,depth_after=depth,
                        fascia_back=Z-z,fascia_front=(Z-z)*.52,triangle_delta=0,source="inferred architectural prior")
    return deepcopy(recipes),dict(decision="skip: clearance or structure")
