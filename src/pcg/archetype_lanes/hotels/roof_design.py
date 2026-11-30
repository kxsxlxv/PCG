"""A02 flat-roof composition using existing roof_box modules.
No new material/ABI, no modification of the primary shell. Furniture is an
inferred addition only: no observed-height violation. Party edges never grow
an invented shared wall. A ring is either geometrically valid or omitted.
"""
import math
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union


def _miter_strips(ring, width, solid):
    n=len(ring)
    normals=[]
    for a,b in zip(ring,ring[1:]+ring[:1]):
        length=math.dist(a,b)
        if length<.08:return None
        normals.append((-(b[1]-a[1])/length,(b[0]-a[0])/length))
    inner=[]
    for i,p in enumerate(ring):
        a,b=normals[i-1],normals[i]
        denom=1+sum(x*y for x,y in zip(a,b))
        if denom<.13:return None
        dx,dy=(width*(a[k]+b[k])/denom for k in range(2))
        if math.hypot(dx,dy)>width*4:return None
        inner.append((p[0]+dx,p[1]+dy))
    strips=[]
    for i,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
        q=Polygon([a,b,inner[(i+1)%n],inner[i]])
        if (not q.is_valid or not q.exterior.is_ccw or q.area<.01
                or not solid.buffer(2e-7).covers(q)):
            return None
        strips.append(q)
    if sum(g.area for g in strips)-unary_union(strips).area>1e-6:return None
    return strips


def flat_roof_modules(spec, footprint):
    if spec["roof"]!="flat" or spec["observed_height"]:
        return []
    solid=footprint.polygon();eave=spec["eave_m"];kind=spec["archetype"]
    if kind=="family_inn":return []
    party=set(map(tuple,spec.get("party_edges",())))
    modules=[];placed=[]
    height=.58 if kind in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery") else .42
    def emit(poly,label,z,Z,secondary,assembly):
        corners=list(orient(poly,1.).exterior.coords)[:-1]
        assert len(corners)==4
        modules.append(dict(id=f"{footprint.building_id}:a02:roof:{label}:{len(modules)}",kind=label,
            corners=corners,z=z,Z=Z,material="concrete",secondary=secondary,assembly=assembly))
        placed.append(poly)
    for ri,ring in enumerate((footprint.exterior,*footprint.holes)):
        strips=None
        for width in (.23,.18,.12):
            strips=_miter_strips(ring,width,solid)
            if strips is not None:break
        if strips is None:continue
        for i,q in enumerate(strips):
            if (ri,i) in party:continue
            if any(q.intersection(x).area>1e-7 for x in placed):continue
            emit(q,"parapet",eave-.025,eave+height,False,f"a02:01:roof:parapet:{ri}")
    # Place coherent core+plant groups along longest facade axis, using only
    # the actual usable roof interior. Refuse collisions and small roofs.
    a,b=max(zip(footprint.exterior,footprint.exterior[1:]+footprint.exterior[:1]),key=lambda e:math.dist(*e))
    L=math.dist(a,b);tx,ty=(b[0]-a[0])/L,(b[1]-a[1])/L;nx,ny=-ty,tx
    safe=solid.buffer(-1.05,join_style=2)
    if safe.is_empty:return modules
    def pos(u,v):return (a[0]+u*tx+v*nx,a[1]+u*ty+v*ny)
    def uv(p):return ((p[0]-a[0])*tx+(p[1]-a[1])*ty,(p[0]-a[0])*nx+(p[1]-a[1])*ny)
    coords=[uv(p) for p in footprint.exterior];lo,hi=min(u for u,v in coords),max(u for u,v in coords)
    v0,v1=min(v for u,v in coords),max(v for u,v in coords)
    def rectangle(u,v,w,d):return Polygon([pos(u+x,v+y) for x,y in ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))])
    def group(u,v,sign):
        large=solid.area>=900
        core=rectangle(u,v,5.2 if large else 3.8,3.1 if large else 2.4)
        plant=rectangle(u+sign*(4.15 if large else 3.1),v,2.4 if large else 1.8,1.7 if large else 1.3)
        plant2=rectangle(u+sign*(7.0 if large else 5.25),v,2.4 if large else 1.8,1.7 if large else 1.3)
        return core,plant,plant2
    us=[lo+(i+.5)*(hi-lo)/max(1,math.ceil((hi-lo)/2)) for i in range(max(1,math.ceil((hi-lo)/2)))]
    vs=[v0+(i+.5)*(v1-v0)/max(1,math.ceil((v1-v0)/2)) for i in range(max(1,math.ceil((v1-v0)/2)))]
    # Deterministic preferred location around the rear quarter; alternate
    # signs, spread large roof groups instead of repeating a central strip.
    targets=[lo+(hi-lo)*q for q in ([.28,.72] if solid.area>1400 else [.5])]
    for index,target in enumerate(targets):
        candidates=sorted(((u,v,sign) for u in us for v in vs for sign in (-1,1)),
            key=lambda t:((t[0]-target)**2+(t[1]-(v0+.66*(v1-v0)))**2,t[0],t[1],t[2]))
        for u,v,sign in candidates:
            cluster=group(u,v,sign)
            if any(not safe.covers(q) for q in cluster):continue
            if any(q.buffer(.35).intersects(x) for q in cluster for x in placed):continue
            assembly=f"a02:03:roof:core:{index}"
            emit(cluster[0],"core",eave-.025,eave+(1.45 if solid.area>=900 else 1.25),False,assembly)
            for k,q in enumerate(cluster[1:]):
                emit(q,"equipment",eave-.025,eave+.70,True,f"a02:20:roof:plant:{index}")
                modules[-1]["requires_assemblies"]=[assembly]
            break
    return modules
