"""Research-only occupied section mapping for coordinator's V2 contract.

No routing into export or native ABI; canonical per-section wall U/Z mapping
is derived from the exact mathematical shell, not guessed after tessellation.
"""
import math
from shapely.geometry import Polygon
from pcg.footprint import Footprint
from .occupied_podium import prototype,rounded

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
    return dict(schema="a03.occupied-section-research.v1",building_id=bid,
                sections=sections,roof_faces=[dict(section=lower["id"],role="exposed_podium_roof",z=lower["Z"],
                    area_m2=base.difference(inner).area,accessible=False),
                    dict(section=upper["id"],role="upper_roof",z=upper["Z"],area_m2=inner.area,accessible=False)],
                source=model["source"],native_activation=False,triangles=model["audit"]["triangles"])
