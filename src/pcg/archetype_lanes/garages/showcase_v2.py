"""Showcase V2 A05: portable CPU catalogue of actual existing parking grammar.
Synthetic exhibition fixtures only. No OSM inference, native engine, or shared writes.
The original garage and parking generators are unchanged.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import numpy as np
from pcg.footprint import Footprint
from .parking_release import generate_parking
from . import design

TIERS=("Near","Lite","Far")
ROLE={"deck":1,"roof":1,"wall":1,"column":1,"parapet":1,"rail_post":3,
      "rail":3,"roof_party_wall":1,"roof_guard_pier":1,"far_envelope":1}
FINISH={"column":1,"wall":1,"deck":2,"roof":3,"parapet":4,"rail":5,"rail_post":5,
        "roof_party_wall":1,"roof_guard_pier":1,"far_envelope":1}
WALL={"brick":((.67,.43,.32),(.74,.72,.67),(.70,.49,.38),(.67,.61,.53)),
      "concrete":((.68,.66,.61),(.74,.73,.68),(.62,.64,.61)),
      "metal":((.66,.67,.64),(.59,.65,.66),(.72,.69,.60))}
ROOF={"flat":((.43,.44,.42),(.49,.48,.44),(.38,.40,.39),(.53,.50,.46)),
      "profiled":((.62,.64,.62),(.56,.60,.59),(.58,.58,.54))}
COLORS=("grey","blue_grey","sage","beige","dark_green","brown")
FAMILIES=(("single",3.4,6.,1,"garage"),("row",15.75,6.,1,"garages"),
          ("large",16.8,8.,1,"garage"),("overbuild2",9.45,6.,2,"garage"),
          ("overbuild3",9.45,6.,3,"garage"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rect(bid,w,d):
    return Footprint(bid,[(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)])


def key(bid):
    return int.from_bytes(hashlib.sha256(bid.encode()).digest()[:4],"little")%4093


def gate_shader_finish(gate,mid):
    # Exact private V5 steel_experiment.py augment mapping.
    ticket=int.from_bytes(hashlib.sha256(mid.encode()).digest()[:2],"little")%4093
    return 2 if gate.finish=="sectional" else (3 if ticket%5==0 else 1 if ticket%5 in (1,2) else 0)


def material_witnesses():
    """Find actual V5 opaque palette hash witnesses, not arbitrary RGB swaps.
    The hash formula is mirrored from pinned native steel_experiment. No geometry
    claim for these material-only witnesses; they need owned semantic binding.
    """
    result={}
    for i in range(512):
        bid=f"showcase:A05:palette:{i}"
        h=int.from_bytes(hashlib.sha256((bid+"|a05-opaque-v4").encode()).digest()[:4],"little")
        for shell,swatches in WALL.items():
            for kind,rs in ROOF.items():
                k=(shell,h%len(swatches),kind,(h//7)%len(rs))
                result.setdefault(k,dict(synthetic_id=bid,wall_srgb=swatches[k[1]],roof_srgb=rs[k[3]],hash_ticket=h))
    expected={(s,i,r,j) for s,ws in WALL.items() for i in range(len(ws)) for r,rs in ROOF.items() for j in range(len(rs))}
    require(set(result)==expected,"material witness coverage")
    return [dict(shell=k[0],wall_index=k[1],roof_kind=k[2],roof_index=k[3],**v) for k,v in sorted(result.items())]


def gate_witnesses():
    """Actual design.gates/attachments witness for each legal finish/color/wear.
    Gate finish 0/1/3 is tied to stable module ID, not user-selectable seed.
    Witnesses are synthetic gallery inputs, not fabricated OSM observations.
    """
    expected={(c,f,w) for c in COLORS for f in (0,1,3,2)
              for w in (("weathered","light") if f==2 else ("weathered","repainted","light"))}
    result=[]
    for family,w,d,floors,tag in FAMILIES:
        seen={}
        for i in range(80):
            fp=rect(f"showcase:A05:{family}:{i}",w,d)
            des=design.select(fp,{"building":tag,"building:material":"brick"},0,floors,roof="flat")
            layout,front,_=design.plan(fp,des,floors,2.7*floors,(),0)
            for year in (None,1990,2005,2015):
                for seed in range(48):
                    gs=design.gates(fp,layout,front,des,seed,year)
                    if not gs:continue
                    g=gs[0]
                    mid=f"{g.facade}:a05:garage_row:0"
                    finish=gate_shader_finish(g,mid)
                    k=(g.color,finish,g.condition)
                    if k in seen:continue
                    mods=design.attachments(fp,layout,front,des,seed,"flat",2.7*floors,False,(),year)
                    primary=[m for m in mods if m["kind"]=="garage_row"]
                    require(len(primary)==len(gs) and primary[0]["id"]==mid,"gate attachment witness")
                    require(all(abs(primary[0][q]-getattr(g,q))<1e-8 for q in ("u","U","z","Z")),"gate bounds")
                    seen[k]=dict(family=family,synthetic_id=fp.building_id,footprint=list(fp.exterior),floors=floors,
                                 year=year,seed=seed,material=des.shell,roof="flat",color=g.color,finish=finish,
                                 condition=g.condition,gate_width=g.U-g.u,gate_height=g.Z-g.z,modules=len(mods))
                if set(seen)==expected:break
            if set(seen)==expected:break
        require(set(seen)==expected, f"{family}: missing {sorted(expected-set(seen))}")
        result.extend(seen[k] for k in sorted(seen))
    return result


def parking_cases():
    # Physical geometry configurations, not evidence that a real site is open/closed.
    for form,roof,fv in (("observed_open","covered",1),("observed_open","covered",2),
                         ("observed_open","open_top",1),("observed_open","open_top",2),
                         ("observed_closed","covered",2)):
        for name,w,d,pitch,barrier in (("low",14.4,14.4,2.65,.8),("typical",21.6,14.4,3.2,1.05),("high",28.8,21.6,3.8,1.5)):
            vid=f"parking-{form}-{roof}-v{fv}-{name}"
            # Stable physical identity independent of requested Far algorithm.
            fp=rect(f"showcase:A05:parking-{form}-{roof}-{name}",w,d)
            levels=(0.,pitch,2*pitch,3*pitch) if roof=="covered" else (0.,pitch,2*pitch,2*pitch+barrier)
            yield vid,fp,levels,form,roof,fv


def encode_parking(bid,tier,triangles):
    """Same PCG2 array order + PCS1 fixed marker505 layout as historical bridge.
    One concrete surface; explicit role in semantics; no private-lab execution.
    """
    roles=sorted({role for role,_ in triangles})
    require(bool(roles) and set(roles)<=ROLE.keys(),"unknown/empty parking role")
    keys={r:i for i,r in enumerate(roles)}
    positions=[];normals=[];tex=[];layouts=[]
    for role,points in triangles:
        p=np.asarray(points,dtype=np.float64)
        n=np.cross(p[1]-p[0],p[2]-p[0]);length=np.linalg.norm(n)
        require(np.isfinite(p).all() and length>1e-10,"degenerate triangle")
        n/=length
        axes=[i for i in range(3) if i!=int(np.argmax(np.abs(n)))]
        positions.extend(p);normals.extend([n]*3);tex.extend(p[:,axes]);layouts.extend([[keys[role],0.]]*3)
    p,n,uv,layout=[np.asarray(x,dtype="<f4") for x in (positions,normals,tex,layouts)]
    q=p.astype(np.float64).reshape(-1,3,3)
    require(np.all(np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)>1e-10),"float32 degeneration")
    ind=np.arange(len(p),dtype="<i4")
    name=b"concrete"
    mb=struct.pack("<4si",b"PCG2",1)+struct.pack("<i",len(name))+name+struct.pack("<ii",len(p),len(ind))+b"".join(a.tobytes() for a in (p,n,uv,layout,ind))
    rows=[]
    for role in roles:
        rows.extend([[5.,ROLE[role],key(bid+"|"+role),key(bid)],
                     [float(role in ("deck","roof","parapet")),FINISH[role],TIERS.index(tier),505.],
                     [0.]*4,[0.]*4])
    rows.extend([[-1.,-1.,-1.,0.],[0.]*4,[550055.,1.,1.,0.]])
    count=len(rows);h=(count+255)//256
    lut=np.zeros((h*256,4),dtype="<f4");lut[:count]=rows
    sb=struct.pack("<4sIIII",b"PCS1",256,h,count,len(keys))+lut.tobytes()
    # Independent byte readback; actual role keys, indices, counts and footer.
    magic,ns,nlen=struct.unpack_from("<4sii",mb)
    vc,ic=struct.unpack_from("<ii",mb,12+nlen)
    require((magic,ns,nlen,vc,ic)==(b"PCG2",1,8,len(p),len(ind)) and len(mb)==28+40*vc+4*ic,"PCG2 readback")
    pos=np.frombuffer(mb,dtype="<f4",count=3*vc,offset=28).reshape(-1,3)
    k=np.frombuffer(mb,dtype="<f4",count=2*vc,offset=28+32*vc).reshape(-1,2)
    indices=np.frombuffer(mb,dtype="<i4",offset=28+40*vc)
    require(np.array_equal(pos,p) and np.array_equal(indices,ind) and set(k[:,0])==set(range(len(keys))) and np.all(k[:,1]==0),"mesh readback")
    require(struct.unpack_from("<4sIIII",sb)==(b"PCS1",256,h,count,len(keys)) and len(sb)==20+h*4096,"PCS1 readback")
    v=np.frombuffer(sb,dtype="<f4",offset=20).reshape(-1,4)
    require(np.array_equal(v[count-3:count],[[-1.,-1.,-1.,0.],[0.]*4,[550055.,1.,1.,0.]]) and np.all(v[count:]==0),"LUT footer")
    for role,i in keys.items():
        require(v[4*i,0]==5 and v[4*i,1]==ROLE[role] and v[4*i+1,1]==FINISH[role] and v[4*i+1,3]==505,"LUT role")
    return mb,sb,dict(triangles=len(triangles),vertices=vc,surfaces=1,roles=["concrete"],semantic_keys=len(keys),
                      role_keys=keys,bounds=[pos.min(axis=0).tolist(),pos.max(axis=0).tolist()])


def export(out):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    report=[]
    for vid,fp,levels,form,roof,fv in parking_cases():
        row=dict(variant_id=vid,provenance="synthetic_gallery_no_osm",footprint=fp.canonical(),levels=levels,
                 envelope="closed" if form=="observed_closed" else "open",roof=roof,requested_far=fv,
                 note="form argument selects a design hypothesis for synthetic fixture, not observed GIS")
        g=generate_parking(fp,levels,form=form,roof=roof,far_version=fv)
        if g["status"]!="OK":
            report.append(dict(row,status="blocked",reason=g["reason"]));continue
        row.update(status="research",actual_far=g["far_version"],far_v2_excluded=g.get("far_v2_excluded"),tiers={})
        target=out/vid;target.mkdir()
        for tier in TIERS:
            tris=g["tiers"][tier]["triangles"]
            mb,sb,meta=encode_parking(fp.building_id,tier,tris)
            mb2,sb2,_=encode_parking(fp.building_id,tier,tris)
            require((mb,sb)==(mb2,sb2),"nondeterministic writer")
            mp=target/(tier+".pcgm");sp=target/(tier+".pcs")
            mp.write_bytes(mb);sp.write_bytes(sb)
            row["tiers"][tier]=dict(meta,mesh=dict(path=str(mp.relative_to(out)),sha256=sha(mb),bytes=len(mb)),
                  semantic=dict(path=str(sp.relative_to(out)),sha256=sha(sb),bytes=len(sb)))
        report.append(row)
    result=dict(schema="pcg.showcase.v2.a05.cpu",parking=report,gate_witnesses=gate_witnesses(),material_witnesses=material_witnesses(),
                native_render=False,actual_lights=False,production_writes=0,semantic_format="PCG2/PCS1 marker505")
    (out/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    result=export(parser.parse_args().out)
    print("A05 CPU",sum(r["status"]=="research" for r in result["parking"]),"/",len(result["parking"]),
          "parking",len(result["gate_witnesses"]),"gate witnesses",len(result["material_witnesses"]),"wall/roof witnesses")
