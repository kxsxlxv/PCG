"""A01 private, existing PCG2 recipe bridge; no shared dispatch activation.

Encoder/roundtrip/manifold reused from A02 occupied_export.py (blob
6f238f7754764847dcd3e55ac1857c307768d8e3); section ownership and guards are A01-specific.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict,replace
import hashlib,json,math,struct
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon,LineString
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.adler import BY_ID
from .grammar import plan
from .occupied_pilot import ARCHIVE,IDS,compact_proposal,audit_case
from .occupied_research import compile_research_shell

TIERS=("Near","Lite","Far")
BUDGETS={"Near":2200,"Lite":733,"Far":300}
FLOAT_EPS=2e-5
MAT={"base":"concrete","trim":"concrete","slab":"balcony_slab","wall":"wall","roof":"roof","cutout_balcony":"pcg_cutout_balcony"}
GUARD_HEIGHT=1.10

def require(ok,msg):
    if not ok:raise ValueError(msg)

def normal(tri):
    q=np.asarray(tri,float);n=np.cross(q[1]-q[0],q[2]-q[0]);l=np.linalg.norm(n)
    require(np.isfinite(q).all() and l>1e-9,"degenerate triangle")
    return n/l

def manifold(tris):
    # Independent welded directed incidence, no duplicate/opposed caps.
    def k(p):return tuple(float(x) for x in p)
    edges=Counter();faces=set();vol=0.
    for tri in tris:
        normal(tri);a,b,c=map(k,tri);face=tuple(sorted((a,b,c)))
        require(face not in faces,"duplicate triangle");faces.add(face)
        edges.update(((a,b),(b,c),(c,a)))
        vol+=float(np.dot(a,np.cross(b,c)))/6
    require(all(v==1 and edges[b,a]==1 for (a,b),v in edges.items()),"nonmanifold directed incidence")
    require(vol>0,"nonpositive signed volume")
    return vol



def surface_material(part):
    return "concrete" if part["family"]=="terrace_paving" else MAT[part["role"]]

def canonical(spec, *, general=False):
    audit=audit_case(spec,general=general)
    bid=spec["building_id"]
    fp=Footprint(bid,spec["footprint"]["exterior"],spec["footprint"]["holes"])
    proposal,_=compact_proposal(fp,spec,general=general)
    shell=compile_research_shell(proposal)
    sections=proposal["sections"]
    require(len(sections)==2,"initial nested two-section contract")
    plates=[Polygon(s["exterior"],s["holes"]) for s in sections]
    terrace=plates[0].difference(plates[1]);z=sections[0]["z1"]
    faces=[];accesses=[]
    for i,sec in enumerate(sections):
        sf=fp if i==0 else Footprint(sec["id"],sec["exterior"],sec["holes"])
        start,end=sec["floor_start"],sec["floor_end"]
        local,front,overrides=plan(sf,BY_ID[spec["archetype"]],end-start,sec["z1"]-sec["z0"],(),spec["seed"])
        for f in local.facades:
            row=asdict(f);row["profile"]=asdict(overrides.get(f.id,local.profile))
            row["section"]=sec["id"];row["floor_interval"]=[start,end];row["z_interval"]=[sec["z0"],sec["z1"]]
            row["openings"]=[]
            for o in f.openings:
                q=asdict(replace(o,floor=o.floor+start,z=o.z+sec["z0"]))
                if i and o.role=="door":
                    # Conservative landing: full doorway width, 0.6m clear
                    # depth outside upper wall and inside the lower terrace.
                    landing=Polygon([f.point(u,0,-d)[:2] for u,d in
                        ((o.u,.02),(o.u+o.width,.02),(o.u+o.width,.62),(o.u,.62))])
                    if not terrace.covers(landing) or landing.distance(plates[0].boundary)<.10:
                        continue
                    q["access_kind"]="terrace";accesses.append(dict(id=o.id,facade=f.id,landing=list(landing.exterior.coords)[:-1]))
                row["openings"].append(q)
            faces.append(row)
    require(len(accesses)==1,"no unique supported terrace entrance")
    vertices=np.asarray(shell["vertices"],float)
    parts={};walltris=defaultdict(list)
    for indices,role in zip(shell["triangles"],shell["roles"],strict=True):
        tri=vertices[list(indices)]
        if role=="wall":
            matches=[]
            for f in faces:
                n=np.array(f["outward"]);t=np.array([-n[1],n[0]])
                q=tri[:,:2]-np.array(f["start"]);u=q@t
                if (np.max(np.abs(q@n))<2e-7 and u.min()>=-2e-7 and u.max()<=f["length"]+2e-7
                    and np.allclose([tri[:,2].min(),tri[:,2].max()],f["z_interval"],atol=2e-7,rtol=0.)
                    and np.dot(normal(tri)[:2],n)>.99999):
                    matches.append(f)
            require(len(matches)==1,"wall ownership")
            f=matches[0];mid=f["id"].replace(":facade:",":wall:")
            n=np.array(f["outward"]);t=np.array([-n[1],n[0]])
            uv=np.column_stack((tri[:,:2]@t,tri[:,2])).tolist()
            family="wall";walltris[f["id"]].append(tri)
        else:
            mid=bid+":occupied:"+role;uv=tri[:,:2].tolist()
            family="concrete" if role=="base" else "terrace_paving" if role=="terrace" else "roof"
            role="base" if role=="base" else "roof"
        p=parts.setdefault(mid,dict(module=mid,role=role,kind="shell",family=family,triangles=[],uv=[]))
        p["triangles"].append(tri.tolist());p["uv"].append(uv)
    require(set(walltris)=={f["id"] for f in faces},"missing facade")
    require(all(len(t)==2 for t in walltris.values()),"wall triangle ownership")
    require(math.isclose(manifold([t for p in parts.values() for t in p["triangles"]]),shell["volume_m3"],rel_tol=1e-8),"volume")
    # Full perimeter actual guard geometry: existing alpha-tested picket
    # cards, continuous corner-to-corner, no per-picket mesh overhead.
    # This is visual architecture, not a structural/code certification.
    guards=[];edges=[]
    ring=list(plates[0].exterior.coords)
    for i,(a,b) in enumerate(zip(ring,ring[1:])):
        L=math.dist(a,b);require(L>1e-5,"degenerate guard")
        p,q=(*a,z),(*b,z);P,Q=(*a,z+GUARD_HEIGHT),(*b,z+GUARD_HEIGHT)
        guards.append(dict(module=f"{bid}:terrace:guard:{i}",role="cutout_balcony",kind="terrace_guard_card",
            family="painted_rail",triangles=[[p,q,Q],[p,Q,P]],uv=[[(0,0),(L,0),(L,1)],[(0,0),(L,1),(0,1)]]))
        edges.append(LineString((a,b)))
    require(plates[0].boundary.symmetric_difference(unary_union(edges)).length<1e-7,"guard perimeter gap")
    require(all(terrace.buffer(1e-8).covers(e) for e in edges),"guard lacks support")
    levels=[spec["eave_m"]*i/spec["floors"] for i in range(spec["floors"]+1)]
    for f in faces:
        for i,o in enumerate(f["openings"]):
            require(f["floor_interval"][0]<=o["floor"]<f["floor_interval"][1] and 0<=o["u"]<o["u"]+o["width"]<=f["length"]+1e-7
                and levels[o["floor"]]-1e-8<=o["z"]<o["z"]+o["height"]<=levels[o["floor"]+1]+1e-8,"opening bounds")
            require(all(o["u"]+o["width"]<=p["u"]+1e-7 or p["u"]+p["width"]<=o["u"]+1e-7 or o["z"]+o["height"]<=p["z"]+1e-7 or p["z"]+p["height"]<=o["z"]+1e-7 for p in f["openings"][:i]),"opening overlap")
    return dict(audit=audit,sections=sections,facades=faces,floor_levels=levels,
                profile=asdict(local.profile),parts=list(parts.values()),guards=guards,accesses=accesses,
                guard_length_m=plates[0].length,guard_height_m=GUARD_HEIGHT,volume_m3=shell["volume_m3"])

def tier_recipe(spec,canonical,tier,baseline=None):
    require(tier in TIERS,"unknown tier")
    baseline=baseline or {}
    parts=deepcopy(canonical["parts"]);faces=deepcopy(canonical["facades"])
    if tier=="Far":
        for f in faces:f["openings"]=[o for o in f["openings"] if o.get("access_kind")!="terrace"]
        for p in parts:
            if p["family"]=="terrace_paving":p["family"]="roof"
    else:
        parts+=deepcopy(canonical["guards"])
    keys=sorted((p["module"],p["role"],-1) for p in parts)
    require(len(keys)==len(set(keys)),"semantic alias")
    count=sum(len(p["triangles"]) for p in parts)
    require(count<=BUDGETS[tier],"triangle cap")
    recipe=dict(plan=dict(id=spec["building_id"],use="apartments",
        decision={"archetype":{"id":spec["archetype"]},"actual_roof":"flat"},
        architecture=dict(facades=faces,profile=canonical["profile"],floor_levels=canonical["floor_levels"]),
        parts=parts,roof_appearance=baseline.get("roof_appearance"),
        building_condition={"construction_year":spec["geo"]["construction_year"]} if spec["geo"].get("construction_year") else None),keys=keys)
    return recipe

def encode(recipe):
    keys={tuple(k):i for i,k in enumerate(recipe["keys"])};rows=defaultdict(list)
    for part in recipe["plan"]["parts"]:
        idx=keys[(part["module"],part["role"],-1)]
        for tri,uv in zip(part["triangles"],part["uv"],strict=True):
            n=normal(tri)
            for p,tc in zip(tri,uv,strict=True):rows[surface_material(part)].append((p,n,tc,(idx,0)))
    blob=bytearray(struct.pack("<4si",b"PCG2",len(rows)))
    for mat,rr in sorted(rows.items()):
        s=mat.encode("ascii");n=len(rr)
        blob+=struct.pack("<i",len(s))+s+struct.pack("<ii",n,n)
        for i,w in enumerate((3,3,2,2)):blob+=np.asarray([row[i] for row in rr],dtype="<f4").reshape(n,w).tobytes()
        blob+=np.arange(n,dtype="<i4").tobytes()
    return bytes(blob),len(rows)

def roundtrip(blob,recipe):
    """Independent PCG2 decoder, verify every float32 triangle, UV and key."""
    off=0
    def unpack(fmt):
        nonlocal off
        require(off+struct.calcsize(fmt)<=len(blob),"truncated PCG2")
        a=struct.unpack_from(fmt,blob,off);off+=struct.calcsize(fmt);return a
    def arr(dtype,n):
        nonlocal off
        d=np.dtype(dtype);require(0<=n<=100000 and off+n*d.itemsize<=len(blob),"bad PCG2 array")
        a=np.frombuffer(blob,dtype=d,count=n,offset=off);off+=a.nbytes;return a
    magic,n=unpack("<4si");require(magic==b"PCG2" and 0<n<=len(set(MAT.values()))+1,"PCG2 header")
    expected={}
    for part in recipe["plan"]["parts"]:
        idx=[tuple(k) for k in recipe["keys"]].index((part["module"],part["role"],-1))
        expected[idx]=(part,surface_material(part))
    seen=defaultdict(list);mats=set()
    for _ in range(n):
        size,=unpack("<i");require(0<size<=32 and off+size<=len(blob),"material name")
        mat=blob[off:off+size].decode("ascii");off+=size
        require(mat in set(MAT.values()) and mat not in mats,"unexpected material");mats.add(mat)
        vc,ic=unpack("<ii");require(0<vc==ic<=6600 and ic%3==0,"index count")
        p,no,uv,layout=[arr("<f4",vc*d).reshape(vc,d) for d in (3,3,2,2)]
        ix=arr("<i4",ic)
        require(np.array_equal(ix,np.arange(vc)) and np.isfinite(np.c_[p,no,uv,layout]).all(),"mesh index or finite field")
        for j in range(0,vc,3):
            k=int(layout[j,0]);require(k in expected and np.all(layout[j:j+3]==[k,0]),"semantic key mismatch")
            part,material=expected[k];require(mat==material,"wrong material role")
            at=len(seen[k]);require(at<len(part["triangles"]),"extra triangle")
            require(np.array_equal(p[j:j+3],np.asarray(part["triangles"][at],dtype="<f4")) and np.array_equal(uv[j:j+3],np.asarray(part["uv"][at],dtype="<f4")),"vertex or UV mismatch")
            require(np.max(np.abs(no[j:j+3]-normal(p[j:j+3])))<FLOAT_EPS,"native normal mismatch")
            seen[k].append(p[j:j+3].astype(float).tolist())
    require(off==len(blob) and set(seen)==set(expected),"unmapped native key")
    require(all(len(seen[k])==len(expected[k][0]["triangles"]) for k in seen),"missing triangle")
    shell=[t for k,ts in seen.items() if expected[k][0]["kind"]=="shell" for t in ts]
    vol=manifold(shell)
    for k,ts in seen.items():
        if expected[k][0]["kind"] in ("terrace_guard_solid","opaque_relief_solid"):manifold(ts)
    return dict(triangles=sum(map(len,seen.values())),semantic_keys=len(seen),surfaces=n,quantized_shell_volume_m3=vol,sha256=hashlib.sha256(blob).hexdigest())



def export_case(spec,baseline,dest):
    for k in ("building_id","footprint","geo","floors","top_m","eave_m","seed","party_edges","obstacles"):
        require(spec[k]==baseline[k],f"baseline source mismatch {k}")
    c=canonical(spec);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    report={}
    for tier in TIERS:
        recipe=tier_recipe(spec,c,tier,baseline)
        blob,surfaces=encode(recipe);row=roundtrip(blob,recipe)
        require(math.isclose(row["quantized_shell_volume_m3"],c["volume_m3"],rel_tol=2e-6),"float32 volume drift")
        suffix="" if tier=="Near" else "-"+tier
        (dest/(tier+".pcgm")).write_bytes(blob)
        (dest/("semantic-input"+suffix+".json")).write_text(json.dumps(recipe,allow_nan=False),encoding="utf-8")
        report[tier]=dict(row,components=[],guard_triangles=0 if tier=="Far" else 2*len(c["guards"]),
            terrace_access=tier!="Far",shell_triangles=c["audit"]["shell_triangles"])
    metadata=dict(baseline)
    metadata.update(occupied_section_experiment=True,occupied_sections=c["sections"],facades=c["facades"],floor_levels=c["floor_levels"])
    for k in ("shell","modules","lite_modules","far_facades","lite_facades"):metadata.pop(k,None)
    (dest/"plan.json").write_text(json.dumps(metadata,allow_nan=False),encoding="utf-8")
    (dest/"occupied-plan.json").write_text(json.dumps(c,allow_nan=False),encoding="utf-8")
    (dest/"mesh-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report
