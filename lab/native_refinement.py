"""Native reference adapter for original Stage28/29 planners.
Equipment primitives/frame below are extracted from equipment29.py unchanged.
No renderer dependency and no new placement policy.
"""
import numpy as np
import hashlib
from collections import Counter
import detail28
from pcg.quality_budget import equipment_ceiling

EPS=3e-4

def stable(s):
    return int.from_bytes(hashlib.sha256(s.encode()).digest()[:8],'little')


def box(lo,hi):
    # Six consistently outward-facing quads, in right-handed local axes.
    a,b,c=lo;d,e,f=hi
    v=np.array([[a,b,c],[d,b,c],[d,e,c],[a,e,c],[a,b,f],[d,b,f],[d,e,f],[a,e,f]])
    q=np.array([[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]])
    return v[q[:,[0,1,2,0,2,3]].reshape(-1,3)]


def pipe(x,y,z0,z1,r,sides=8):
    # Open tube with actual wall thickness and an annular top, no false cap.
    a=np.arange(sides)*2*np.pi/sides
    xy=np.stack((np.cos(a),np.sin(a)),axis=1)
    def ring(radius,z):return np.c_[xy*radius+[x,y],np.full(sides,z)]
    L,H=ring(r,z0),ring(r,z1);l,h=ring(r*.68,z0),ring(r*.68,z1)
    out=[]
    for i in range(sides):
        j=(i+1)%sides
        for q in ([L[i],L[j],H[j],H[i]],[l[j],l[i],h[i],h[j]],[H[i],H[j],h[j],h[i]]):
            out.extend((np.array(q)[[0,1,2]],np.array(q)[[0,2,3]]))
    return np.asarray(out)


def recipe(kind,variant,extent,lite=False,flush_ac=False):
    # Fractions fit the accepted envelope, not donor vertices.
    w,d,h=extent
    if kind=='ac':
        if flush_ac:
            # One closed body against the facade; no support boxes in either LOD.
            return [('ac','ac_body',box([0,0,0],[w,d,h]))]
        z=.20 if variant==0 else .25
        parts=[('ac','ac_body',box([0,.16*d,z*h],[w,d,h]))]
        for x in (.12,.78):
            if lite:parts.append(('ac','ac_support',box([x*w,0,0],[(x+.10)*w,.88*d,z*h])))
            else:
                parts.append(('ac','ac_support',box([x*w,0,0],[(x+.10)*w,.16*d,(z+.24)*h])))
                parts.append(('ac','ac_support',box([x*w,.10*d,.09*h],[(x+.10)*w,.88*d,z*h])))
        return parts
    # Mounts fit the accepted envelope. Tube ends meet the solid base.
    base=('vent','metal',box([.065*w,.065*d,0],[.935*w,.935*d,.17*h]))
    if variant==0:
        parts=[('vent','grille',box([.065*w,.065*d,0],[.935*w,.935*d,.76*h]))] if lite else [base,('vent','grille',box([.10*w,.10*d,.17*h],[.90*w,.90*d,.76*h]))]
        parts.append(('vent','metal',box([0,0,.76*h],[w,d,.85*h])))
        fan=.28*min(w,d)
        for x in (.32,.68):
            parts.append(('vent','fan',box([x*w-fan/2,.5*d-fan/2,.85*h],[x*w+fan/2,.5*d+fan/2,h])))
    else:
        parts=[base];r=.19*min(w,d)
        for x,z in ((.29,1.),(.71,.80)):
            parts.append(('vent','metal',pipe(x*w,.5*d,.17*h,z*h,r,6 if lite else 8)))
    return parts


def frame(record,m,tri):
    center=tri.reshape(-1,3).mean(0);off=np.asarray(record['offset'])
    walls=record['architecture']['facades']
    if m['kind']=='ac':
        def dist(w):
            p=center[:2]-off[:2]-w['start'];return abs(p@w['outward'])
        w=min(walls,key=dist);n=np.r_[w['outward'],0.];t=np.array([n[1],-n[0],0.])
    else:
        w=max(walls,key=lambda w:w['length']);t=np.r_[(np.asarray(w['end'])-w['start'])/w['length'],0.];n=np.array([-t[1],t[0],0.])
    basis=np.stack((t,n,[0,0,1.]),axis=1);np.testing.assert_allclose(basis.T@basis,np.eye(3),atol=1e-7);assert np.linalg.det(basis)>.99999
    q=tri.reshape(-1,3)@basis;lo=q.min(0);hi=q.max(0)
    if m['kind']=='ac':assert abs(lo[1]-np.r_[np.asarray(w['start'])+off[:2],0.]@n)<EPS
    return basis,lo,hi


def refine(record, q, ref, parts, modules, emit):
    """Adapt canonical module stream to Stage28's scene/slot input,
    then apply Stage29's envelope-bounded variant recipes and budget.
    Use original tile offsets for the float32 checks, return local positions.
    """
    bid=record["footprint"]["building_id"]
    off=np.asarray(record["offset"],float)
    table=[];verts=[];ids=[];placements=[]
    meta=[];ops=[]
    for w in record["architecture"]["facades"]:
        start=len(ops)
        for o in w["openings"]:
            row=np.zeros((3,4),np.float32)
            p=q["pairs"].get(o["id"])
            if p:
                row[0]=p["door"];row[1]=p["window"];row[2,:2]=[2,1]
            else:
                u,z=o["u"],o["z"]
                row[0]=[u,z,u+o["width"],z+o["height"]];row[2,0]=1
            ops.append(row)
        for e in ref.entries:
            if e.facade==w["id"]:
                row=np.zeros((3,4),np.float32);row[0]=e.rect;row[2,0]=4;ops.append(row)
        # In efficient mode detail28 consumes the union of occupied rectangles;
        # it does not address per-floor/bay slots (sill/edge passes disabled).
        count=len(ops)-start
        ops.append(np.zeros((3,4),np.float32))
        table.append(dict(id=len(table),role="wall",facade_id=w["id"],building=bid))
        row=np.zeros((2,4),np.float32);row[1]=[start,count,1,0];meta.append(row)
    for m in modules:
        pp=[p for p in parts if p["module"]==m["id"]]
        points=[]
        for p in pp:
            t=np.asarray(p["triangles"],float).reshape(-1,3)+off
            if p["role"].startswith("cutout_"):
                points.append(t.astype(np.float32));continue
            points.append(t)
            rid=len(table)
            table.append(dict(id=rid,role="roof",placement=m["id"],accessory=p["role"],building=bid))
            verts.append(t.astype(np.float32));ids.append(np.full(len(t),rid,int))
        allp=np.concatenate(points)
        placements.append(dict(**m,building=bid,bounds_world_local=[allp.min(0).tolist(),allp.max(0).tolist()]))
    v=np.concatenate(verts);rid=np.concatenate(ids)
    archetype=record["decision"]["archetype"]
    profiles={bid:dict(archetype=archetype["id"],use={"house":0,"apartments":1,"office":2}[archetype["use"]])}
    prior={"buildings_detail":[dict(building=bid,near=q["near"],lite=q["lite"])]}
    mods,stats,checks=detail28.plan([record],placements,(v,None,rid,table),np.asarray(ops),np.asarray(meta),
                                  profiles,prior,require_added=False,efficient=True)
    for m in mods:
        for role,family,t in m["geometry"]:
            emit(m["id"],m["kind"],role,family,t-off,m["primary"])
        count=sum(len(t) for _,_,t in m["geometry"])
        modules.append(dict(id=m["id"],kind=m["kind"],anchor=None,primary=m["primary"],triangles=count))
    near=stats[bid]["near"];lite=stats[bid]["lite"]
    assert sum(len(p["triangles"]) for p in parts)==near
    assert sum(len(p["triangles"]) for p in parts if p["primary"])==lite
    limit=equipment_ceiling(near);equipment=[]
    targets=sorted((m for m in placements if m["kind"] in ("ac","vent")),
                   key=lambda m:(int(m["kind"]!="vent"),stable(m["id"]),m["id"]))
    for m in targets:
        key=m["id"]
        target=next(x for x in modules if x["id"]==key)
        body=[p for p in parts if p["module"]==key and p["role"] in ("ac","vent","equipment_cap")]
        other=[p for p in parts if p["module"]==key and p not in body]
        assert body and not target["primary"]
        tri=np.concatenate([np.asarray(p["triangles"],float) for p in body])
        world=(tri+off).astype(np.float32).astype(float)
        basis,lo,hi=frame(record,m,world);extent=hi-lo
        assert min(extent)>.05
        variant=stable(key)%2
        flush=bool(record.get("editor_recovery"))
        full=recipe(m["kind"],variant,extent,flush_ac=flush);simple=recipe(m["kind"],variant,extent,True,flush_ac=flush)
        old=len(tri);new=sum(len(t) for _,_,t in full);delta=new-old
        accepted=near+delta<=limit
        if accepted:
            for p in body:parts.remove(p)
            for p in other:p["primary"]=True
            for lane,recipes in (("Near",full),("Lite",simple)):
                for role,tag,t in recipes:
                    world=(t+lo)@basis.T
                    assert np.all(world.reshape(-1,3)>=np.asarray(m["bounds_world_local"][0])-EPS)
                    assert np.all(world.reshape(-1,3)<=np.asarray(m["bounds_world_local"][1])+EPS)
                    assert np.all(t>=-EPS) and np.all(t<=extent+EPS)
                    emit(key,m["kind"],role+"_"+tag,"painted_rail",world-off,lane=="Lite")
                    parts[-1]["near"]=lane=="Near"
            near+=delta
        else:
            for p in body+other:p["primary"]=True
        target["triangles"]+=delta if accepted else 0
        target["lite_triangles"]=sum(len(p["triangles"]) for p in parts if p["module"]==key and p["primary"])
        lite+=target["lite_triangles"]
        equipment.append(dict(id=key,kind=m["kind"],accepted=accepted,variant=(
            ("flush","flush") if flush and m["kind"]=="ac" else
            ("bracket_low","bracket_high") if m["kind"]=="ac" else ("air_handler","twin_stacks"))[variant],
            near=target["triangles"],lite=target["lite_triangles"]))
    assert near==sum(len(p["triangles"]) for p in parts if p.get("near",True))
    assert lite==sum(len(p["triangles"]) for p in parts if p["primary"])
    assert 0<lite<=near<=limit<=1800
    return near,lite,dict(entry_caps=len(mods),entry_triangles=checks["added"],equipment=equipment)
