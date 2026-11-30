"""A01 candidate occupied section research — not Adapter V1 activation.

Nested non-overlapping vertical occupancy bands. No new shell, exporter,
semantic or native path is selected here. Await coordinator section contract.
"""
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

ELIGIBLE=frozenset(("stacked_frame","horizontal_terraces","sectional_entrances"))

def propose(footprint, archetype_id, floors, eave, party=(), observations=None):
    """Return explicit inferred sections or abstention, preserving base and top.

    Restrict initial research to simple, supported footprints. Observed parts,
    courtyards or party walls are not guessed away. Every upper plate lies
    wholly on the lower plate and retains sufficient usable depth.
    """
    observations=observations or {}
    if archetype_id not in ELIGIBLE or floors<8 or party or footprint.holes or observations.get("building:part"):
        return None
    if observations.get("roof:shape") not in (None,"flat"):
        return None
    poly=footprint.polygon()
    if not poly.is_valid or poly.area<160 or poly.area/poly.convex_hull.area<.86:
        return None
    pitch=eave/floors
    if not 2.1<=pitch<=4.2:
        return None
    # A setback is actual smaller occupied floor area, not external trim.
    if archetype_id=="horizontal_terraces":
        cuts=[(floors-4,1.35),(floors-2,2.7)]
    else:
        cuts=[(floors-3,1.45 if archetype_id=="stacked_frame" else 1.15)]
    plates=[(0,poly)]
    for floor,inset in cuts:
        p=poly.buffer(-inset,join_style=2)
        if p.geom_type!="Polygon" or not p.is_valid or p.interiors or p.area<poly.area*.48 or p.area>plates[-1][1].area*.90:
            return None
        # A minimum internal 5 m diameter is conservative for an apartment.
        if p.buffer(-2.5).is_empty:
            return None
        if not plates[-1][1].covers(p):
            return None
        plates.append((floor,p))
    sections=[]
    for i,(start,p) in enumerate(plates):
        end=plates[i+1][0] if i+1<len(plates) else floors
        ring=footprint.exterior if i==0 else tuple(orient(p,sign=1.).exterior.coords)[:-1]
        sections.append(dict(id=f"{footprint.building_id}:section:{i}",floor_start=start,
            floor_end=end,z0=eave*start/floors,z1=eave*end/floors,
            exterior=[list(x) for x in ring],holes=[],provenance="inferred_reference_prior"))
    # This plan is intentionally not an agreed shared format or executable shell.
    return dict(schema="a01.occupied-section-research.v1",building_id=footprint.building_id,
                footprint_digest=footprint.digest(),sections=sections,
                max_top=eave,floors=floors)


def compile_research_shell(proposal):
    """Build the exterior boundary only, not a union of overlapping boxes.

    Standalone CPU experiment. No shared exporter, material ABI or facade
    generation changes. Return None if the closed shell cannot be verified.
    """
    from collections import Counter
    from math import isclose, isfinite
    from shapely import constrained_delaunay_triangles

    if proposal is None or proposal.get("schema")!="a01.occupied-section-research.v1":
        return None
    rows=proposal["sections"]
    if not rows:
        return None
    plates=[]
    for row in rows:
        p=orient(Polygon(row["exterior"],row["holes"]),sign=1.)
        if not p.is_valid or p.is_empty or p.interiors or p.area<=0:
            return None
        if not all(isfinite(row[k]) for k in ("z0","z1")) or row["z1"]<=row["z0"]:
            return None
        if plates and (not plates[-1].covers(p) or
                       plates[-1].boundary.intersects(p.boundary)):
            return None
        plates.append(p)
    if rows[0]["z0"]!=0 or rows[-1]["z1"]!=proposal["max_top"]:
        return None
    if any(a["z1"]!=b["z0"] for a,b in zip(rows,rows[1:])):
        return None

    vertices, triangles, roles=[],[],[]
    indices={}
    def vertex(x,y,z):
        key=tuple(round(float(v),9) for v in (x,y,z))
        if key not in indices:
            indices[key]=len(vertices)
            vertices.append(key)
        return indices[key]
    def face(points, role):
        ids=tuple(vertex(*v) for v in points)
        if len(set(ids))!=3:
            raise ValueError("degenerate face")
        triangles.append(ids)
        roles.append(role)
    def cap(p,z,up,role):
        parts=sorted(constrained_delaunay_triangles(p).geoms,
                     key=lambda t:tuple(sorted(t.exterior.coords[:-1])))
        if not isclose(sum(t.area for t in parts),p.area,rel_tol=1e-8,abs_tol=1e-7):
            raise ValueError("cap triangulation area mismatch")
        for t in parts:
            if not p.covers(t):
                raise ValueError("cap outside plate")
            ring=list(orient(t,sign=1. if up else -1.).exterior.coords)[:-1]
            face([(x,y,z) for x,y in ring],role)
    try:
        cap(plates[0],rows[0]["z0"],False,"base")
        for i,(p,row) in enumerate(zip(plates,rows)):
            z0,z1=row["z0"],row["z1"]
            ring=list(p.exterior.coords)
            for a,b in zip(ring,ring[1:]):
                v0,v1=(*a,z0),(*b,z0)
                v2,v3=(*b,z1),(*a,z1)
                face((v0,v1,v2),"wall")
                face((v0,v2,v3),"wall")
            if i+1<len(plates):
                cap(p.difference(plates[i+1]),z1,True,"terrace")
            else:
                cap(p,z1,True,"roof")
    except (ValueError,TypeError):
        return None

    # Each edge must be shared exactly twice with opposing orientation.
    # This rejects holes, duplicate internal slabs, and T-junctions.
    directed=Counter((a,b) for tri in triangles for a,b in zip(tri,tri[1:]+tri[:1]))
    if any(n!=1 or directed.get((b,a),0)!=1 for (a,b),n in directed.items()):
        return None
    ox,oy,oz=vertices[0]
    def relative(i):
        x,y,z=vertices[i]
        return x-ox,y-oy,z-oz
    volume=0.
    for tri in triangles:
        (ax,ay,az),(bx,by,bz),(cx,cy,cz)=map(relative,tri)
        volume+=(ax*(by*cz-bz*cy)+ay*(bz*cx-bx*cz)+az*(bx*cy-by*cx))/6
    expected=sum(p.area*(row["z1"]-row["z0"]) for p,row in zip(plates,rows))
    if not isclose(volume,expected,rel_tol=1e-7,abs_tol=1e-6) or len(triangles)>300:
        return None
    return dict(schema="a01.closed-section-shell-research.v1",
                vertices=vertices,triangles=triangles,roles=roles,
                volume_m3=volume,expected_volume_m3=expected,
                terrace_area_m2=sum(a.area-b.area for a,b in zip(plates,plates[1:])),
                triangle_count=len(triangles))
