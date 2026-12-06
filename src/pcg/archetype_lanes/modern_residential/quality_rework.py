"""Stage24 P0, archived recipe repair. Opt-in, no mesh or shared shader edits.

Source-only inference: apertures/entries are procedural design, not surveyed
facts. No party wall is opened; a flag on a partial XY contact is escalated
for source-height/adjacency review rather than silently overridden.
"""
from copy import deepcopy
from collections import Counter
import math
import numpy as np
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union
from pcg._grammar_bays import window_offsets

TIERS=("Near","Lite","Far")
EPS=1e-6

def face_span(f,levels):
    return tuple(f.get("floor_interval",(0,len(levels)-1)))

def rectangle(f,u,U,d0,d1):
    a=np.asarray(f["start"],float);t=(np.asarray(f["end"],float)-a)/f["length"];n=np.asarray(f["outward"],float)
    return Polygon([a+t*x+n*d for x,d in ((u,d0),(U,d0),(U,d1),(u,d1))])

def clear(f,u,U,z,Z,depth,obstacles,parts):
    # Avoid a generated opening in a blind slot or under a physical
    # obstruction. Full source obstacle footprints have no height evidence,
    # hence conservative at all floors. Parts check all 3 tiers.
    q=rectangle(f,u,U,.015,depth)
    if any(q.intersection(g).area>EPS for g in obstacles):return False
    a=np.asarray(f["start"],float);t=(np.asarray(f["end"],float)-a)/f["length"];n=np.asarray(f["outward"],float)
    own=f["id"].replace(":facade:",":wall:")
    for part in parts:
        if part["role"]=="wall" and part["module"]==own:continue
        v=np.asarray(part["triangles"],float).reshape(-1,3)
        if not len(v):continue
        x=(v[:,:2]-a)@t;d=(v[:,:2]-a)@n
        if min(U,float(x.max()))-max(u,float(x.min()))<=.025:continue
        if min(Z,float(v[:,2].max()))-max(z,float(v[:,2].min()))<=.025:continue
        if d.max()<=.025 or d.min()>=depth:continue
        # AABB in host-local space is conservative; don't insert through
        # protrusions, neighboring wings, guard cards or service fixtures.
        return False
    return True

def contact_review(f,obstacles):
    """Metric contact intervals on the actual source edge; height unknown.
    These intervals are NOT authority to remove the source party constraint.
    """
    L=float(f["length"]);line=LineString((f["start"],f["end"]))
    contacts=[line.intersection(o.buffer(.10)) for o in obstacles]
    union=unary_union(contacts)
    def intervals(g):
        if g.is_empty:return []
        if g.geom_type=="LineString":
            from shapely.geometry import Point
            p=[line.project(Point(v)) for v in g.coords]
            return [[min(p),max(p)]] if max(p)-min(p)>EPS else []
        if hasattr(g,"geoms"):return [i for part in g.geoms for i in intervals(part)]
        return []
    spans=sorted(intervals(union));merged=[]
    for a,b in spans:
        if merged and a<=merged[-1][1]+EPS:merged[-1][1]=max(b,merged[-1][1])
        else:merged.append([a,b])
    free=[];at=0.
    for a,b in merged:
        if a-at>EPS:free.append([at,a])
        at=max(at,b)
    if L-at>EPS:free.append([at,L])
    return dict(max_xy_contact_fraction=max((g.length/L for g in contacts),default=0.),
                union_xy_contact_fraction=sum(b-a for a,b in merged)/L,
                contact_intervals_m=merged,uncovered_intervals_m=free,
                source_height_verified=False)

def repair_recipes(source,recipes):
    """Return independent repaired plan/keys and per-face decisions.
    Caller must compile actual shared PCS1, validate actual mesh UV coverage,
    existing identity and common-tier room seeds before accepting the set.
    No baseline mutations, no production dispatch, no mesh/key changes.
    """
    if set(recipes)!=set(TIERS) or source.get("use")!="apartments":
        raise ValueError("A01 source/tier contract")
    if not isinstance(source.get("obstacles"),list):raise ValueError("obstacle context required")
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    if any(not p.is_valid for p in obs):raise ValueError("invalid obstacle")
    result=deepcopy(recipes);plans={t:result[t]["plan"] for t in TIERS}
    original={t:recipes[t]["plan"] for t in TIERS}
    bid=source["building_id"];levels=plans["Near"]["architecture"]["floor_levels"]
    if len(levels)!=source["floors"]+1 or abs(levels[-1]-source["eave_m"])>EPS:
        raise ValueError("source floors/eave mismatch")
    faces={t:{f["id"]:f for f in p["architecture"]["facades"]} for t,p in plans.items()}
    for t,p in plans.items():
        if p["id"]!=bid or p["use"]!="apartments" or p["architecture"]["floor_levels"]!=levels or faces[t].keys()!=faces["Near"].keys():
            raise ValueError("source/tier identity mismatch")
    # Mesh and semantic key order retained; collapse duplicate part objects
    # for the conservative obstruction test, not output.
    parts=[];seen=set()
    for p in plans.values():
        for q in p["parts"]:
            key=repr((q["module"],q["role"],q.get("face",-1),q["triangles"]))
            if key not in seen:seen.add(key);parts.append(q)
    records=[];new=[];entries=[]
    def grammar(p):return p.get("reference_grammar") or {}
    for fid,f in faces["Near"].items():
        peers=[faces[t][fid] for t in TIERS]
        for q in peers:
            if any(q.get(k)!=f.get(k) for k in ("start","end","length","outward","party","courtyard","floor_interval","z_interval")):
                raise ValueError("facade geometry differs between tiers")
        old=[len(q["openings"]) for q in peers]
        L=float(f["length"]);lo,hi=face_span(f,levels)
        row=dict(facade=fid,length=L,party=bool(f["party"]),courtyard=bool(f["courtyard"]),floor_interval=[lo,hi],before=old,added=0)
        records.append(row)
        if f["party"]:
            if any(old):raise ValueError("party aperture in original")
            row.update(decision="party_preserved_height_unverified",**contact_review(f,obs))
            continue
        if any(old) or any(any(e["facade"]==fid for e in grammar(p).get("entries",[])) for p in plans.values()):
            row["decision"]="existing_apertures_retained";continue
        if L<.80:
            row["decision"]="narrow_structural_return_under_0.80m";continue
        if any(any(e["facade"]==fid for e in grammar(p).get("projections",[])) for p in plans.values()):
            row["decision"]="projection_conflict_review";continue
        profile=deepcopy(f.get("profile",plans["Near"]["architecture"]["profile"]))
        # Refit a single compact vertical pane on narrow returns. No
        # stretching full-width balcony/room cells over tiny GIS facets.
        if L<profile["window_width"]+2*profile["margin"]:
            w=min(.82,L-.30)
            if w<.50:row["decision"]="insufficient_clear_pane";continue
            profile.update(window_width=w,spacing=L,margin=.14)
        cc=window_offsets(L,profile["window_width"],profile["spacing"],profile["margin"])
        if not cc:row["decision"]="no_fitted_bays";continue
        openings=[]
        for floor in range(lo,hi):
            pitch=levels[floor+1]-levels[floor]
            width=profile["window_width"];sill=min(.82,max(.62,pitch*.25));height=min(1.72,pitch-sill-.22)
            if height<1.10:continue
            for bay,c in enumerate(cc):
                u=c-width/2;z=levels[floor]+sill
                if clear(f,u,u+width,z,z+height,.65,obs,parts):
                    openings.append(dict(id=f"{fid}:window:{floor}:{bay}",role="window",floor=floor,u=u,z=z,width=width,height=height,recess=profile.get("recess",.12)))
        if not openings:
            row["decision"]="obstructed_or_insufficient_floor_height";continue
        for q in peers:
            q["profile"]=deepcopy(profile);q["openings"]=deepcopy(openings)
        new.extend(o["id"] for o in openings);row.update(decision="inferred_fitted_exposed_apertures",added=len(openings))
    # Additional ground entry axes only where all tiers have the same
    # ordinary window and clear 1.2m physical landing. Keep original
    # entrance(s), source bay/ID and room seed. Existing reference entry
    # transport marks the actual aligned windows above as stair candidates.
    ground=[f for f in faces["Near"].values() if face_span(f,levels)[0]==0 and not f["party"] and not f["courtyard"]]
    ground.sort(key=lambda f:(not any(o["role"]=="door" for o in f["openings"]),-f["length"],f["id"]))
    primary=ground[0] if ground else None
    if primary is not None:
        for f in ground:
            if f["length"]<12. or sum(a*b for a,b in zip(primary["outward"],f["outward"]))<.70:continue
            fid=f["id"];L=f["length"];profile=f.get("profile",plans["Near"]["architecture"]["profile"])
            cc=window_offsets(L,profile["window_width"],profile["spacing"],profile["margin"])
            reserved=[o["u"]+o["width"]/2 for o in f["openings"] if o["role"]=="door"]
            for e in grammar(plans["Near"]).get("entries",[]):
                if e["facade"]==fid:reserved.append((e["rect"][0]+e["rect"][2])/2)
            target=max(1,min(5,math.ceil(L/16)))
            peers=[faces[t][fid] for t in TIERS]
            choices=[o for o in f["openings"] if o["floor"]==0 and o["role"]=="window" and o["width"]>=1.05]
            choices.sort(key=lambda o:(abs((o["u"]+o["width"]/2)/L-.5),o["id"]))
            for o in choices:
                if len(reserved)>=target:break
                c=o["u"]+o["width"]/2
                if any(abs(c-x)<9. for x in reserved):continue
                if any(o["id"] in (p.get("pairs") or {}) for p in plans.values()):continue
                if not all(any(v==o for v in q["openings"]) for q in peers):continue
                # The shared compiler derives staircase flags from ordinary
                # aligned windows above an entry. Do not select a shaft
                # whose upper cells turn into balcony doors in any tier.
                above=[{v["id"]:v["role"] for v in q["openings"] if v["floor"]>0 and abs(v["u"]+v["width"]/2-c)<1e-5} for q in peers]
                if not above[0] or any(v!="window" for row in above for v in row.values()) or any(row!=above[0] for row in above[1:]):continue
                if not cc:continue
                bay=min(range(len(cc)),key=lambda i:abs(cc[i]-c))
                if abs(cc[bay]-c)>EPS:continue
                w=min(1.35,o["width"]);z=.05;Z=min(2.30,levels[1]-.12)
                if Z-z<2.0 or not clear(f,c-w/2,c+w/2,z,Z,1.20,obs,parts):continue
                if not clear(f,c-w/2,c+w/2,0.,.20,1.20,obs,parts):continue
                # Check source outline for a walkable exterior landing.
                host=Polygon(source["footprint"]["exterior"],source["footprint"].get("holes",[]))
                if rectangle(f,c-w/2,c+w/2,.015,1.20).intersection(host).area>EPS:continue
                e=dict(id=o["id"],facade=fid,bay=bay,rect=[c-w/2,z,c+w/2,Z])
                for t,p in plans.items():
                    g=p.get("reference_grammar")
                    if g is None:g={};p["reference_grammar"]=g
                    g.setdefault("rule",{}).setdefault("use","apartments")
                    g.setdefault("entries",[]).append(deepcopy(e))
                    q=faces[t][fid];q["openings"]=[v for v in q["openings"] if v["id"]!=o["id"]]
                reserved.append(c);entries.append(e)
    # The renderer uses per-tier role/rect differences for existing balcony
    # access. New windows and ground entry identities are identical across tiers.
    for t,p in plans.items():
        assert p["parts"]==original[t]["parts"] and result[t]["keys"]==recipes[t]["keys"]
        for f in faces[t].values():
            if f["party"] and f["openings"]:raise ValueError("party changed")
    return result,dict(id=bid,facades=records,new_window_ids=new,entries=entries,geometry_changed=False)
