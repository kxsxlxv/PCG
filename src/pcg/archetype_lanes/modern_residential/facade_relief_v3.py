"""V3 composition relief: paired opaque piers on existing supported walls.

The candidate is a design prior, not an observed facade. No new material
contract, window changes, source mass edits or default dispatch.
"""
from copy import deepcopy
from collections import defaultdict
import numpy as np
from shapely.geometry import Polygon,box as rect
from shapely.ops import unary_union
from .composition_v3 import design,grid
from .entry_articulation import box,ground_doors
from .quality_rework import TIERS,EPS,clear,rectangle,face_span

PROFILES={"industrial_grid","sectional_entrances","landmark_fins","stacked_frame"}
def key(p):return (p.get("stack_id",p["module"]),p["role"],p.get("face",-1))
def support(f,plan):
    a=np.asarray(f["start"],float);t=(np.asarray(f["end"],float)-a)/f["length"];n=np.asarray(f["outward"],float)
    polygons=[]
    own=f["id"].replace(":facade:",":wall:")
    for p in plan["parts"]:
        if p["role"]!="wall" or p["kind"]!="shell" or p["module"]!=own:continue
        for tri in np.asarray(p["triangles"],float):
            q=tri[:,:2]-a
            if np.max(np.abs(q@n))>1e-5:continue
            pp=Polygon(np.c_[q@t,tri[:,2]])
            if pp.is_valid and pp.area>EPS:polygons.append(pp)
    return unary_union(polygons)

def pair_candidates(f,arch,zones,openings):
    """Both side piers must be viable over the same uninterrupted body span."""
    levels=arch["floor_levels"];edges=grid(f,arch)
    if f["party"] or f["courtyard"] or face_span(f,levels)[0]!=0 or f["length"]<8:return []
    out=[]
    for zone in zones:
        if zone["role"]!="vertical_block" or zone["assignment"]["finish"]!="accent":continue
        u,z,U,Z=map(float,zone["rect"])
        if sum(z-EPS<=v<=Z+EPS for v in levels)<5:continue
        if sum(u-EPS<=v<=U+EPS for v in edges)<3:continue
        # Both ends must be actual inter-bay boundaries, not exterior edges.
        if not any(abs(v-u)<EPS for v in edges[1:-1]) or not any(abs(v-U)<EPS for v in edges[1:-1]):continue
        z+=.06;Z-=.06
        if Z-z<7:continue
        for width in (.48,.40,.32):
            pair=[(v-width/2,v+width/2,z,Z) for v in (u,U)]
            if any(a<.10 or b>f["length"]-.10 for a,b,_,_ in pair):continue
            if any(min(b+.10,o["u"]+o["width"])>max(a-.10,o["u"])+EPS and min(D+.10,o["z"]+o["height"])>max(c-.10,o["z"])+EPS
                   for a,b,c,D in pair for o in openings):continue
            out.append(dict(zone=zone["id"],bounds=pair,width=width,field_width=U-u,height=Z-z));break
    return out

def propose(source,recipes):
    if set(recipes)!=set(TIERS) or source.get("use")!="apartments":raise ValueError("source/tier contract")
    out=deepcopy(recipes);profile=source["archetype"]
    if profile not in PROFILES:return out,dict(decision="unsupported_profile",pairs=[],triangles={})
    plans={t:recipes[t]["plan"] for t in TIERS};arch=plans["Near"]["architecture"];levels=arch["floor_levels"]
    if any(p["id"]!=source["building_id"] or p["architecture"]["floor_levels"]!=levels for p in plans.values()):raise ValueError("source identity")
    host=Polygon(source["footprint"]["exterior"],source["footprint"].get("holes",[]))
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    if not host.is_valid or any(not o.is_valid for o in obs):raise ValueError("invalid footprint")
    fmaps={t:{f["id"]:f for f in p["architecture"]["facades"]} for t,p in plans.items()}
    parts=[];seen=set()
    for p in plans.values():
        for q in p["parts"]:
            ident=repr((key(q),q["triangles"]))
            if ident not in seen:seen.add(ident);parts.append(q)
    counts={t:sum(len(q["triangles"]) for q in p["parts"]) for t,p in plans.items()}
    caps={t:max(counts[t],1800 if t=="Near" else 733) for t in ("Near","Lite")}
    if any(counts[t]+24>caps[t] for t in caps):return out,dict(decision="budget",pairs=[],triangles=counts)
    # Choose the canonical deterministic V3 composition; no searching
    # alternate design variants merely to make geometry pass.
    comp=design(source,recipes["Near"]);intent=comp["intent"];main=comp["main"]
    mainfaces={fid for g in comp["groups"] if g["id"]==main for fid in g["faces"]}
    candidates=[];review=[]
    for fid,f in sorted(fmaps["Near"].items()):
        if f["party"] or f["courtyard"] or face_span(f,levels)[0]!=0:continue
        if any(fid not in fs or any(fs[fid][k]!=f[k] for k in ("start","end","outward","length","party","courtyard")) or face_span(fs[fid],levels)!=face_span(f,levels) for fs in fmaps.values()):continue
        openings=[o for t in TIERS for o in fmaps[t][fid]["openings"]]
        for p in plans.values():openings.extend(o for ff,o in ground_doors(p).values() if ff["id"]==fid)
        for q in pair_candidates(f,arch,intent["facades"][fid]["zones"],openings):
            candidates.append((fid,q))
    candidates.sort(key=lambda x:(x[0] not in mainfaces,-x[1]["field_width"]*x[1]["height"],x[0],x[1]["zone"]))
    added=[];used=[]
    depth=.28 if profile in ("landmark_fins","stacked_frame") else .22
    for fid,q in candidates:
        f=fmaps["Near"][fid];row=dict(facade=fid,zone=q["zone"],decision="");review.append(row)
        if len(used)>=2 or any(abs(np.dot(f["outward"],fmaps["Near"][v]["outward"])-1)<.01 for v in used):
            row["decision"]="elevation_limit";continue
        if any(counts[t]+24>caps[t] for t in caps):
            row["decision"]="budget";continue
        bounds=q["bounds"]
        if any(not support(fmaps[t][fid],plans[t]).buffer(1e-6).covers(rect(a,c,b,D)) for t in ("Near","Lite") for a,b,c,D in bounds):
            row["decision"]="unsupported_wall";continue
        if any(rectangle(f,a,b,.015,depth).intersection(host).area>EPS or not clear(f,a,b,c,D,depth,obs,parts) for a,b,c,D in bounds):
            row["decision"]="existing_assembly_or_obstacle";continue
        new=[]
        for i,(a,b,c,D) in enumerate(bounds):
            p=box(f,f"{fid}:a01:v3:{q['zone']}:{i}",a,b,c,D,depth)
            p.update(module=f"{fid}:a01:v3:pier:{q['zone']}:{i}",role="trim",kind="module",family="painted_trim")
            new.append(p)
        for t in ("Near","Lite"):
            dst=out[t];dst["plan"]["parts"].extend(deepcopy(new))
            dst["keys"]=sorted([tuple(k) for k in dst["keys"]]+[key(p) for p in new])
            assert len(dst["keys"])==len(set(dst["keys"]))
            counts[t]+=24
        parts.extend(new);used.append(fid);added.extend(new)
        row.update(decision="added",width=q["width"],depth=depth,height=q["height"],field_width=q["field_width"],bounds=bounds,modules=[p["module"] for p in new])
    assert out["Far"]==recipes["Far"]
    assert all(out[t]["plan"]["architecture"]==recipes[t]["plan"]["architecture"] for t in TIERS)
    return out,dict(decision="candidate" if added else "no_complete_safe_pair",variant=comp["variant"],pairs=review,triangles=counts,added_parts=len(added),production_eligible=False)
