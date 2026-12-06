"""V3 horizontal gallery LOD: explicit aligned bands, not arbitrary sampling.

Only reuse verified Near assemblies and Far ordinary-window fallback.
Do not apply the horizontal grammar to the stacked-frame archetype.
"""
from collections import defaultdict
from copy import deepcopy
from itertools import combinations
import math
import numpy as np
from .lite_balcony_rebalance import assemblies,key

def propose(source,recipes,cap=733):
    if source.get("archetype")!="horizontal_terraces":
        return deepcopy(recipes["Lite"]),dict(decision="unsupported_profile")
    near,lite,far=(recipes[t] for t in ("Near","Lite","Far"))
    n,l=assemblies(near),assemblies(lite)
    def fallback(reason):return deepcopy(lite),dict(decision=reason)
    if not l or not set(l)<=set(n) or any(n[k]!=l[k] for k in l):return fallback("unverified_assembly_subset")
    faces={f["id"]:f for f in lite["plan"]["architecture"]["facades"]}
    oldkeys={key(p) for a in l.values() for p in a["parts"]}
    fixed=[p for p in lite["plan"]["parts"] if key(p) not in oldkeys]
    nearparts=defaultdict(list)
    for p in near["plan"]["parts"]:nearparts[key(p)].append(p)
    if any(p not in nearparts.get(key(p),[]) for p in fixed):return fallback("unverified_nonbalcony_geometry")
    oldops={o["id"]:o for f in faces.values() for o in f["openings"]}
    farops={o["id"]:o for f in far["plan"]["architecture"]["facades"] for o in f["openings"]}
    lid={a["opening"]["id"] for a in l.values()}
    for a in n.values():
        o=a["opening"];other=farops.get(o["id"])
        if (not other or other["role"]!="window" or other.get("access_kind")=="terrace" or
            other["floor"]!=o["floor"] or abs(other["u"]-o["u"])>1e-6 or
            abs(other["width"]-o["width"])>1e-6 or abs(other["z"]+other["height"]-o["z"]-o["height"])>1e-6):
            return fallback("ordinary_fallback_unverified")
        if oldops.get(o["id"])!=(o if o["id"] in lid else other):return fallback("tier_opening_mismatch")
    # Keep exact old triangle ceiling; no budget inflation.
    original=sum(len(p["triangles"]) for p in lite["plan"]["parts"])
    capacity=(min(cap,original)-sum(len(p["triangles"]) for p in fixed))//18
    if capacity<8:return fallback("insufficient_budget")
    levels=lite["plan"]["architecture"]["floor_levels"];nf=len(levels)-1
    lower=defaultdict(dict);upper=defaultdict(dict)
    for mid,a in n.items():
        f=faces[a["host"]];k=a["opening"]["floor"]
        group=lower if f.get("floor_interval",(0,nf))[0]==0 else upper
        group[a["stack"]][k]=mid
    if not 2<=len(lower)<=12 or not 1<=len(upper)<=12:return fallback("unsupported_group_count")
    lower_span=min(faces[n[next(iter(row.values()))]["host"]].get("floor_interval",(0,nf))[1] for row in lower.values())
    if not 7<=lower_span<=40:return fallback("unsupported_lower_span")
    dirs=np.asarray([(math.cos(i*math.pi/4),math.sin(i*math.pi/4)) for i in range(8)])
    signatures={}
    for mid,a in n.items():
        f=faces[a["host"]];slab=next(p for p in a["parts"] if p["role"]=="slab")
        xyz=np.asarray(slab["triangles"],float).reshape(-1,3)
        depth=float(np.ptp(xyz[:,:2]@np.asarray(f["outward"],float)))
        height=float(np.ptp(xyz[:,2]))
        signatures[mid]=np.r_[np.maximum(0.,dirs@np.asarray(f["outward"],float))*a["width"]*(height+1.10),a["width"]*depth]
    def area(ids):return np.sum([signatures[k] for k in sorted(ids)],axis=0) if ids else np.zeros(9)
    total=area(n);oldarea=area(l);valid=total[:8]>1e-8
    if not valid.any() or oldarea[8]<=0:return fallback("no_directional_evidence")
    def score(ids):
        a=area(ids);ratio=a[:8][valid]/total[:8][valid]
        return (round(float(ratio.min()),8),round(float(ratio.mean()),8),round(float(a[8]/total[8]),8))
    oldscore=score(l);oldhosts={a["host"] for a in l.values() if a["stack"] in lower}
    def band_options(target):
        options=[]
        # Common floor ranges anchored around thirds of the actual lower
        # volume. Only complete contiguous blocks of 2 or 3 floors.
        for count in (2,3):
            start=max(1,min(lower_span-count,int(round(target-count/2))))
            floors=tuple(range(start,start+count))
            eligible=[k for k in sorted(lower) if all(j in lower[k] for j in floors)]
            for size in range(2,min(4,len(eligible))+1):
                for keys in combinations(eligible,size):
                    hosts={n[lower[k][floors[0]]]["host"] for k in keys}
                    if not any(sum(a*b for a,b in zip(faces[f]["outward"],faces[g]["outward"]))<=.5 for f in hosts for g in hosts):continue
                    ids=frozenset(lower[k][j] for k in keys for j in floors)
                    if len(ids)<=capacity:
                        options.append((floors,keys,hosts,ids))
        return options
    lo=band_options((lower_span-1)/3);hi=band_options(2*(lower_span-1)/3)
    if not lo or not hi:return fallback("no_coherent_lower_bands")
    crowns=[]
    for k,row in sorted(upper.items()):
        floors=sorted(row)
        if len(floors)>=2 and floors==list(range(floors[0],floors[-1]+1)):
            crowns.append((k,frozenset(row.values())))
    if not crowns:return fallback("no_full_upper_stack")
    best=None
    for A in lo:
        for B in hi:
            if B[0][0]-A[0][-1]<2 or not (A[2]|B[2])&oldhosts:continue
            base=A[3]|B[3]
            if len(base)>=capacity:continue
            # At least one complete crown stack; bounded 1–3 choices.
            for count in range(1,min(3,len(crowns))+1):
                for items in combinations(crowns,count):
                    ids=base.union(*(q[1] for q in items))
                    if not math.ceil(.8*len(l))<=len(ids)<=capacity:continue
                    a=area(ids)
                    if a[8]<.85*oldarea[8]:continue
                    q=score(ids)
                    if q[0]<oldscore[0]+.05 or q[1]<oldscore[1]-1e-8:continue
                    rank=(q,len(ids),tuple(sorted(ids)))
                    if best is None or rank>best[0]:best=(rank,ids,A,B,items)
    if best is None:return fallback("no_projected_gain")
    _,ids,A,B,items=best
    result=deepcopy(lite);p=result["plan"]
    extra=[deepcopy(q) for k in sorted(ids) for q in n[k]["parts"]]
    p["parts"]=deepcopy(fixed)+extra
    result["keys"]=sorted([tuple(k) for k in result["keys"] if tuple(k) not in oldkeys]+[key(q) for q in extra])
    assert len(result["keys"])==len(set(result["keys"]))
    wanted={n[k]["opening"]["id"]:n[k]["opening"] for k in ids}
    for f in p["architecture"]["facades"]:
        f["openings"]=[deepcopy(wanted[o["id"]] if o["id"] in wanted else farops[o["id"]] if o["id"] in lid else o) for o in f["openings"]]
    actual=assemblies(result);assert set(actual)==set(ids)
    count=sum(len(q["triangles"]) for q in p["parts"]);assert count<=min(original,cap)
    before,after=area(l),area(ids)
    return result,dict(decision="candidate",before=len(l),after=len(ids),triangles_before=original,triangles_after=count,
        lower_bands=[dict(floors=list(x[0]),stacks=list(x[1])) for x in (A,B)],upper_stacks=[q[0] for q in items],
        score_before=list(oldscore),score_after=list(score(ids)),directional_before=(before[:8][valid]/total[:8][valid]).tolist(),
        directional_after=(after[:8][valid]/total[:8][valid]).tolist(),
        top_before=float(before[8]/total[8]),top_after=float(after[8]/total[8]),
        added=sorted(ids-set(l)),removed=sorted(set(l)-ids),
        changed_openings=sorted({n[k]["opening"]["id"] for k in ids^set(l)}),production_eligible=False)
