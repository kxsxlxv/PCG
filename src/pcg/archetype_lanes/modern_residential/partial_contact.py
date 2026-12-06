"""Stage24 explicit partial-contact facade candidate, existing PCS1 grid.

A source party flag is not an authorization to expose a wall. This opt-in
second pass accepts only independently approved facade IDs with the exact
contact fingerprint. Inferred blocked horizontal intervals are retained at
ALL heights; no assumed neighbor height, no windows in verified party/fire
walls. Mesh, GIS identity and existing apertures remain unchanged.
"""
from copy import deepcopy
import hashlib,json,math
from shapely.geometry import Polygon
from pcg._grammar_bays import window_offsets
from .quality_rework import TIERS,EPS,contact_review,face_span,clear

def fingerprint(source,f,review):
    q=dict(id=f["id"],start=f["start"],end=f["end"],length=f["length"],
           contact=review["contact_intervals_m"],free=review["uncovered_intervals_m"],
           source={k:source.get(k) for k in ("building_id","footprint","floors","eave_m","top_m","party_edges","obstacles")})
    return hashlib.sha256(json.dumps(q,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def assess(source,recipes):
    """Report exact planar contact fingerprint + candidate safe bay counts.
    No source height information, no authorization, no modification.
    """
    if set(recipes)!=set(TIERS) or source.get("use")!="apartments" or not isinstance(source.get("obstacles"),list):
        raise ValueError("source/tier/obstacle contract")
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    if any(not p.is_valid for p in obs):raise ValueError("invalid obstacle")
    plan=recipes["Near"]["plan"];arch=plan["architecture"]
    if plan["id"]!=source["building_id"]:raise ValueError("source identity")
    rows=[]
    for f in arch["facades"]:
        if not f["party"]:continue
        r=contact_review(f,obs);r.update(facade=f["id"],length=f["length"],contact_fingerprint=fingerprint(source,f,r))
        L=f["length"];p=f.get("profile",arch["profile"])
        cc=window_offsets(L,p["window_width"],p["spacing"],p["margin"])
        # Extra lateral buffer on each contact endpoint; full vertical
        # extent blocked regardless of missing neighbor heights.
        safe=[i for i,c in enumerate(cc) if any(c-p["window_width"]/2>=a+.65 and c+p["window_width"]/2<=b-.65 for a,b in r["uncovered_intervals_m"])]
        r.update(safe_bays=safe,requires_explicit_approval=True,
                 decision="partial_contact_candidate" if safe and 0.<r["union_xy_contact_fraction"]<1.-EPS else "retain_whole_wall")
        rows.append(r)
    return rows

def apply(source,recipes,approved):
    """Approved map {facade_id: exact contact fingerprint}. Explicit external
    approval must rule out verified fire walls and authorize procedural
    openings on clear lateral portions only. Default {} does nothing.
    This candidate cannot authorize itself or alter the source party list.
    """
    if not isinstance(approved,dict):raise ValueError("explicit approval map required")
    reviews={r["facade"]:r for r in assess(source,recipes)}
    if set(approved)-reviews.keys():raise ValueError("unknown approval ID")
    out=deepcopy(recipes);plans={t:out[t]["plan"] for t in TIERS}
    levels=plans["Near"]["architecture"]["floor_levels"]
    if len(levels)!=source["floors"]+1 or abs(levels[-1]-source["eave_m"])>EPS:raise ValueError("source height/floor drift")
    faces={t:{f["id"]:f for f in p["architecture"]["facades"]} for t,p in plans.items()}
    for t,p in plans.items():
        if p["id"]!=source["building_id"] or p["architecture"]["floor_levels"]!=levels or faces[t].keys()!=faces["Near"].keys():
            raise ValueError("tier source mismatch")
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    parts=[];seen=set()
    for p in plans.values():
        for q in p["parts"]:
            key=repr((q["module"],q["role"],q.get("face",-1),q["triangles"]))
            if key not in seen:seen.add(key);parts.append(q)
    report=[]
    for fid,token in sorted(approved.items()):
        r=reviews[fid]
        if token!=r["contact_fingerprint"] or r["decision"]!="partial_contact_candidate":
            raise ValueError("approval does not match partial contact")
        f=faces["Near"][fid];peers=[faces[t][fid] for t in TIERS]
        if any(not q["party"] or q["openings"] or any(q.get(k)!=f.get(k) for k in ("start","end","length","outward","floor_interval","z_interval")) for q in peers):
            raise ValueError("party source drift")
        if any(any(e["facade"]==fid for e in (p.get("reference_grammar") or {}).get("entries",[])) or any(e["facade"]==fid for e in (p.get("reference_grammar") or {}).get("projections",[])) for p in plans.values()):
            raise ValueError("party projection/entry conflict")
        profile=deepcopy(f.get("profile",plans["Near"]["architecture"]["profile"]))
        cc=window_offsets(f["length"],profile["window_width"],profile["spacing"],profile["margin"])
        width=profile["window_width"];ops=[]
        lo,hi=face_span(f,levels)
        for floor in range(lo,hi):
            pitch=levels[floor+1]-levels[floor];sill=min(.82,max(.62,pitch*.25));height=min(1.72,pitch-sill-.22)
            if height<1.10:continue
            for bay in r["safe_bays"]:
                u=cc[bay]-width/2;z=levels[floor]+sill
                # Additional obstacle buffer at the opening itself, independent
                # of the source contact interval calculation.
                if clear(f,u,u+width,z,z+height,1.20,[o.buffer(.15) for o in obs],parts):
                    ops.append(dict(id=f"{fid}:window:{floor}:{bay}",role="window",floor=floor,u=u,z=z,width=width,height=height,recess=profile.get("recess",.12)))
        if not ops:
            report.append(dict(facade=fid,decision="no_clear_cells",new_windows=0));continue
        for q in peers:
            # Existing compiler has a Boolean party gate. The source remains
            # party=True in original/archive, and this explicit candidate
            # records its original flag and full-height blocked intervals.
            # Empty grid cells retain solid wall, no ABI extension needed.
            q["party"]=False;q["profile"]=deepcopy(profile);q["openings"]=deepcopy(ops)
            q["stage24_partial_contact"]=dict(source_party=True,contact_fingerprint=token,blocked_intervals_m=r["contact_intervals_m"],source_height_verified=False,approval_required=True)
        report.append(dict(facade=fid,decision="approved_partial_contact_only",new_windows=len(ops),new_ids=[o["id"] for o in ops],contact_fingerprint=token,blocked_intervals_m=r["contact_intervals_m"]))
    for t in TIERS:
        assert out[t]["keys"]==recipes[t]["keys"] and plans[t]["parts"]==recipes[t]["plan"]["parts"]
    return out,report
