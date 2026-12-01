"""Opt-in A01 ground sectional card repair. No default dispatch.

A full ground-floor painted-trim guard card is not a balcony guard.
Only remove cards that are demonstrably covering an existing aperture on
their own exposed facade. Preserve other geometry, all openings and Far.
"""
from copy import deepcopy
import numpy as np

def key(part):
    return (part["module"],part["role"],part.get("face",-1))

def conflicts(recipe):
    plan=recipe["plan"]
    if plan.get("use")!="apartments":
        return []
    floors=plan["architecture"]["floor_levels"]
    fs={f["id"]:f for f in plan["architecture"]["facades"]}
    entries={fid:[] for fid in fs}
    for e in (plan.get("reference_grammar") or {}).get("entries",[]):
        u,z,U,Z=e["rect"]
        entries[e["facade"]].append(dict(id=e["id"],floor=0,u=u,z=z,width=U-u,height=Z-z))
    rows=[]
    for p in plan["parts"]:
        if (p["role"],p["kind"],p["family"])!=("sectional","detail","painted_trim"):
            continue
        if ":sectional:" not in p["module"] or len(p["triangles"])!=12:
            continue
        fid=p["module"].rsplit(":sectional:",1)[0]
        if fid not in fs:continue
        f=fs[fid]
        if f["party"] or f["courtyard"] or f.get("floor_interval",[0])[0]!=0:
            continue
        xyz=np.asarray(p["triangles"],float).reshape(-1,3)
        a=np.asarray(f["start"],float)
        t=(np.asarray(f["end"],float)-a)/f["length"]
        n=np.asarray(f["outward"],float)
        u=(xyz[:,:2]-a)@t;d=(xyz[:,:2]-a)@n
        lo,hi=float(u.min()),float(u.max())
        z,Z=float(xyz[:,2].min()),float(xyz[:,2].max())
        if not (lo>=-.01 and hi<=f["length"]+.01 and hi-lo>=1.0 and floors[0]-.01<=z<=floors[0]+.5 and Z<=floors[1]+.01 and Z-z>=1.0 and d.min()>=-.05 and .025<=d.max()<=.10):
            continue
        hits=[]
        for o in [*f["openings"],*entries[fid]]:
            if o["floor"]!=0:continue
            w=min(hi,o["u"]+o["width"])-max(lo,o["u"])
            height=min(Z,o["z"]+o["height"])-max(z,o["z"])
            if w>.05 and height>.05:
                hits.append(dict(id=o["id"],overlap_m2=float(w*height)))
        if hits:
            rows.append(dict(key=list(key(p)),host=fid,rect=[lo,z,hi,Z],overlaps=hits,triangles=12))
    return rows

def repair(recipe,allowed_keys):
    """Remove only complete, unambiguous conflict keys. Caller sets scope."""
    result=deepcopy(recipe)
    allowed={tuple(k) for k in allowed_keys}
    candidates={tuple(row["key"]):row for row in conflicts(recipe)}
    if not allowed<=set(candidates):
        raise ValueError("unverified sectional repair key")
    parts=result["plan"]["parts"]
    for k in allowed:
        if sum(key(p)==k for p in parts)!=1:raise ValueError("ambiguous sectional key")
    result["plan"]["parts"]=[p for p in parts if key(p) not in allowed]
    result["keys"]=[k for k in result["keys"] if tuple(k) not in allowed]
    if len(result["keys"])!=len(recipe["keys"])-len(allowed):
        raise ValueError("semantic key mismatch")
    assert result["plan"]["architecture"]==recipe["plan"]["architecture"]
    return result,[candidates[k] for k in sorted(allowed)]
