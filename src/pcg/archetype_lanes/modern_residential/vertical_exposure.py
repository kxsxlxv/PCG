"""Private Stage24 #36 vertical-exposure experiment, not release eligible.

The one-level neighboring OSM record has no measured height or datum.
For this experiment only, bound it by 4m floor/roof allowance + 2m relative
datum uncertainty = 6m. Ground contact and all lower floors remain closed.
No permission to alter actual firewalls or production exposure classification.
"""
from copy import deepcopy
from shapely.geometry import Polygon
from .quality_rework import TIERS,EPS,face_span,clear
from pcg._grammar_bays import window_offsets

HOST="osm:way:126050766"
NEIGHBOR="osm:way:1471588343"
BOUND=6.

def upper_band(source,recipes,receipt):
    if source.get("building_id")!=HOST or source.get("use")!="apartments" or receipt.get("id")!=HOST:
        raise ValueError("private #36 identity")
    if set(recipes)!=set(TIERS) or not isinstance(source.get("obstacles"),list):raise ValueError("source/tier contract")
    if receipt["host_observations"].get("building:levels")!="7" or source["floors"]!=7:
        raise ValueError("host levels drift")
    rows=receipt["party_facades"]
    if len(rows)!=1:raise ValueError("contact count drift")
    row=rows[0];contacts=row["contacts"]
    if len(contacts)!=1 or contacts[0]["match_status"]!="unique" or contacts[0]["fraction"]<.99999:
        raise ValueError("contact ambiguity")
    c=contacts[0];m=c["exact_matches"][0];tags=m["observations_osm"]
    if m["id"]!=NEIGHBOR or m["is_part"] or tags.get("building:levels")!="1" or tags.get("roof:shape")!="flat" or m["overlap_host_m2"]>EPS:
        raise ValueError("neighbor observations changed")
    if "height" in tags or "min_height" in tags or tags.get("firewall") not in (None,"no"):
        raise ValueError("explicit height/firewall requires separate review")
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    if any(not p.is_valid for p in obs):raise ValueError("obstacle validity")
    index=c["index"]
    if type(index) is not int or not 0<=index<len(obs):raise ValueError("obstacle index")
    remaining=[o for i,o in enumerate(obs) if i!=index]
    out=deepcopy(recipes);plans={t:out[t]["plan"] for t in TIERS}
    levels=plans["Near"]["architecture"]["floor_levels"]
    if len(levels)!=8 or abs(levels[-1]-source["eave_m"])>EPS:raise ValueError("host floor interval")
    faces={t:{f["id"]:f for f in p["architecture"]["facades"]} for t,p in plans.items()}
    fid=row["facade"];f=faces["Near"][fid];peers=[faces[t][fid] for t in TIERS]
    if any(p["id"]!=HOST or p["architecture"]["floor_levels"]!=levels or faces[t].keys()!=faces["Near"].keys() for t,p in plans.items()):raise ValueError("tier identity")
    if any(not q["party"] or q["openings"] or any(q.get(k)!=f.get(k) for k in ("start","end","length","outward","floor_interval","z_interval")) for q in peers):
        raise ValueError("party source drift")
    if any(any(e["facade"]==fid for e in (p.get("reference_grammar") or {}).get("entries",[])) or any(e["facade"]==fid for e in (p.get("reference_grammar") or {}).get("projections",[])) for p in plans.values()):
        raise ValueError("entry/projection conflict")
    parts=[];seen=set()
    for p in plans.values():
        for q in p["parts"]:
            key=repr((q["module"],q["role"],q.get("face",-1),q["triangles"]))
            if key not in seen:seen.add(key);parts.append(q)
    profile=deepcopy(f.get("profile",plans["Near"]["architecture"]["profile"]))
    width=profile["window_width"];cc=window_offsets(f["length"],width,profile["spacing"],profile["margin"])
    lo,hi=face_span(f,levels);ops=[]
    for floor in range(lo,hi):
        if levels[floor]<BOUND:continue
        pitch=levels[floor+1]-levels[floor];sill=min(.82,max(.62,pitch*.25));height=min(1.72,pitch-sill-.22)
        if height<1.10:continue
        for bay,c in enumerate(cc):
            u=c-width/2;z=levels[floor]+sill
            if clear(f,u,u+width,z,z+height,1.20,remaining,parts):
                ops.append(dict(id=f"{fid}:window:{floor}:{bay}",role="window",floor=floor,u=u,z=z,width=width,height=height,recess=profile.get("recess",.12)))
    if not ops:raise ValueError("no safe inferred upper-band cells")
    metadata=dict(source_party=True,neighbor_id=NEIGHBOR,observed_neighbor_levels=1,estimated_upper_bound_m=BOUND,
        assumption="4m roof/floor allowance +2m relative datum uncertainty; not surveyed; fire-wall status unverified",
        production_eligible=False)
    for q in peers:
        q["party"]=False;q["profile"]=deepcopy(profile);q["openings"]=deepcopy(ops);q["stage24_vertical_hypothesis"]=deepcopy(metadata)
    for t in TIERS:
        assert out[t]["keys"]==recipes[t]["keys"] and plans[t]["parts"]==recipes[t]["plan"]["parts"]
    return out,dict(id=HOST,facade=fid,metadata=metadata,new_window_ids=[o["id"] for o in ops],new_window_count=len(ops),
        first_exposed_floor=min(o["floor"] for o in ops),blocked_below_m=BOUND,geometry_changed=False)
