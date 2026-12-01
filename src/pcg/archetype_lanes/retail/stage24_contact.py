"""Read-only contact/clearance audit for ordinary and inward retail elevations.

The historical party flag may represent >45% plan contact or a courtyard
policy. XY obstacle footprints alone cannot certify contact height, fire
separation, or public access. Never mutate a party/courtyard flag here.
"""
from shapely.geometry import LineString,Polygon
from shapely.ops import unary_union
from .frontage_rework import wall_frame

def intervals(line,shape):
    hit=line.intersection(shape)
    def walk(g):
        if g.is_empty:return
        if g.geom_type=="LineString":
            values=[line.project(__import__("shapely").geometry.Point(p)) for p in (g.coords[0],g.coords[-1])]
            a,b=sorted(values)
            if b-a>1e-7:yield (a,b)
        elif hasattr(g,"geoms"):
            for x in g.geoms:yield from walk(x)
    merged=[]
    for a,b in sorted(walk(hit)):
        if merged and a<=merged[-1][1]+1e-7:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:merged.append((a,b))
    return merged

def complement(length,rows):
    out=[];pos=0.
    for a,b in rows:
        if a>pos+1e-7:out.append((pos,a))
        pos=max(pos,b)
    if pos<length-1e-7:out.append((pos,length))
    return out

def assess(source,recipe):
    assert isinstance(source.get("obstacles"),list)
    plan=recipe["plan"];assert source["building_id"]==plan["id"]
    levels=plan["architecture"]["floor_levels"]
    obstacles=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    if any(not p.is_valid for p in obstacles):raise ValueError("Invalid obstacle geometry")
    rows=[]
    for f in plan["architecture"]["facades"]:
        line=LineString([f["start"],f["end"]]);L=line.length
        if L<=1e-7:raise ValueError("Degenerate facade")
        # A section-local inset is not the ground GIS perimeter; do not
        # infer full-height contacts using horizontal footprints.
        z,Z=wall_frame(f,levels)
        contact=intervals(line,unary_union([p.buffer(.10) for p in obstacles]))
        exposed=complement(L,contact)
        # 0.65m contact buffer yields a conservative candidate corridor,
        # not permission to insert an opening or assert an actual setback.
        guarded=intervals(line,unary_union([p.buffer(.65) for p in obstacles]))
        clear=complement(L,guarded)
        max_clear=max((b-a for a,b in clear),default=0.)
        total=sum(b-a for a,b in contact)
        if f["courtyard"]:
            review="courtyard_open_to_sky_or_neighbor_contact_unresolved"
        elif f["party"] and max_clear>=3:
            review="partial_contact_or_legacy_party_flag_review"
        elif f["party"]:
            review="retain_party"
        elif z>0:
            review="inset_upper_height_contact_unknown"
        else:review="ordinary_exposed_or_obstructed"
        rows.append(dict(facade=f["id"],length_m=L,z=z,Z=Z,party=f["party"],courtyard=f["courtyard"],
            contact_intervals_m=contact,contact_length_m=total,contact_ratio=total/L,exposed_intervals_m=exposed,
            guarded_clear_intervals_m=clear,max_guarded_clear_m=max_clear,review=review,
            height_evidence="not available in archived obstacle polygons",opening_permission=False))
    return dict(id=plan["id"],source_obstacle_count=len(obstacles),facades=rows,
        scope="XY contact only; no opening authorization, no party/courtyard mutation")
