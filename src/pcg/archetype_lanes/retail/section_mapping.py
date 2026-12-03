"""Research-only occupied section mapping for coordinator's V2 contract.

No routing into export or native ABI; canonical per-section wall U/Z mapping
is derived from the exact mathematical shell, not guessed after tessellation.
"""
import math
from dataclasses import asdict
from pcg import adler
from pcg._grammar_bays import window_offsets
from . import design
from shapely.geometry import Polygon
from pcg.footprint import Footprint
from .occupied_podium import prototype,rounded

def roof_polygons(shape):
    """Canonical metric exterior and hole rings for an exposed roof partition."""
    from shapely.geometry.polygon import orient
    if shape.is_empty or not shape.is_valid or shape.geom_type not in ("Polygon","MultiPolygon"):
        raise ValueError("Invalid exposed roof partition")
    def ring(coords):
        pts=[tuple(map(float,p)) for p in list(coords)[:-1]]
        i=min(range(len(pts)),key=pts.__getitem__)
        return pts[i:]+pts[:i]
    parts=[shape] if shape.geom_type=="Polygon" else list(shape.geoms)
    result=[]
    for part in parts:
        part=orient(part,sign=1.)
        result.append(dict(exterior=ring(part.exterior.coords),
                           holes=sorted(ring(h.coords) for h in part.interiors)))
    return sorted(result,key=lambda p:(p["exterior"],p["holes"]))


def section_mapping(case):
    model=prototype(case)
    if model is None:return None
    bid=case["building_id"]
    sections=[]
    all_walls=set()
    for name,rings,z,Z,f0,f1,role in (
        ("podium",model["base_rings"],0.,model["split_m"],0,model["lower_floors"],"podium_walls"),
        ("upper",model["upper_rings"],model["split_m"],model["top_m"],model["lower_floors"],case["floors"],"upper_walls")):
        sid=f"{bid}:section:{name}"
        fp=Footprint(sid,rings[0],rings[1:])
        faces=[]
        found=set()
        actual={tuple(sorted(t)) for t in model["parts"][role]}
        for r,ring in enumerate((fp.exterior,*fp.holes)):
            for e,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
                L=math.dist(a,b);tx,ty=(b[0]-a[0])/L,(b[1]-a[1])/L
                x,y,X,Y=[rounded(p) for p in ((*a,z),(*b,z),(*a,Z),(*b,Z))]
                tris={tuple(sorted(t)) for t in ((x,y,Y),(x,Y,X))}
                if not tris<=actual or found&tris:raise ValueError("Section facade triangle drift")
                found|=tris
                fid=f"{sid}:facade:{r}:{e}"
                if fid in all_walls:raise ValueError("Duplicate section facade")
                all_walls.add(fid)
                faces.append(dict(id=fid,section=sid,ring=r,edge=e,start=a,end=b,
                                  length=L,outward=(ty,-tx),z=z,Z=Z,
                                  global_floor_interval=[f0,f1],courtyard=r>0,party=False,
                                  local_to_global_z=z))
        if found!=actual:raise ValueError("Unmapped wall triangles")
        sections.append(dict(id=sid,footprint_digest=fp.digest(),rings=[fp.exterior,*fp.holes],
                             floor_interval=[f0,f1],z=z,Z=Z,facades=faces,
                             support=None if name=="podium" else sections[0]["id"]))
    lower,upper=sections
    base=Polygon(lower["rings"][0],lower["rings"][1:])
    inner=Polygon(upper["rings"][0],upper["rings"][1:])
    assert base.covers(inner) and lower["Z"]==upper["z"]
    assert lower["floor_interval"][1]==upper["floor_interval"][0]
    # Produce real metric opening intent on each independently occupied wall.
    # No elevated access doors: upper bands are windows only. No optical
    # or frame-material information; the future common exporter must
    # transport these section-local bay records, not re-use ground facades.
    low_fp=Footprint(lower["id"],lower["rings"][0],lower["rings"][1:])
    a=adler.BY_ID[case["archetype"]]
    local,_,overrides=design.plan(low_fp,a,model["lower_floors"],lower["Z"],(),case["seed"])
    by_id={f.id:f for f in local.facades}
    for face in lower["facades"]:
        f=by_id[face["id"]]
        face["openings"]=[asdict(o) for o in f.openings]
        face["bay_profile"]=asdict(overrides.get(f.id,local.profile))
    # Upper main facade follows the actual lower entrance orientation;
    # rear service side is deliberately less glazed. Each band is fitted
    # to its true inset-edge length and the original global floor pitch.
    entrance=next((f for f in lower["facades"] if any(o["role"]=="door" for o in f["openings"])),None)
    if entrance is None:return None
    pitch=model["top_m"]/case["floors"]
    for face in upper["facades"]:
        front_dot=sum(x*y for x,y in zip(face["outward"],entrance["outward"]))
        public=not face["courtyard"] and front_dot>=-.15
        glass=case["archetype"]==design.G
        L=face["length"]
        if glass and public:
            w,spacing,sill,height,margin=3.0,3.22,.16,pitch-.83,.26
        elif public:
            w,spacing,sill,height,margin=2.65,3.5,pitch*.58,pitch*.25,.42
        else:
            w,spacing,sill,height,margin=1.5,4.4,pitch*.67,pitch*.18,.55
        # Narrow actual facets may have no legal aperture. Never enlarge
        # the GIS ring or move apertures to another wall to fill the gap.
        centers=window_offsets(L,w,spacing,margin)
        face["bay_profile"]=dict(window_width=w,spacing=spacing,margin=margin,sill=sill,window_height=height)
        face["openings"]=[]
        if face["courtyard"] or height<.45:continue
        for floor in range(*face["global_floor_interval"]):
            for bay,center in enumerate(centers):
                if (not public and bay%3!=0) or (not glass and (not public or bay%2!=0)):continue
                face["openings"].append(dict(id=f"{face['id']}:window:{floor}:{bay}",role="window",
                    floor=floor,u=center-w*.5,z=floor*pitch+sill,width=w,height=height,recess=.16))
    # Exact rectangular U/Z coverage, floor containment and no intersections.
    from shapely.geometry import box
    for section in sections:
        for face in section["facades"]:
            wall=box(0,face["z"],face["length"],face["Z"])
            apertures=[]
            for o in face["openings"]:
                q=box(o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"])
                if not wall.buffer(1e-8).covers(q) or not face["global_floor_interval"][0]<=o["floor"]<face["global_floor_interval"][1]:
                    raise ValueError("Section aperture outside wall/floor interval")
                if o["role"]=="door" and (section!=lower or o["floor"]!=0):raise ValueError("Elevated door")
                if any(q.intersection(x).area>1e-8 for x in apertures):raise ValueError("Overlapping section apertures")
                apertures.append(q)
    exposed=base.difference(inner)
    return dict(schema="a03.occupied-section-research.v2",building_id=bid,
                sections=sections,roof_faces=[dict(id=lower["id"]+":roof:exposed",section=lower["id"],
                    role="exposed_podium_roof",z=lower["Z"],polygons=roof_polygons(exposed),
                    area_m2=exposed.area,accessible=False),
                    dict(id=upper["id"]+":roof:top",section=upper["id"],role="upper_roof",
                    z=upper["Z"],polygons=roof_polygons(inner),area_m2=inner.area,accessible=False)],
                source=model["source"],native_activation=False,triangles=model["audit"]["triangles"])
