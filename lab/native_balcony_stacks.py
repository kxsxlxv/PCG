"""Opt-in vertical external-balcony stacks. Never replaces the Stage33 oracle.

Near: use upper floor slab as lower enclosure roof, keep exposed slab bands.
Lite: combine consecutive same-width glazed faces; keep every floor's semantic
row for facade/interior mapping. Age is an explicit style policy, not inferred.
"""
from collections import defaultdict
import hashlib
import numpy as np
from native_geometry_helpers import strip, PERIOD

EPS=1e-5
STYLES=("painted_metal_red","painted_metal_brown","white_siding","timber_frame","white_pvc")

def stable(*keys):
    return int.from_bytes(hashlib.sha256("|".join(map(str,keys)).encode()).digest()[:8],"little")

def style_id(building,anchor,policy):
    if policy not in ("retrofit","uniform"):raise ValueError(policy)
    return STYLES[stable("balcony-style-v1",building,anchor if policy=="retrofit" else "uniform")%len(STYLES)]

def optimize(record,variant,parts,modules,policy):
    before=(sum(len(p["triangles"]) for p in parts if p.get("near",True)),
            sum(len(p["triangles"]) for p in parts if p["primary"]))
    bid=record["footprint"]["building_id"]
    balcony=[m for m in modules if m["kind"] in ("balcony_glazed","balcony_open")]
    by_anchor={m["anchor"]:m for m in balcony}
    by_part=defaultdict(list)
    for p in parts:by_part[p["module"]].append(p)
    untouched=[p for p in parts if p["module"] not in {m["id"] for m in balcony}]
    groups=defaultdict(list);row_data=[];new=[];joins=merged_runs=top_opened=0
    def coords(w,p):
        t=(np.asarray(w.end)-w.start)/w.length;n=np.asarray(w.outward);p=np.asarray(p)
        d=p[...,:2]-w.start
        return np.stack((d@t,d@n,p[...,2]),axis=-1)
    def extent(w,pp):
        t=np.concatenate([coords(w,p["triangles"]).reshape(-1,3) for p in pp])
        return t.min(0),t.max(0)
    for w in variant.plan.facades:
        for o in w.openings:
            if o.id not in by_anchor:continue
            assert not w.party and not w.courtyard
            m=by_anchor[o.id];pp=by_part[m["id"]];slab=[p for p in pp if p["role"]=="slab"]
            assert len(slab)==1 and m["primary"]
            lo,hi=extent(w,slab)
            assert abs(lo[1])<EPS and abs(hi[2]-o.z)<EPS
            glass=[p for p in pp if p["role"]=="stage21_glazed"]
            caps=[p for p in pp if p["role"]=="stage21_cap"]
            glazed=m["kind"]=="balcony_glazed"
            assert bool(glass)==bool(caps)==glazed
            key=o.id.rsplit(":",1)[-1]
            groups[(w.id,key)].append(dict(w=w,o=o,m=m,pp=pp,slab=slab[0],lo=lo,hi=hi,glass=glass,caps=caps,
                         glazed=glazed,top=extent(w,glass)[1][2] if glazed else o.z+.95))
    assert sum(map(len,groups.values()))==len(balcony)
    # Conservative per-facade local AABB tests for newly occupied gap only.
    bounds={}
    for rows in groups.values():
        w=rows[0]["w"]
        if w.id not in bounds:
            bounds[w.id]=[(p["module"],*extent(w,[p])) for p in parts if p["kind"]!="shell"]
    def safe_gap(a,b):
        w=a["w"];lo=np.array([a["lo"][0],0.,a["top"]]);hi=np.array([a["hi"][0],a["hi"][1],b["lo"][2]])
        if hi[2]<lo[2]-EPS:return False
        return not any(mid not in (a["m"]["id"],b["m"]["id"]) and
                       np.all(np.minimum(hi,Q)-np.maximum(lo,q)>EPS) for mid,q,Q in bounds[w.id])
    def aligned(a,b):
        return (b["o"].floor==a["o"].floor+1 and
                np.max(np.abs(a["lo"][:2]-b["lo"][:2]))<EPS and
                np.max(np.abs(a["hi"][:2]-b["hi"][:2]))<EPS)
    def face_parts(a,z,Z,primary,near,stack):
        w=a["w"];u,U=a["lo"][0],a["hi"][0];D=a["hi"][1]
        path=[(u,0),(u,D),(U,D),(U,0)]
        result=[];s=0.
        for face,(A,B) in enumerate(zip(path,path[1:])):
            L=float(np.linalg.norm(np.asarray(B)-A))
            P=np.asarray([w.point(x,h,-d) for (x,d),h in ((A,z),(B,z),(B,Z),(A,Z))])
            UV=np.asarray([(s,z),(s+L,z),(s+L,Z),(s,Z)])
            ix=[[0,1,2],[0,2,3]]
            result.append(dict(module=a["m"]["id"],kind="balcony_glazed",role="stage21_glazed",family="painted_rail",
                   primary=primary,near=near,triangles=P[ix].tolist(),uv=UV[ix].tolist(),stack_id=stack,face=face))
            s+=L
        return result
    for (wid,key),rows in sorted(groups.items()):
        rows.sort(key=lambda a:a["o"].floor)
        stack=wid+":stack:"+key;top=rows[-1]
        # Authored retrofit prior. Top floor may stay glazed, as in the photos.
        if (policy=="retrofit" and len(rows)>1 and top["o"].floor==len(variant.plan.floor_levels)-2 and
            top["glazed"] and stable("open-top-v1",stack)%100<65):
            top["glazed"]=False;top["converted"]=True;top_opened+=1
        for i,a in enumerate(rows):
            b=rows[i+1] if i+1<len(rows) else None
            a["join"]=bool(a["glazed"] and b and aligned(a,b) and safe_gap(a,b))
            if a["join"]:
                a["top"]=float(b["lo"][2]);joins+=1
            if a["glazed"]:
                a["near_parts"]=[dict(a["slab"])] + face_parts(a,a["o"].z,a["top"],True,True,stack)
                if not a["join"]:a["near_parts"] += [dict(p) for p in a["caps"]]
            elif a.get("converted"):
                u,U=a["lo"][0],a["hi"][0];D=a["hi"][1];z=a["o"].z;w=a["w"]
                path=[w.point(x,z,-d) for x,d in ((u,0),(u,D),(U,D),(U,0))]
                V,UV,F,_=strip(path,.95,PERIOD["balcony"],False)
                a["near_parts"]=[dict(a["slab"]),dict(module=a["m"]["id"],kind="balcony_open",role="cutout_balcony",
                        family="painted_rail",primary=True,near=True,triangles=V[F].tolist(),uv=UV[F].tolist())]
                a["top"]=z+.95;a["m"]["kind"]="balcony_open"
            else:a["near_parts"]=[dict(p) for p in a["pp"]]
            pair=record["pairs"].get(a["o"].id)
            row_data.append(dict(stack_id=stack,anchor=a["o"].id,module=a["m"]["id"],floor=a["o"].floor,
                 glazed=a["glazed"],style=style_id(bid,a["o"].id,policy),slab_top=a["o"].z,
                 slab_bottom=float(a["lo"][2]),envelope_top=float(a["top"]),u0=float(a["lo"][0]),u1=float(a["hi"][0]),
                 depth=float(a["hi"][1]),pair=pair,room_id=(pair["room_id"] if pair else a["o"].id),
                 joined_to_next=a["join"]))
        # Lite only: merge runs without duplicating slab/front surfaces.
        i=0
        while i<len(rows):
            a=rows[i];j=i
            while j+1<len(rows) and rows[j]["join"] and rows[j+1]["glazed"]:j+=1
            if a["glazed"] and j>i:
                merged_runs+=1
                for k in range(i,j+1):
                    for p in rows[k]["near_parts"]:
                        if p["role"]=="stage21_glazed" or (p["role"]=="slab" and k>i):p["primary"]=False
                new.extend(face_parts(a,a["o"].z,rows[j]["top"],True,False,stack))
            i=j+1
        for a in rows:new.extend(a["near_parts"])
    parts[:]=untouched+new
    for m in balcony:
        pp=[p for p in parts if p["module"]==m["id"]]
        m["triangles"]=sum(len(p["triangles"]) for p in pp if p.get("near",True))
        m["lite_triangles"]=sum(len(p["triangles"]) for p in pp if p["primary"])
    near=sum(len(p["triangles"]) for p in parts if p.get("near",True))
    lite=sum(len(p["triangles"]) for p in parts if p["primary"])
    assert near<=before[0] and lite<=before[1] and 0<lite<=near<=1800
    assert {r["anchor"] for r in row_data}==set(by_anchor)
    assert all(r["pair"]==record["pairs"].get(r["anchor"]) for r in row_data)
    if policy=="uniform" and row_data:assert len({r["style"] for r in row_data})==1
    return near,lite,dict(policy=policy,rows=row_data,joins=joins,merged_runs=merged_runs,top_opened=top_opened,
                        saved_near=before[0]-near,saved_lite=before[1]-lite)
