"""Reallocate complete, already proven Near balcony stacks into Lite.

Opt-in only for occupied profiles. Preserve source shell, all non-balcony
parts, Far, window IDs and physical balcony/door coupling. A better
CPU visibility score is not native artistic acceptance.
"""
from copy import deepcopy
from collections import defaultdict
import math
import numpy as np

def key(p):
    return (p["module"],p["role"],p.get("face",-1))

def assemblies(r):
    plan=r["plan"];faces={f["id"]:f for f in plan["architecture"]["facades"]}
    grouped=defaultdict(list)
    for p in plan["parts"]:
        if ":balcony:" not in p["module"]:continue
        if p["role"]=="slab" and p.get("assembly")==p["module"]:
            grouped[p["module"]].append(p)
        elif p["role"]=="cutout_balcony" and p["kind"]=="balcony_guard_card_union":
            # compact_guard_cards retains the :guard suffix of the assembly.
            if not p["module"].endswith(":guard"):raise ValueError("unexpected compact guard key")
            grouped[p["module"].removesuffix(":guard")].append(p)
    result={};seen=set()
    for mid,parts in sorted(grouped.items()):
        slab=[p for p in parts if p["role"]=="slab"]
        guard=[p for p in parts if p["role"]=="cutout_balcony"]
        if len(slab)!=1 or len(guard)!=1 or len(slab[0]["triangles"])!=12 or len(guard[0]["triangles"])!=6:
            raise ValueError(f"incomplete occupied balcony assembly {mid}: slabs={len(slab)}, guards={len(guard)}")
        f=faces[slab[0]["host"]]
        if f["party"] or f["courtyard"]:raise ValueError("protected facade")
        p=np.asarray(slab[0]["triangles"],float).reshape(-1,3)
        a=np.asarray(f["start"],float);t=(np.asarray(f["end"],float)-a)/f["length"]
        u=(p[:,:2]-a)@t;z=float(p[:,2].max())
        matches=[o for o in f["openings"] if o["role"]=="balcony_door" and abs(o["z"]-z)<1e-4 and u.min()-1e-4<=o["u"] and o["u"]+o["width"]<=u.max()+1e-4]
        if len(matches)!=1 or matches[0]["id"] in seen:raise ValueError("unmapped balcony access")
        o=matches[0];seen.add(o["id"])
        result[mid]=dict(parts=parts,host=f["id"],opening=o,stack=mid.rsplit(":",1)[0],width=float(u.max()-u.min()))
    return result

def rebalance(recipes,cap=733):
    if set(recipes)!={"Near","Lite","Far"}:raise ValueError("LOD contract")
    near,lite,far=(recipes[t] for t in ("Near","Lite","Far"))
    n,l=assemblies(near),assemblies(lite)
    if not l or not set(l)<=set(n):return deepcopy(lite),dict(decision="no_proven_subset")
    if any(n[k]!=l[k] for k in l):raise ValueError("LOD assembly drift")
    # Every unchanged Lite part must be a proven identical Near part so the
    # candidate Near assemblies are already known to coexist with it. Never
    # promote through a tier-specific slab, railing, canopy or relief.
    nearparts=defaultdict(list)
    for p in near["plan"]["parts"]:nearparts[key(p)].append(p)
    old_balcony_keys={key(p) for a in l.values() for p in a["parts"]}
    if any(p not in nearparts.get(key(p),[]) for p in lite["plan"]["parts"] if key(p) not in old_balcony_keys):
        return deepcopy(lite),dict(decision="tier_specific_nonbalcony_geometry")
    faces={f["id"]:f for f in lite["plan"]["architecture"]["facades"]}
    upper={f["id"]:f.get("floor_interval",(0,))[0]>0 for f in faces.values()}
    fs=[f for f in faces.values() if not f["party"] and not f["courtyard"] and not upper[f["id"]]]
    main=max(fs,key=lambda f:(any(o["role"]=="door" for o in f["openings"]),f["length"],f["id"]))
    far_ops={o["id"]:o for f in far["plan"]["architecture"]["facades"] for o in f["openings"]}
    lite_ops={o["id"]:o for f in faces.values() for o in f["openings"]}
    # Only use rows with exact known ordinary Far fallback. Terrace access
    # suppression is a separate rule and is never repurposed as a balcony.
    for a in n.values():
        o=a["opening"];other=far_ops.get(o["id"])
        if not other or other["role"]!="window" or other.get("access_kind")=="terrace" or other["floor"]!=o["floor"] or abs(other["u"]-o["u"])>1e-6 or abs(other["width"]-o["width"])>1e-6 or abs(other["z"]+other["height"]-o["z"]-o["height"])>1e-6:
            return deepcopy(lite),dict(decision="ordinary_fallback_unverified")
        expected=o if any(x["opening"]["id"]==o["id"] for x in l.values()) else other
        if lite_ops.get(o["id"])!=expected:
            return deepcopy(lite),dict(decision="tier_specific_opening")
    groups=defaultdict(set)
    for k,a in n.items():groups[a["stack"]].add(k)
    if any(g&set(l) and not g<=set(l) for g in groups.values()):
        return deepcopy(lite),dict(decision="original_partial_stack")
    original=sum(len(p["triangles"]) for p in lite["plan"]["parts"])
    fixed=original-18*len(l)
    room=(max(cap,original)-fixed)//18
    def score(keys):
        hosts={n[k]["host"] for k in keys}
        # Prefer multiple broad elevations and both actual vertical sections;
        # coherent stack width is a secondary flight-scale proxy, not a
        # measurement of raster realism.
        breadth=sum(min(1.,faces[f]["length"]/max(1.,main["length"])) for f in hosts)
        both=int(any(upper[f] for f in hosts) and any(not upper[f] for f in hosts))
        frontal=sum(n[k]["width"] for k in keys if sum(a*b for a,b in zip(faces[n[k]["host"]]["outward"],main["outward"]))>.7)
        return (round(breadth+both*.75,6),round(frontal,6),len(keys),round(sum(n[k]["width"] for k in keys),6))
    # Keep one original principal stack, then bounded deterministic beam
    # search. Whole stacks only. Never spend the budget on partial rows.
    primary=[g for g in groups.values() if g<=set(l) and n[min(g)]["host"]==main["id"]]
    pinned=max(primary,key=lambda g:(len(g),tuple(sorted(g)))) if primary else set()
    states={len(pinned):[frozenset(pinned)]}
    for _,g in sorted(groups.items()):
        if g&pinned:continue
        next_states={k:list(v) for k,v in states.items()}
        for count,rows in states.items():
            if count+len(g)>room:continue
            next_states.setdefault(count+len(g),[]).extend(v|g for v in rows)
        states={k:sorted(set(v),key=lambda q:(score(q),tuple(sorted(q))),reverse=True)[:32] for k,v in next_states.items()}
    oldset=frozenset(l);minimum=math.ceil(.8*len(l))
    candidates=[v for count,rr in states.items() if count>=minimum for v in rr]+[oldset]
    best=max(candidates,key=lambda v:(score(v),tuple(sorted(v))))
    if score(best)<=score(oldset):
        return deepcopy(lite),dict(decision="retain_original",score=list(score(oldset)),balconies=len(l))
    result=deepcopy(lite);p=result["plan"]
    oldkeys={key(q) for a in l.values() for q in a["parts"]}
    extra=[deepcopy(q) for k in sorted(best) for q in n[k]["parts"]]
    newkeys={key(q) for q in extra}
    p["parts"]=[q for q in p["parts"] if key(q) not in oldkeys]+extra
    result["keys"]=sorted([tuple(k) for k in result["keys"] if tuple(k) not in oldkeys]+list(newkeys))
    assert len(result["keys"])==len(set(result["keys"]))
    openings={a["opening"]["id"]:a["opening"] for k,a in n.items() if k in best}
    prior_ids={a["opening"]["id"] for a in l.values()}
    for f in p["architecture"]["facades"]:
        f["openings"]=[deepcopy(openings[o["id"]] if o["id"] in openings else far_ops[o["id"]] if o["id"] in prior_ids else o) for o in f["openings"]]
    total=sum(len(q["triangles"]) for q in p["parts"])
    assert total==fixed+18*len(best)<=max(cap,original)
    actual=assemblies(result);assert set(actual)==set(best)
    return result,dict(decision="candidate",before=len(l),after=len(best),triangles_before=original,triangles_after=total,
                       score_before=list(score(oldset)),score_after=list(score(best)),added=sorted(best-oldset),removed=sorted(oldset-best),
                       changed_openings=sorted({n[k]["opening"]["id"] for k in best^oldset}),production_eligible=False)
