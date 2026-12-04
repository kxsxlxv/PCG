"""A04 private occupied-section shell bridge; no shared export activation.

Use the existing PCG2 base/concrete, wall and roof roles and unchanged PCS1
compiler. Shell-only A/B isolates massing. No terrace access or guards are
invented; no balcony, canopy or roof plant is included in either side.
PCG2 codec/readback adapted from A03 owned reference b36e2075 (read-only).
"""
from collections import defaultdict, Counter
from dataclasses import asdict
import hashlib
import json
import math
import struct
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.massing import _flat
from . import grammar as g
from .occupied_sections import build_research

APPROVED=("osm:way:53293152","osm:way:209058989","osm:way:112288889")
SOURCE_SHA="106ef6741a40d2831feabf63625b90c65185eb01ca6adf8818dbcfe62648e9db"
CASES_SHA="1f3e178bd73f12cb95e67d674cd3e6bffb8f6410fecc0f60aa2e585e51e13166"
TIERS=("Near","Lite","Far")
ROLES={"base":"concrete","wall":"wall","roof":"roof","canopy":"concrete","piers":"concrete","parapet":"concrete","equipment":"concrete","coping":"concrete","slab":"concrete","belt":"concrete"}

def require_case(case,ref):
    # Runtime release dispatch uses actual resolved GIS, not a fixture allowlist.
    if ref is None:
        if case.get("use")!="office" or case.get("archetype_lane")!="offices" or case.get("party_edges") or case["eave_m"]!=case["top_m"]:
            raise ValueError("Unsupported office shell")
        fp=Footprint(case["building_id"],**case["footprint"])
        m,reason=build_research(case)
        if m is None:raise ValueError(reason)
        return fp,m
    if case.get("building_id") not in APPROVED or ref["id"]!=case["building_id"] or ref["status"]!="research_only":
        raise ValueError("Unapproved occupied pilot case")
    for key in ("archetype","floors","top_m","roof","observed_height"):
        if case[key]!=ref[key]:raise ValueError("Frozen occupied input drift: "+key)
    if case["use"]!="office" or case.get("archetype_lane")!="offices" or case["party_edges"] or case["eave_m"]!=case["top_m"]:
        raise ValueError("Unsupported office shell")
    fp=Footprint(case["building_id"],**case["footprint"])
    if fp.digest()!=ref["footprint_digest"]:raise ValueError("Frozen footprint drift")
    for key in ("floor_source","height_source"):
        if case["geo"][key]!=ref[key]:raise ValueError("Frozen provenance drift: "+key)
    m,reason=build_research(case)
    if m is None:raise ValueError(reason)
    if json.loads(json.dumps([asdict(s) for s in m["sections"]]))!=ref["sections"]:
        raise ValueError("Frozen section geometry drift")
    if m["triangles"]!=ref["triangles"] or not math.isclose(m["volume_m3"],ref["volume_m3"],rel_tol=1e-10,abs_tol=1e-6):
        raise ValueError("Frozen prototype metrics drift")
    return fp,m

def volume(tris):
    return sum(sum(x*y for x,y in zip(a,(b[1]*c[2]-b[2]*c[1],b[2]*c[0]-b[0]*c[2],b[0]*c[1]-b[1]*c[0])))/6
               for a,b,c in tris)

def part(mid,role,triangles,face=None):
    if role not in ROLES:raise ValueError("Unsupported shell role")
    if face is not None:
        a,b=face["start"],face["end"]
        t=tuple((y-x)/face["length"] for x,y in zip(a,b))
        uv=[[(p[0]*t[0]+p[1]*t[1],p[2]) for p in tri] for tri in triangles]
    else:uv=[[(p[0],p[1]) for p in tri] for tri in triangles]
    return dict(module=mid,role=role,kind="shell",family=ROLES[role],triangles=triangles,uv=uv)

def make_facades(case,fp,levels,model,occupied):
    # Plan using the original global floor pitch on each exact polygon.
    # Restrict openings to section interval, not renumbered local floors.
    bid=case["building_id"];arch=g.BY_ID[case["archetype"]]
    if occupied:
        sections=[(s["id"],s["exterior"],s["holes"],s["first_floor"],s["last_floor_exclusive"]) for s in model["section_records"]]
    else:sections=[(bid,fp.exterior,fp.holes,0,case["floors"])]
    result=[];profile=None;direction=None
    for sid,ext,holes,first,last in sections:
        sub=Footprint(sid,ext,holes)
        if sub.exterior!=tuple(tuple(v) for v in ext) or sub.holes!=tuple(tuple(tuple(v) for v in ring) for ring in holes):
            raise ValueError("Canonical section ring drift")
        layout,front,overrides=g.plan(sub,arch,case["floors"],case["top_m"],(),case["seed"],direction=direction)
        if profile is None:profile=asdict(layout.profile)
        for f0 in layout.facades:
            face=asdict(f0)
            face.update(section=sid,z=levels[first],Z=levels[last],global_floor_interval=[first,last],
                        profile=asdict(overrides.get(f0.id,layout.profile)))
            face["openings"]=[]
            seen=[]
            for o0 in f0.openings:
                if not first<=o0.floor<last:continue
                if o0.role=="door" and first!=0:continue
                if o0.role not in ("window","door"):raise ValueError("Unverified access or guard")
                o=asdict(o0)
                rect=box(o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"])
                # Only numerical boundary tolerance; no widened ground or massing.
                if not box(0,levels[first],f0.length,levels[last]).buffer(1e-8).covers(rect):
                    raise ValueError("Section aperture outside wall")
                if not box(0,levels[o["floor"]],f0.length,levels[o["floor"]+1]).buffer(1e-8).covers(rect):
                    raise ValueError("Section aperture outside global floor")
                if o["role"]=="door" and (o["floor"]!=0 or f0.courtyard):raise ValueError("Elevated/courtyard door")
                if any(rect.intersection(q).area>1e-8 for q in seen):raise ValueError("Overlapping aperture")
                seen.append(rect);face["openings"].append(o)
            result.append(face)
            if first==0 and any(o["role"]=="door" for o in face["openings"]):
                direction=f0.outward
    if sum(o["role"]=="door" for f in result for o in f["openings"])!=1:
        raise ValueError("Exactly one ground entrance required")
    if len({f["id"] for f in result})!=len(result):raise ValueError("Duplicate section facade")
    return result,profile

def make_recipe(case,ref,occupied):
    fp,model=require_case(case,ref)
    bid=case["building_id"]
    levels=model["floor_levels"]
    shell=model["shell"] if occupied else _flat(fp,case["top_m"])
    fs,profile=make_facades(case,fp,levels,model,occupied)
    faces={f["id"].replace(":facade:",":wall:"):f for f in fs}
    roles={s.id:s.role for s in shell.surfaces}
    groups=defaultdict(list)
    for sid,ids in shell.triangles():
        role=roles[sid]
        # One direct planar roof key per actual exposed roof partition.
        key=bid+":base" if role=="base" else sid.rsplit(":",1)[0] if role=="roof" else sid
        groups[(key,role)].append(tuple(shell.vertices[i] for i in ids))
    wall_ids={k for k,role in groups if role=="wall"}
    if wall_ids!=set(faces):raise ValueError("Canonical section wall key drift")
    parts=[]
    for (mid,role),tris in sorted(groups.items()):
        f=faces[mid] if role=="wall" else None
        parts.append(part(mid,role,tris,f))
    # Verify shell faces and original input independent of material compiler.
    projected={}
    for role in ("base","roof"):
        polys=[Polygon([(v[0],v[1]) for v in t]) for p in parts if p["role"]==role for t in p["triangles"]]
        shape=unary_union(polys)
        if shape.symmetric_difference(fp.polygon()).area>1e-7 or abs(sum(q.area for q in polys)-fp.polygon().area)>1e-7:
            raise ValueError("Ground or roof partition drift")
        projected[role]=shape.area
    expected=model["expected_volume_m3"] if occupied else fp.polygon().area*case["top_m"]
    n=len(shell.triangles())
    if not 0<n<=300 or abs(volume([t for p in parts for t in p["triangles"]])-expected)>max(1e-6,expected*1e-9):
        raise ValueError("Shell budget/volume mismatch")
    if min(v[2] for v in shell.vertices)!=0. or max(v[2] for v in shell.vertices)!=case["top_m"]:
        raise ValueError("Exact height endpoint drift")
    keys=sorted((p["module"],p["role"],-1) for p in parts)
    year=case["geo"].get("construction_year")
    recipe=dict(id=bid,use="office",decision=dict(archetype=dict(id=case["archetype"]),actual_roof="flat"),
                architecture=dict(facades=fs,profile=profile,floor_levels=levels),parts=parts,
                building_condition=dict(construction_year=year) if year else None)
    return dict(plan=recipe,keys=keys),expected,n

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
    def closed(ts):
        edges=Counter((a,b) for t in ts for a,b in zip(t,t[1:]+t[:1]))
        return all(a!=b and n==1 and edges[(b,a)]==1 for (a,b),n in edges.items())
    shell=[t for i,k in enumerate(recipe["keys"]) if k[1] in ("base","wall","roof") for t in bykey[i]]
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


def cook(case,ref,out,occupied):
    recipe,expected,n=make_recipe(case,ref,occupied)
    blob=encode(recipe);report=readback(blob,recipe,expected,n)
    out.mkdir(parents=True,exist_ok=False)
    plan=dict(case,roof_actual="flat",facades=recipe["plan"]["architecture"]["facades"],
              floor_levels=recipe["plan"]["architecture"]["floor_levels"],
              occupied_research=occupied,source_sha256=SOURCE_SHA,
              comparison_scope="shell-only, no accessory geometry or terrace access")
    def write(path,obj):
        path.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding="utf-8")
    write(out/"plan.json",plan)
    for tier in TIERS:
        suffix="" if tier=="Near" else "-"+tier
        (out/(tier+".pcgm")).write_bytes(blob)
        write(out/("semantic-input"+suffix+".json"),recipe)
    write(out/"mesh-report.json",{tier:report for tier in TIERS})
    return report
