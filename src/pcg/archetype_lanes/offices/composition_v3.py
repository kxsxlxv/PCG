"""Office Grammar V3 P4a: coherent elevation runs on existing semantic grid.

One physical aperture plan for all tiers; no new parts, IDs, door or roof
changes. This is a conservative first candidate, not an actual site survey.
Frame/finish/occupancy policy is deliberately outside this module.
"""
from copy import deepcopy
from collections import defaultdict
from statistics import median
from shapely.geometry import Polygon
from shapely.ops import unary_union
from .stage24_facades import TIERS,rect,wall_and_blockers,clear
from pcg._grammar_bays import window_offsets

PROFILES={
    "glass_grid":("glazed_frontage",0),
    "modern_ribbon":("horizontal_groups",5),
    "office_stone_grid":("vertical_groups",3),
    "stone_grid":("vertical_groups",3),
    "office_glass_pavilion":("public_lobby",0),
    "glass_pavilion":("public_lobby",0),
    "civic_block":("protected_civic",0),
    "masonry_office":("protected_masonry",0),
}

def groups(n,target):
    """Balanced integer grouping, no single residual bay at an edge."""
    if n<target+2:return [n]
    k=max(1,int(n/target+.5))
    q,r=divmod(n,k)
    return [q+(i<r) for i in range(k)]

def band_metrics(f,ops):
    rows=defaultdict(list)
    for o in ops:
        if o["role"]=="window":rows[o["floor"]].append(o)
    gaps=[];areas=0.;spans=0.;widths=0.
    for row in rows.values():
        row.sort(key=lambda o:o["u"])
        gaps.extend(b["u"]-a["u"]-a["width"] for a,b in zip(row,row[1:]))
        spans+=row[-1]["u"]+row[-1]["width"]-row[0]["u"]
        widths+=sum(o["width"] for o in row)
        areas+=sum(o["width"]*o["height"] for o in row)
    return dict(window_area_m2=areas,span_coverage=widths/spans if spans else 0.,
                median_gap_m=median(gaps) if gaps else None,max_gap_m=max(gaps) if gaps else None)

def compose(recipes,obstacles=()):
    if set(recipes)!=set(TIERS):raise ValueError("Complete tier set required")
    old=recipes["Near"]["plan"];arch=old["architecture"]
    if old.get("use")!="office":raise ValueError("Office only")
    if any(recipes[t]["plan"]["architecture"]!=arch or recipes[t]["plan"]["id"]!=old["id"] for t in TIERS):
        raise ValueError("Tier architecture drift")
    obs=[Polygon(o["exterior"],o.get("holes",[])) if isinstance(o,dict) else o for o in obstacles]
    if any(not p.is_valid for p in obs):raise ValueError("Invalid obstacle")
    aid=old["decision"]["archetype"]["id"]
    system,target=PROFILES.get(aid,("unsupported",0))
    out=deepcopy(recipes);faces=deepcopy(arch["facades"]);levels=arch["floor_levels"]
    report=[]
    for f in faces:
        original=deepcopy(f["openings"]);wins=[o for o in original if o["role"]=="window"]
        doors=[o for o in original if o["role"]=="door" and o["floor"]==0]
        before=band_metrics(f,original)
        reason="protected or unsupported elevation"; changed=[];rejected=[]
        if not f["party"] and not f["courtyard"] and wins and not system.startswith("protected") and system!="unsupported":
            pr=f.get("profile",arch["profile"]);spacing=float(pr["spacing"])
            cc=window_offsets(f["length"],float(pr["window_width"]),spacing,float(pr["margin"]))
            def bay(o):return min(range(len(cc)),key=lambda i:abs(cc[i]-o["u"]-o["width"]/2))
            if cc and all(abs(cc[bay(o)]-o["u"]-o["width"]/2)<1e-6 for o in wins):
                # Compose existing run, not arbitrary width randomization.
                # All rows use the same structural breaks, including stone axes.
                sizes=groups(len(cc),target) if target else [len(cc)]
                cuts=set();at=0
                for n in sizes[:-1]:at+=n;cuts.add(at)
                proposed=deepcopy(original)
                for o in proposed:
                    if o["role"]!="window":continue
                    i=bay(o);w=float(o["width"]);h=float(o["height"])
                    lo,hi=levels[o["floor"]:o["floor"]+2]
                    pitch=hi-lo
                    if cuts and o["floor"]>0 and w>=1.2:
                        boundary=i in cuts or i+1 in cuts
                        if system=="horizontal_groups":
                            # Near-continuous bands inside groups, paired stronger
                            # solid breaks at boundaries. Never open blank cells.
                            width=min(spacing-.16,w+.10) if not boundary else max(1.05,min(w,spacing-.76))
                        else:
                            # Repeated wider stone axes at group boundaries.
                            width=max(1.05,min(w,spacing-.92)) if boundary else w
                        o["u"]=cc[i]-width/2;o["width"]=width
                    if len(doors)==1 and o["floor"]==0:
                        door=doors[0];dc=door["u"]+door["width"]/2
                        # Two nearest flanking bays on each side, within a
                        # compact vestibule axis. No invented doors or stairs.
                        distance=abs(cc[i]-dc)
                        if door["width"]/2<distance<=door["width"]/2+1.6*spacing:
                            sill=max(lo+.10,door["z"]+.10)
                            top=max(o["z"]+h,door["z"]+door["height"])
                            top=min(hi-.25,top)
                            if sill<o["z"]-.06 and top-sill>=h:
                                o["z"]=sill;o["height"]=top-sill
                coverage=[wall_and_blockers(f,recipes[t]) for t in TIERS]
                # Atomic groups per bay across floors preserve vertical axes.
                # Lobby group applied as one pair/set, never just one side.
                edits=defaultdict(list)
                for j,(a,b) in enumerate(zip(original,proposed)):
                    if a!=b:edits["lobby" if a["floor"]==0 else str(bay(a))].append(j)
                def fits(j):
                    o=proposed[j];q=rect(o);guard=q.buffer(.025,join_style=2)
                    if o["width"]+.05>=spacing+1e-6:return False
                    if not clear(f,obs,o["u"],o["u"]+o["width"]):return False
                    if any(guard.intersection(rect(b).buffer(.025,join_style=2)).area>1e-9 for k,b in enumerate(proposed) if k!=j):return False
                    return all(w.buffer(1e-5).covers(guard) and b.intersection(guard).area<1e-8 for w,b in coverage)
                for group,js in edits.items():
                    if all(fits(j) for j in js):
                        for j in js:f["openings"][j]=proposed[j];changed.append(proposed[j]["id"])
                    else:rejected.append(group)
                # If structural groups cannot be implemented coherently, restore
                # all upper-row changes rather than leaving accidental gaps.
                if any(x!="lobby" for x in rejected):
                    for j,o in enumerate(original):
                        if o["floor"]>0:f["openings"][j]=deepcopy(o)
                    changed=[o["id"] for a,o in zip(original,f["openings"]) if a!=o]
                    reason="upper composition rejected atomically; lobby evaluated"
                else:reason="balanced typed composition; existing centers retained"
        report.append(dict(facade=f["id"],system=system,party=f["party"],reason=reason,
                    changed_ids=changed,rejected_groups=rejected,before=before,after=band_metrics(f,f["openings"])))
    for t in TIERS:
        out[t]["plan"]["architecture"]["facades"]=deepcopy(faces)
        assert out[t]["keys"]==recipes[t]["keys"] and out[t]["plan"]["parts"]==recipes[t]["plan"]["parts"]
    return out,report
