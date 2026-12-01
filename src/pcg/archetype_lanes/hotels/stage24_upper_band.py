"""Private A02 Stage24 height-aware hypothesis, NOT a production policy.

Coordinator approval issue 3 comment 7323655119, exact #42 only.
Observed levels=2 are NOT observed metric height or fire-wall clearance.
Assume generous 4.5m/storey, 2m roof allowance, +2m relative datum and
1.5m additional clearance: lower opening edge >=14.5m above host base.
Retain unknown/roof neighbours and service/short return edges.
"""
from copy import deepcopy
import math
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union
from . import stage24_facades as base

HOST="osm:way:207638211"
KNOWN={0:"osm:way:802528486",1:"osm:way:802528481"}
EDGES={4,8,9}
MIN_SILL=14.5
APPROVAL="7323655119"

def repair_upper(spec, recipes, context, *, approval):
    if approval!=APPROVAL or spec.get("building_id")!=HOST:
        raise ValueError("private upper-band approval/host mismatch")
    if context.get("id")!=HOST or context.get("floors")!=spec["floors"] or not math.isclose(context["eave_m"],spec["eave_m"],abs_tol=1e-6):
        raise ValueError("context host drift")
    fp,_=base._context(spec)
    obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in spec["obstacles"]]
    if len(obstacles)!=4 or len(context["neighbors"])!=4:
        raise ValueError("obstacle roster drift")
    for j in range(4):
        row=context["neighbors"][j]
        if row["obstacle"]!=j or row["match_status"]!="unique" or len(row["matches"])!=1:
            raise ValueError("unresolved neighbor provenance")
        match=row["matches"][0]
        if not math.isclose(match["area_m2"],obstacles[j].area,rel_tol=.002,abs_tol=.20):
            raise ValueError("neighbor polygon area drift")
        if j in KNOWN:
            t=match["observations"]
            if match["id"]!=KNOWN[j] or t.get("building")!="hotel" or t.get("building:levels")!="2" or any(k in t for k in ("firewall","fire_wall","height","min_height","building:min_level","layer","roof:height","roof:levels")):
                raise ValueError("height/fire hypothesis invalidated")
    # Verify measured per-obstacle contact, not just neighbor ID/area.
    contacts={(r["ring"],r["edge"]):r for r in context["party_edges"]}
    if set(contacts)!=set(map(tuple,spec["party_edges"])):
        raise ValueError("party edge roster drift")
    for (r,i),row in contacts.items():
        ring=(fp.exterior,*fp.holes)[r]
        line=LineString((ring[i],ring[(i+1)%len(ring)]))
        if not math.isclose(row["length_m"],line.length,abs_tol=1e-6):
            raise ValueError("contact length drift")
        actual={j:line.intersection(o.buffer(base.CONTACT)).length for j,o in enumerate(obstacles)}
        actual={j:v for j,v in actual.items() if v>.01}
        expected={n["obstacle"]:n["contact_m"] for n in row["neighbors"]}
        if actual.keys()!=expected.keys() or any(abs(actual[j]-expected[j])>1e-6 for j in actual):
            raise ValueError("contact provenance drift")
    work,p0=base.repair_recipes(spec,recipes)
    unknown=unary_union([o for j,o in enumerate(obstacles) if j not in KNOWN])
    audit=[]
    for row in p0:
        i=row["edge"]
        rec=dict(row,upper_added=0,upper_ids=[],min_sill_m=MIN_SILL,
                 observed_levels=2,assumed_storey_m=4.5,assumed_roof_m=2.,
                 assumed_relative_datum_m=2.,clearance_m=1.5,
                 production_approved=False)
        audit.append(rec)
        if row["ring"]!=0 or i not in EDGES:continue
        ring=fp.exterior
        line=LineString((ring[i],ring[(i+1)%len(ring)]))
        upper_row=dict(row,blocked_intervals_m=base._blocked_intervals(line,unknown))
        results=[]
        for tier in base.TIERS:
            arch=work[tier]["plan"]["architecture"]
            f=next(f for f in arch["facades"] if f["id"]==row["facade"])
            if f["courtyard"] or f["length"]<6.:raise ValueError("unsupported service/return wall")
            old={o["id"]:o for o in f["openings"]}
            candidates=base._new_windows(f,f.get("profile",arch["profile"]),arch["floor_levels"],
                                        upper_row,unknown,fp.polygon())
            additions=[o for o in candidates if o["z"]>=MIN_SILL and o["id"] not in old]
            for o in additions:
                assert o["role"]=="window" and o["floor"]>0 and o["z"]>=MIN_SILL
                assert not any(min(o["u"]+o["width"],v["u"]+v["width"])>max(o["u"],v["u"]) and min(o["z"]+o["height"],v["z"]+v["height"])>max(o["z"],v["z"]) for v in old.values())
            results.append((f,additions))
        if not all(x[1]==results[0][1] for x in results):
            raise ValueError("upper-band LOD mismatch")
        if results[0][1]:
            for f,ops in results:
                f["party"]=False
                f["openings"]=sorted(f["openings"]+ops,key=lambda o:(o["floor"],o["u"]))
            rec["upper_added"]=len(results[0][1])
            rec["upper_ids"]=[o["id"] for o in results[0][1]]
    return work,audit
