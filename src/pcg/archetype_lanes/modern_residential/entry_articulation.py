"""Stage24 optional small entrance articulation; common opaque canopy role.

Retain exact base geometry, actual doorway identities, no new material or
shader. Add only physically attached opaque canopies on safe ground entries.
Far unchanged; Near and Lite share any retained assembly. Separate candidate
from first semantic-only archive audit; no default dispatch.
"""
from copy import deepcopy
import math
import numpy as np
from shapely.geometry import Polygon
from .quality_rework import TIERS,EPS,clear,rectangle,face_span
from .occupied_export import manifold,normal

CAP={"Near":2200,"Lite":733,"Far":300}

def ground_doors(plan):
    fs={f["id"]:f for f in plan["architecture"]["facades"]}
    levels=plan["architecture"]["floor_levels"]
    result={}
    for f in fs.values():
        if f["party"] or f["courtyard"] or face_span(f,levels)[0]!=0:continue
        for o in f["openings"]:
            if o["role"]=="door" and o["floor"]==0 and o.get("access_kind")!="terrace":
                result[o["id"]]=(f,o)
    for e in (plan.get("reference_grammar") or {}).get("entries",[]):
        f=fs[e["facade"]]
        if f["party"] or f["courtyard"] or face_span(f,levels)[0]!=0:continue
        u,z,U,Z=e["rect"];result[e["id"]]=(f,dict(id=e["id"],role="door",floor=0,u=u,z=z,width=U-u,height=Z-z))
    return result

def box(f,entry,u,U,z,Z,depth):
    a=np.asarray(f["start"],float);t=(np.asarray(f["end"],float)-a)/f["length"];n=np.asarray(f["outward"],float)
    v=np.asarray([(*(a+t*x+n*d),zz) for zz in (z,Z) for x,d in ((u,0.),(U,0.),(U,depth),(u,depth))],dtype="<f4").astype(float)
    ctr=v.mean(axis=0);tris=[];uv=[]
    for face in ((0,1,2,3),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
        for idx in ((face[0],face[1],face[2]),(face[0],face[2],face[3])):
            tri=v[list(idx)];nn=normal(tri)
            if np.dot(nn,tri.mean(axis=0)-ctr)<0:tri=tri[[0,2,1]];nn=normal(tri)
            tris.append(tri.tolist())
            tc=tri[:,:2] if abs(nn[2])>.9 else np.column_stack((tri[:,:2]@np.array([-nn[1],nn[0]]),tri[:,2]))
            uv.append(tc.tolist())
    volume=manifold(tris)
    if not math.isclose(volume,(U-u)*(Z-z)*depth,rel_tol=1e-4,abs_tol=1e-6):raise ValueError("canopy volume")
    return dict(module=entry+":stage24_canopy",role="canopy",kind="module",family="painted_trim",triangles=tris,uv=uv)

def add_canopies(source,recipes,caps=None):
    if set(recipes)!=set(TIERS) or source.get("use")!="apartments" or not isinstance(source.get("obstacles"),list):
        raise ValueError("source/tier contract")
    caps=CAP if caps is None else caps
    if set(caps)!=set(TIERS):raise ValueError("budget contract")
    out=deepcopy(recipes);plans={t:out[t]["plan"] for t in TIERS}
    levels=plans["Near"]["architecture"]["floor_levels"]
    if len(levels)!=source["floors"]+1 or abs(levels[-1]-source["eave_m"])>EPS:raise ValueError("source height")
    if any(p["id"]!=source["building_id"] or p["architecture"]["floor_levels"]!=levels for p in plans.values()):raise ValueError("source identity")
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    host=Polygon(source["footprint"]["exterior"],source["footprint"].get("holes",[]))
    if not host.is_valid or any(not p.is_valid for p in obs):raise ValueError("invalid footprint")
    doors={t:ground_doors(p) for t,p in plans.items()}
    parts=[];seen=set()
    for p in plans.values():
        for q in p["parts"]:
            key=repr((q["module"],q["role"],q.get("face",-1),q["triangles"]))
            if key not in seen:seen.add(key);parts.append(q)
    counts={t:sum(len(q["triangles"]) for q in p["parts"]) for t,p in plans.items()}
    report=[]
    for eid,(f,o) in sorted(doors["Near"].items()):
        row=dict(entry=eid,facade=f["id"],decision="");report.append(row)
        if not all(eid in doors[t] and doors[t][eid][1]==o for t in TIERS):
            row["decision"]="different_entry_across_lod";continue
        L=f["length"];u=max(.06,o["u"]-.37);U=min(L-.06,o["u"]+o["width"]+.37)
        z=o["z"]+o["height"]+.10;Z=z+.16;depth=1.15
        if U-u<o["width"]+.30 or Z>levels[1]-.06:
            row["decision"]="insufficient_lintel_or_width";continue
        if any(min(U,q["u"]+q["width"])>max(u,q["u"])+EPS and min(Z,q["z"]+q["height"])>max(z,q["z"])+EPS for q in f["openings"]):
            row["decision"]="opening_conflict";continue
        if rectangle(f,u,U,.015,depth).intersection(host).area>EPS or not clear(f,u,U,z,Z,depth,obs,parts):
            row["decision"]="existing_canopy_or_obstruction";continue
        if not clear(f,o["u"],o["u"]+o["width"],0.,.20,depth,obs,parts):
            row["decision"]="landing_obstructed";continue
        if any(counts[t]+12>caps[t] for t in ("Near","Lite")):
            row["decision"]="budget";continue
        part=box(f,eid,u,U,z,Z,depth)
        for t in ("Near","Lite"):
            plans[t]["parts"].append(deepcopy(part))
            key=(part["module"],part["role"],-1)
            out[t]["keys"]=sorted([tuple(k) for k in out[t]["keys"]]+[key])
            counts[t]+=12
        parts.append(part)
        row.update(decision="added",module=part["module"],triangles=12,width=U-u,depth=depth)
    assert out["Far"]==recipes["Far"]
    assert all(plans[t]["architecture"]==recipes[t]["plan"]["architecture"] for t in TIERS)
    return out,dict(id=source["building_id"],entries=report,triangles=counts)
