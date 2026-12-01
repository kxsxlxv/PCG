"""A01 opaque roof furniture under Adapter V1, no shared changes.

Observed maximum height is immutable. A real upstand above an observed flat
roof needs a coordinated occupied shell/top accounting change, not fake trim.
Only inferred-height cases can receive above-shell inferred furniture.
"""
import math
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

def modules(spec,footprint,layout,archetype,shell,actual_roof,obstacles):
    if actual_roof!="flat" or spec["observed_height"]:
        return []
    poly=footprint.polygon()
    eave=spec["eave_m"]
    rows=[];occupied=[]
    def record(kind,corners,height,assembly,secondary=False):
        shape=Polygon(corners)
        if not shape.is_valid or shape.area<.01 or not poly.buffer(1e-7).covers(shape):
            return False
        if any(shape.intersection(p).area>1e-7 for p in occupied):
            return False
        if any(shape.intersection(p).area>1e-7 for p in obstacles):
            return False
        ring=list(orient(shape,sign=1.).exterior.coords)[:-1]
        if len(ring)!=4:
            return False
        rows.append(dict(id=f"{footprint.building_id}:a01:roof:{kind}:{len(rows)}",
            kind=kind,corners=ring,z=eave-.035,Z=eave+height,
            material="concrete",secondary=secondary,assembly=assembly))
        occupied.append(shape)
        return True

    # Complete mitered upstand on suitable convex, non-party roof. Avoid
    # fragments on complex GIS polygons, holes and party edges.
    ring=list(orient(poly,sign=1.).exterior.coords)[:-1]
    if not footprint.holes and not any(f.party for f in layout.facades) and 4<=len(ring)<=16 and poly.convex_hull.area-poly.area<1e-6:
        normals=[]
        for a,b in zip(ring,ring[1:]+ring[:1]):
            l=math.dist(a,b)
            if l<.8:
                break
            normals.append((-(b[1]-a[1])/l,(b[0]-a[0])/l))
        if len(normals)==len(ring):
            inner=[]
            for i,(x,y) in enumerate(ring):
                a,b=normals[i-1],normals[i]
                k=1+a[0]*b[0]+a[1]*b[1]
                if k<.25:
                    break
                inner.append((x+.24*(a[0]+b[0])/k,y+.24*(a[1]+b[1])/k))
            if len(inner)==len(ring):
                inner_poly=Polygon(inner)
                strips=[Polygon([ring[i],ring[(i+1)%len(ring)],inner[(i+1)%len(ring)],inner[i]]) for i in range(len(ring))]
                if inner_poly.is_valid and inner_poly.area>poly.area*.75 and poly.covers(inner_poly) and all(p.is_valid and poly.buffer(1e-7).covers(p) for p in strips):
                    combined=unary_union(strips)
                    if abs(sum(p.area for p in strips)-combined.area)<1e-6 and combined.symmetric_difference(poly.difference(inner_poly)).area<1e-6:
                        for p in strips:
                            if not record("parapet",list(p.exterior.coords)[:-1],.62,"a01-04-roof-parapet"):
                                rows.clear();occupied.clear();break

    # Use the long building axis and a deterministic search for a supported
    # equipment cluster. No fake skylights/glass, no roof rooms or storeys.
    a,b=max(zip(ring,ring[1:]+ring[:1]),key=lambda v:math.dist(*v))
    l=math.dist(a,b);tx,ty=(b[0]-a[0])/l,(b[1]-a[1])/l
    cx,cy=poly.representative_point().coords[0]
    safe=poly.buffer(-.95)
    def candidate(x,y,w,d):
        return [(x+tx*u-ty*v,y+ty*u+tx*v) for u,v in
            ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
    core=None
    for offset in (0.,-2.5,2.5,-5.,5.,-7.5,7.5):
        x,y=cx+offset*tx,cy+offset*ty
        corners=candidate(x,y,3.4,2.8)
        if safe.covers(Polygon(corners)) and record("core",corners,1.35,"a01-03-roof-core"):
            core=(x,y);break
    if core is not None:
        count=min(3,max(1,int(poly.area//220)))
        for j in range(count):
            for sign in (1,-1):
                off=sign*(3.25+j*2.15)
                x,y=core[0]+off*tx,core[1]+off*ty
                corners=candidate(x,y,1.65,1.15)
                if safe.covers(Polygon(corners)) and record("equipment",corners,.65,f"a01-06-roof-plant-{j}"):
                    break
    return rows
