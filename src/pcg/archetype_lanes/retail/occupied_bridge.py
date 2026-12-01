"""A03 private shell-only PCG2/recipe bridge; no shared export activation.

Two coordinator-approved real IDs. Both A/B sides omit non-shell details
deliberately, to isolate occupied massing. Existing material roles only.
The shared semantic compiler is invoked unchanged by the native preflight.
"""
from collections import defaultdict, Counter
from dataclasses import asdict
import hashlib
import json
import math
import struct
from shapely.geometry import Polygon
from pcg import adler
from pcg.footprint import Footprint
from . import design
from .occupied_podium import prototype, face_tris, rounded, volume
from .section_mapping import section_mapping

APPROVED=("osm:way:53276192","osm:way:98468697")
SOURCE_SHA="106ef6741a40d2831feabf63625b90c65185eb01ca6adf8818dbcfe62648e9db"
TIERS=("Near","Lite","Far")
ROLES={"base":"concrete","wall":"wall","roof":"roof","canopy":"concrete","piers":"concrete","parapet":"concrete","equipment":"concrete","slab":"concrete","belt":"concrete"}

def require_case(case, frozen, *, allow_unlisted=False):
    if (not allow_unlisted and case.get("building_id") not in APPROVED) or frozen.get("building_id")!=case["building_id"]:
        raise ValueError("Unapproved occupied pilot")
    for k in ("building_id","seed","use","archetype","floors","top_m","eave_m",
              "roof","observed_roof","observed_height","party_edges"):
        if case[k]!=frozen[k]:raise ValueError("Frozen occupied input drift: "+k)
    fp=Footprint(case["building_id"],**case["footprint"])
    ref=Footprint(frozen["building_id"],**frozen["footprint"])
    if fp.digest()!=ref.digest():raise ValueError("Frozen footprint drift")
    for key in ("horizontal_crs","anchor_easting","anchor_northing","observations_osm","floor_source","height_source","roof_source"):
        if case["geo"][key]!=frozen["geo"][key]:raise ValueError("Frozen provenance drift: "+key)
    if prototype(case) is None:raise ValueError("Unsupported occupied pilot")
    return fp

def wall_triangles(f):
    a,b=f["start"],f["end"];z,Z=f["z"],f["Z"]
    x,y,X,Y=[rounded(p) for p in ((*a,z),(*b,z),(*a,Z),(*b,Z))]
    return [(x,y,Y),(x,Y,X)]

def part(mid,role,triangles,face=None):
    if role not in ROLES:raise ValueError("Unsupported shell role")
    if face is not None:
        a,b=face["start"],face["end"]
        t=tuple((y-x)/face["length"] for x,y in zip(a,b))
        uv=[[(p[0]*t[0]+p[1]*t[1],p[2]) for p in tri] for tri in triangles]
    else:uv=[[(p[0],p[1]) for p in tri] for tri in triangles]
    return dict(module=mid,role=role,kind="shell",family=ROLES[role],triangles=triangles,uv=uv)

def make_recipe(case,frozen,occupied,*,allow_unlisted=False):
    fp=require_case(case,frozen,allow_unlisted=allow_unlisted)
    bid=case["building_id"];a=adler.BY_ID[case["archetype"]]
    levels=[case["top_m"]*i/case["floors"] for i in range(case["floors"]+1)]
    layout,_,overrides=design.plan(fp,a,case["floors"],case["eave_m"],(),case["seed"])
    profile=asdict(layout.profile);parts=[];fs=[]
    if occupied:
        model=prototype(case);mapping=section_mapping(case)
        if mapping is None:raise ValueError("No valid section mapping")
        parts.append(part(bid+":base","base",model["parts"]["base"]))
        for section in mapping["sections"]:
            for f in section["facades"]:
                fs.append(dict(f,profile=f["bay_profile"]))
                parts.append(part(f["id"].replace(":facade:",":wall:"),"wall",wall_triangles(f),f))
        for role in ("terrace","roof"):
            parts.append(part(bid+":roof:"+role,"roof",model["parts"][role]))
        expected=model["audit"]["expected_volume_m3"]
        expected_tris=model["audit"]["triangles"]
        original=Counter(tuple(sorted(t)) for ts in model["parts"].values() for t in ts)
        actual=Counter(tuple(sorted(t)) for p in parts for t in p["triangles"])
        if original!=actual:raise ValueError("Section bridge geometry differs from audited shell")
    else:
        poly=fp.polygon()
        parts.append(part(bid+":base","base",face_tris(poly,0.,False)))
        for f0 in layout.facades:
            f=dict(asdict(f0),z=0.,Z=case["top_m"],profile=asdict(overrides.get(f0.id,layout.profile)))
            fs.append(f);parts.append(part(f["id"].replace(":facade:",":wall:"),"wall",wall_triangles(f),f))
        parts.append(part(bid+":roof:top","roof",face_tris(poly,case["top_m"],True)))
        expected=poly.area*case["top_m"];expected_tris=sum(len(p["triangles"]) for p in parts)
    ids=[f["id"] for f in fs]
    if len(set(ids))!=len(ids) or len(ids)!=sum(p["role"]=="wall" for p in parts):
        raise ValueError("Wall key coverage")
    keys=sorted((p["module"],p["role"],-1) for p in parts)
    if len(keys)!=len(set(keys)):raise ValueError("Duplicate shell key")
    year=case["geo"].get("construction_year")
    recipe=dict(id=bid,use="retail",decision=dict(archetype=dict(id=case["archetype"]),actual_roof="flat"),
                architecture=dict(facades=fs,profile=profile,floor_levels=levels),parts=parts,
                building_condition=dict(construction_year=year) if year else None)
    if expected_tris>300:raise ValueError("Far shell exceeds approved 300 triangle budget")
    return dict(plan=recipe,keys=keys),expected,expected_tris

def norm(tri):
    a,b,c=tri;u=[y-x for x,y in zip(a,b)];v=[y-x for x,y in zip(a,c)]
    n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
    length=math.sqrt(sum(x*x for x in n))
    if length<=1e-10:raise ValueError("Degenerate triangle")
    return tuple(x/length for x in n)

def encode(recipe):
    groups=defaultdict(list);keys={tuple(k):i for i,k in enumerate(recipe["keys"])}
    for p in recipe["plan"]["parts"]:
        k=keys[(p["module"],p["role"],-1)]
        for tri,uv in zip(p["triangles"],p["uv"],strict=True):
            n=norm(tri)
            for v,t in zip(tri,uv,strict=True):
                groups[ROLES[p["role"]]].append((v,n,t,(k,0.)))
    out=bytearray(struct.pack("<4si",b"PCG2",len(groups)))
    for role,rows in sorted(groups.items()):
        name=role.encode("ascii");count=len(rows)
        out+=struct.pack("<i",len(name))+name+struct.pack("<ii",count,count)
        for i,width in enumerate((3,3,2,2)):
            out+=struct.pack(f"<{count*width}f",*(x for row in rows for x in row[i]))
        out+=struct.pack(f"<{count}i",*range(count))
    return bytes(out)

def readback(blob,recipe,expected,expected_tris):
    # Independent byte-level readback, not a check against the original doubles only.
    off=0
    def take(fmt):
        nonlocal off
        ans=struct.unpack_from(fmt,blob,off);off+=struct.calcsize(fmt);return ans
    magic,groups=take("<4si")
    if magic!=b"PCG2" or groups!=3:raise ValueError("Bad PCG2 surface header")
    alltris=[];seen=set();bykey=defaultdict(list);uv_bykey=defaultdict(list)
    for _ in range(groups):
        size,=take("<i");role=blob[off:off+size].decode("ascii");off+=size
        n,m=take("<ii")
        if role not in ROLES.values() or role in seen or n!=m or n<=0 or n%3:raise ValueError("Bad surface")
        seen.add(role)
        def arr(w):
            a=take(f"<{n*w}f")
            return [a[i:i+w] for i in range(0,len(a),w)]
        pos,normal,uv,lay=[arr(w) for w in (3,3,2,2)]
        if take(f"<{m}i")!=tuple(range(n)):raise ValueError("Bad triangle index")
        for i in range(0,n,3):
            tri=tuple(pos[i:i+3]);nn=norm(tri);key,offset=lay[i]
            if not (key.is_integer() and 0<=key<len(recipe["keys"]) and offset==0 and len(set(lay[i:i+3]))==1):
                raise ValueError("Bad semantic key")
            key=int(key)
            if role!=ROLES[recipe["keys"][key][1]]:raise ValueError("Semantic role drift")
            if not all(math.isfinite(x) for v in (*tri,*uv[i:i+3],*normal[i:i+3]) for x in v):
                raise ValueError("Nonfinite serialized data")
            if any(sum(x*y for x,y in zip(nn,v))<.99999 for v in normal[i:i+3]):
                raise ValueError("Inverted serialized normal")
            alltris.append(tri);bykey[key].append(tri);uv_bykey[key].append(uv[i:i+3])
    if off!=len(blob) or len(alltris)!=expected_tris or set(bykey)!=set(range(len(recipe["keys"]))):
        raise ValueError("PCG2 size, triangle or key drift")
    # Exact shared float32 vertices must still form a consistently oriented closed manifold.
    shell=[t for i,k in enumerate(recipe["keys"]) if k[1] in ("base","wall","roof") for t in bykey[i]]
    def closed(ts):
        edges=Counter((a,b) for t in ts for a,b in zip(t,t[1:]+t[:1]))
        return all(a!=b and n==1 and edges[(b,a)]==1 for (a,b),n in edges.items())
    if not closed(shell):raise ValueError("Serialized shell not closed manifold")
    for i,k in enumerate(recipe["keys"]):
        if k[1] not in ("base","wall","roof") and (not closed(bykey[i]) or volume(bykey[i])<=0):
            raise ValueError("Serialized detail not closed positive-volume solid")
    v=volume(shell)
    if abs(v-expected)>max(.001,expected*2e-6):raise ValueError("Serialized signed volume drift")
    # Every wall triangle and metric U/global-Z pair must match the recipe after float32 rounding.
    f32=lambda x:struct.unpack("<f",struct.pack("<f",x))[0]
    bypart={(p["module"],p["role"],-1):p for p in recipe["plan"]["parts"]}
    for i,k in enumerate(recipe["keys"]):
        p=bypart[tuple(k)]
        exp=[tuple(tuple(map(f32,v)) for v in t) for t in p["triangles"]]
        expuv=[[tuple(map(f32,v)) for v in t] for t in p["uv"]]
        if bykey[i]!=exp or uv_bykey[i]!=expuv:raise ValueError("Serialized geometry or UV drift")
    return dict(triangles=len(alltris),surfaces=groups,semantic_keys=len(bykey),signed_volume_m3=v,
                expected_volume_m3=expected,manifold=True,mesh_sha256=hashlib.sha256(blob).hexdigest())

def cook(case,frozen,out,occupied):
    recipe,expected,n=make_recipe(case,frozen,occupied)
    blob=encode(recipe);report=readback(blob,recipe,expected,n)
    out.mkdir(parents=True,exist_ok=False)
    plan=dict(case,archetype_lane="retail",roof_actual="flat",
              facades=recipe["plan"]["architecture"]["facades"],floor_levels=recipe["plan"]["architecture"]["floor_levels"],
              occupied_research=occupied,source_sha256=SOURCE_SHA)
    def write(path,obj):
        path.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding="utf-8")
    write(out/"plan.json",plan)
    for tier in TIERS:
        suffix="" if tier=="Near" else "-"+tier
        (out/(tier+".pcgm")).write_bytes(blob)
        write(out/("semantic-input"+suffix+".json"),recipe)
    write(out/"mesh-report.json",{tier:report for tier in TIERS})
    return report
