"""A04 approved private wall-only PCS1 tagger. No new pointers or window edits.

Coordinator approval #5 7295784470: class1.125 office h2.z=0 unchanged,
previously zero nonparty/noncourtyard floor record z=26..31, w=RGB24.
Call only on exact regenerated original bytes. Roof marker disabled.
"""
from collections import defaultdict
from dataclasses import asdict
import hashlib
import math
import struct
import numpy as np
from pcg.footprint import Footprint
from pcg.material_grammar import digest as material_digest
from pcg._grammar_bays import window_offsets
from .grammar import plan as office_plan, BY_ID
from .opaque_intent import build_intent

MARKERS={name:26+i for i,name in enumerate(("masonry_office","civic_block","modern_ribbon",
    "glass_grid","office_stone_grid","office_glass_pavilion"))}

def rgb24(linear):
    if len(linear)!=3 or any(not math.isfinite(float(x)) or not 0<=x<=1 for x in linear):
        raise ValueError("Invalid linear color")
    srgb=[round(255*(12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055)) for x in linear]
    return (srgb[0]<<16)|(srgb[1]<<8)|srgb[2]

def tag_wall(original,regenerated,recipe,case):
    if original!=regenerated:raise ValueError("Original shared compiler bytes differ")
    if len(original)<20:raise ValueError("Truncated original PCS1")
    magic,w,h,n,k=struct.unpack_from("<4sIIII",original)
    if magic!=b"PCS1" or w!=256 or not 0<h<=4096 or not 4*k+3<=n<=w*h or len(original)!=20+w*h*16:
        raise ValueError("Invalid original PCS1")
    p=recipe["plan"];aid=case.get("archetype")
    if (case.get("use"),case.get("archetype_lane"),p.get("use"),p.get("id"),p["decision"]["archetype"]["id"])!=("office","offices","office",case.get("building_id"),aid):
        raise ValueError("Wrong office material identity")
    if aid not in MARKERS or case.get("office_control") or case.get("occupied_research"):
        raise ValueError("Unsupported/stacked material candidate")
    keys=[tuple(v) for v in recipe["keys"]]
    if len(keys)!=k or sorted(set(keys))!=keys:raise ValueError("Semantic key drift")
    rows=np.frombuffer(original,dtype="<f4",offset=20).reshape(-1,4)
    if not np.isfinite(rows).all() or rows[n-1].tolist()!=[550055.,1.,1.,0.] or np.any(rows[n:]!=0):
        raise ValueError("Invalid footer/padding")
    fp=Footprint(case["building_id"],**case["footprint"])
    layout,_,overrides=office_plan(fp,BY_ID[aid],case["floors"],case["eave_m"],
                       [tuple(x) for x in case.get("party_edges",[])],case["seed"])
    intent=build_intent(case,layout)
    canonical={f.id:f for f in layout.facades}
    faces={f["id"]:f for f in p["architecture"]["facades"]}
    if len(faces)!=len(p["architecture"]["facades"]) or set(faces)!=set(canonical):
        raise ValueError("Canonical facade identity mismatch")
    nf=case["floors"]
    levels=p["architecture"]["floor_levels"]
    if len(levels)!=nf+1 or not np.allclose(levels,layout.floor_levels,atol=1e-8,rtol=0):
        raise ValueError("Global floor layout drift")
    for fid,f in faces.items():
        expected=asdict(canonical[fid])
        for name in ("id","start","end","length","outward","courtyard","party","openings"):
            # JSON transport normalizes lists and tuples.
            import json
            if json.dumps(f[name],sort_keys=True)!=json.dumps(expected[name],sort_keys=True):
                raise ValueError("Canonical facade content drift: "+fid+" "+name)
        profile=asdict(overrides.get(fid,layout.profile))
        if f.get("profile",p["architecture"]["profile"])!=profile:raise ValueError("Canonical profile mismatch")
    parts=defaultdict(list)
    for part in p["parts"]:
        parts[(part.get("stack_id",part["module"]),part["role"],part.get("face",-1))].append(part)
    if sorted(parts)!=keys:raise ValueError("Recipe parts/key mismatch")
    def integer(x):
        if float(x)!=int(x):raise ValueError("Noninteger PCS1 field")
        return int(x)
    def span(at,length):
        at=integer(at)
        if length<0 or not 4*k<=at<=n-3-length:raise ValueError("Reserved span outside payload")
        return at
    ranges=[];floors={};mapped=set();changes={}
    for i,key in enumerate(keys):
        h0,h1,h2,h3=rows[4*i:4*i+4]
        if h0[0]!=1.125:continue
        if key[1]!="wall" or h2[2]!=0. or any(q["kind"]!="shell" for q in parts[key]):
            raise ValueError("Class1 alias or unsupported wall header")
        vertices=np.asarray([v for q in parts[key] for t in q["triangles"] for v in t],float)
        uv=np.asarray([v for q in parts[key] for t in q["uv"] for v in t],float)
        matches=[]
        for fid,face in faces.items():
            a=np.asarray(face["start"]);t=(np.asarray(face["end"])-a)/face["length"];normal=np.asarray(face["outward"])
            u=(vertices[:,:2]-a)@t
            if (np.max(np.abs((vertices[:,:2]-a)@normal))<1e-5 and u.min()>=-1e-5 and u.max()<=face["length"]+1e-5
                and np.max(np.abs(uv[:,0]-vertices[:,:2]@t))<1e-5 and np.max(np.abs(uv[:,1]-vertices[:,2]))<1e-5):
                matches.append(fid)
        if len(matches)!=1:raise ValueError("Ambiguous wall-to-facade geometry")
        fid=matches[0];face=faces[fid];mapped.add(fid)
        profile=face.get("profile",p["architecture"]["profile"])
        bays,rows_n,start,door=map(integer,h1)
        centers=[] if face["party"] else window_offsets(face["length"],profile["window_width"],profile["spacing"],profile["margin"])
        if rows_n!=nf or bays!=len(centers) or bays>4096:
            raise ValueError("Bay/floor layout mismatch")
        if not math.isclose(float(h2[0]),face["length"],rel_tol=2e-6,abs_tol=1e-5):
            raise ValueError("Header metric length drift")
        start=span(start,2*bays*nf)
        floor=span(h3[0],nf+1)
        ext=floor+nf
        source_count,ext_bays,ext_nf,ext_len=map(integer,rows[ext])
        if source_count<0 or ext_bays!=max(1,bays) or ext_nf!=nf or ext_len<1+ext_bays*nf:
            raise ValueError("Invalid original weather extension")
        span(floor,nf+ext_len)
        for bi in range(ext_bays*nf):
            off,count=map(integer,rows[ext+1+bi,:2])
            if not 0<=count<=48 or off<1+ext_bays*nf or off+2*count>ext_len:
                raise ValueError("Invalid original weather-bin span")
        if not np.array_equal(rows[floor:floor+nf,:2],np.asarray(list(zip(levels,levels[1:])),dtype="<f4")) or np.any(rows[floor:floor+nf,2:]!=0):
            raise ValueError("Nonzero reserved floor fields or interval drift")
        if floor in floors and floors[floor]!=fid:raise ValueError("Aliased canonical floor table")
        floors[floor]=fid
        ranges.append((floor,floor+nf+ext_len,fid,"floor"))
        if bays:ranges.append((start,start+2*bays*nf,fid,"openings"))
        if door:
            door=span(door,2);ranges.append((door,door+2,fid,"door"))
        if face["party"] or face["courtyard"]:continue
        palette=intent["styles"][intent["facades"][fid]["default"]["finish"]]["linear_rgb"]
        rgb=rgb24(palette)
        for j in range(nf):
            changes[floor+j]=(MARKERS[aid],rgb)
    if mapped!=set(faces) or not changes:raise ValueError("Incomplete shell wall coverage or no eligible material walls")
    unique=sorted(set(ranges))
    for (a,b,fid,kind),(c,d,other,kind2) in zip(unique,unique[1:]):
        if c<b:raise ValueError("Aliased semantic spans")
    out=rows.copy()
    for i,(tag,rgb) in changes.items():out[i,2:4]=[tag,rgb]
    changed=np.argwhere(out!=rows).tolist()
    wanted=[[i,j] for i in sorted(changes) for j in (2,3) if out[i,j]!=rows[i,j]]
    if changed!=wanted:raise ValueError("Unexpected byte changes")
    blob=original[:20]+out.tobytes()
    return blob,dict(original_sha256=hashlib.sha256(original).hexdigest(),
                     tagged_sha256=hashlib.sha256(blob).hexdigest(),intent_digest=material_digest(intent),
                     building_id=case["building_id"],marker=MARKERS[aid],tagged_floor_rows=len(changes),
                     modified_texels=sorted(changes),roof_marker=False,production_abi=False)
