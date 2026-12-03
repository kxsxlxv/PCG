"""E5.3 CPU receipts, default generation untouched."""
import hashlib,json
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.plant_detail import tower_fill,frame_service,far_service
from pcg.archetype_lanes.industrial_power.solid_far import solid_candidate
from pcg.archetype_lanes.industrial_power.service_detail import service_candidate,ladder_mask
from pcg.archetype_lanes.industrial_power.far_cutout import dds,SIZE,coverage
from .cook import CASES

def cook(out):
    out.mkdir(parents=True,exist_ok=True);records=[]
    mask=ladder_mask();data=dds(mask,SIZE);name="a07_cutout_ladder.dds"
    (out/name).write_bytes(data)
    masks={"ladder":dict(file=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),coverage=[coverage(v) for v in mask])}
    for f in ("CT01","CH03","CH01","CH02"):
        for i,(h,d) in enumerate(CASES[f]):
            p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i,age=(.1,.45,.8)[i],paint=("bare","bands","checker")[i]))
            if f in ("CT01","CH03"):
                fn=tower_fill if f=="CT01" else frame_service
                variants=(("base",generate(p,"Near")),("near",fn(p,"Near")),("lite",fn(p,"Lite")))
            else:
                variants=(("base",solid_candidate(p)),("deck",far_service(p)),("lite",service_candidate(p,"Lite",refined=True)))
            for mode,m in variants:
                data=encode(m);rows=decode(data);name=f"{f}-{i}-{mode}.pcgm"
                (out/name).write_bytes(data)
                records.append(dict(family=f,index=i,mode=mode,tier=m.tier,file=name,height=h,diameter=d,triangles=m.triangles,
                    vertices=sum(len(v["positions"]) for v in rows.values()),surfaces=len(rows),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),alpha="a07_ind_cutout" in rows))
    result=dict(schema="a07.plant-detail.cpu.v1",native=False,records=records,masks=masks)
    (out/"plant_receipt.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
