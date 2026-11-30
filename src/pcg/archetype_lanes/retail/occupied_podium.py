"""Research-only occupied retail podium shell. NOT routed into Adapter V1.

Coordinates are local metric OSM polygon rings, not a reconstruction.
The lower occupied storeys retain the whole ground polygon. Upper
occupied storeys use a contained inset polygon. No invented observed
building:part, no party-wall change, no pitched roof substitution.
"""
from collections import Counter
import math
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

def cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def rings(poly):
    return [list(r.coords)[:-1] for r in (poly.exterior,*poly.interiors)]

def rounded(p):
    return tuple(round(float(x),8) for x in p)

def face_tris(poly,z,up):
    result=[]
    for tri in constrained_delaunay_triangles(poly).geoms:
        pts=list(tri.exterior.coords)[:-1]
        if len(pts)!=3 or tri.area<1e-10:
            raise ValueError("Degenerate cap triangle")
        if (cross(*pts)>0)!=up:pts.reverse()
        result.append(tuple(rounded((*p,z)) for p in pts))
    return result

def walls(poly,z,Z):
    result=[]
    for ring in rings(orient(poly,sign=1.)):
        for a,b in zip(ring,ring[1:]+ring[:1]):
            x,y,X,Y=[rounded(p) for p in ((*a,z),(*b,z),(*a,Z),(*b,Z))]
            result.extend([(x,y,Y),(x,Y,X)])
    return result

def volume(triangles):
    return math.fsum((a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6. for a,b,c in triangles)

def audit(parts,base,upper,split,top):
    triangles=[t for ts in parts.values() for t in ts]
    directed=Counter((a,b) for t in triangles for a,b in zip(t,t[1:]+t[:1]))
    for (a,b),n in directed.items():
        if a==b or n!=1 or directed[(b,a)]!=1:
            raise ValueError("Open, nonmanifold or inconsistently oriented shell")
    for t in triangles:
        a,b,c=t
        u=[y-x for x,y in zip(a,b)];v=[y-x for x,y in zip(a,c)]
        area=.5*math.sqrt(sum((u[i]*v[j]-u[j]*v[i])**2 for i,j in ((0,1),(1,2),(2,0))))
        if area<1e-8:raise ValueError("Degenerate shell triangle")
    from shapely.ops import unary_union
    errors={}
    for role,expected in (("base",base),("terrace",base.difference(upper)),("roof",upper)):
        polys=[Polygon([p[:2] for p in t]) for t in parts[role]]
        combined=unary_union(polys)
        err=max(combined.symmetric_difference(expected).area,sum(p.area for p in polys)-combined.area)
        errors[role]=err
        if err>max(1e-6,base.area*1e-8):raise ValueError("Cap coverage drift")
    v=volume(triangles);expected=base.area*split+upper.area*(top-split)
    if abs(v-expected)>max(1e-5,expected*1e-8):raise ValueError("Signed volume mismatch")
    if min(p[2] for t in triangles for p in t)!=0 or abs(max(p[2] for t in triangles for p in t)-top)>1e-7:
        raise ValueError("Height mismatch")
    return dict(triangles=len(triangles),volume_m3=v,expected_volume_m3=expected,
                coverage_error_m2=errors,manifold=True)

def prototype(case):
    """Return research shell or None when GIS constraints do not permit it."""
    if case.get("use")!="retail" or case.get("archetype") not in ("mall_service_box","glass_shopping_centre"):
        return None
    if case["floors"]<2 or case["roof"]!="flat" or case["party_edges"]:
        return None
    if case.get("geo",{}).get("observations_osm",{}).get("building:part"):
        return None
    base=orient(Polygon(case["footprint"]["exterior"],case["footprint"]["holes"]),sign=1.)
    if not base.is_valid or base.area<500:return None
    top=float(case["top_m"]);floors=int(case["floors"]);pitch=top/floors
    if abs(case["eave_m"]-top)>1e-6 or pitch<2.8:return None
    # Podium keeps at least one full storey. The tall glass centre
    # receives a two-storey commercial plinth, not a rooftop decoration.
    lower_floors=min(2,floors-1) if case["archetype"]=="glass_shopping_centre" else floors-1
    split=lower_floors*pitch
    # Metric inset respects concavities and courtyard rings. A fragmented
    # upper footprint is rejected rather than replacing it with a rectangle.
    nominal=min(3.2,max(1.3,math.sqrt(base.area)*.065))
    upper=None;inset=None
    for d in (nominal,nominal*.8,nominal*.6):
        candidate=base.buffer(-d,join_style=2)
        if candidate.geom_type!="Polygon" or not candidate.is_valid or candidate.is_empty:continue
        if not .38<=candidate.area/base.area<=.83:continue
        if not base.contains(candidate) or base.boundary.distance(candidate.boundary)<.5:continue
        upper=orient(candidate,sign=1.);inset=d;break
    if upper is None:return None
    terrace=base.difference(upper)
    if not terrace.is_valid or terrace.geom_type not in ("Polygon","MultiPolygon"):return None
    parts={"base":face_tris(base,0.,False),"podium_walls":walls(base,0.,split),
           "terrace":face_tris(terrace,split,True),"upper_walls":walls(upper,split,top),
           "roof":face_tris(upper,top,True)}
    report=audit(parts,base,upper,split,top)
    if report["triangles"]>300:return None
    return dict(id=case["building_id"],archetype=case["archetype"],
        source="inferred occupied massing research; no observed building parts claimed",
        base_area_m2=base.area,upper_area_m2=upper.area,terrace_area_m2=terrace.area,
        lower_floors=lower_floors,upper_floors=floors-lower_floors,top_m=top,
        split_m=split,inset_m=inset,base_rings=rings(base),upper_rings=rings(upper),
        parts=parts,audit=report)
