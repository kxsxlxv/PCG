"""Standalone E5 detail comparison cook; no default dispatch."""
import hashlib,json
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.service_detail import service_candidate,ladder_mask,FAMILIES
from pcg.archetype_lanes.industrial_power.far_cutout import dds,SIZE,coverage
from .cook import CASES

def cook(out):
    out.mkdir(parents=True,exist_ok=True);records=[]
    mask=ladder_mask();data=dds(mask,SIZE);name="a07_cutout_ladder.dds"
    (out/name).write_bytes(data)
    masks={"ladder":dict(file=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),coverage=[coverage(v) for v in mask])}
    for f in FAMILIES:
        for i,(h,d) in enumerate(CASES[f]):
            p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i,age=(.1,.45,.8)[i],paint=("bare","bands","checker")[i]))
            for mode in ("base","near","lite","refined_near","refined_lite"):
                m=generate(p,"Near") if mode=="base" else service_candidate(p,"Near" if mode.endswith("near") else "Lite",refined=mode.startswith("refined_"))
                data=encode(m);rows=decode(data);name=f"{f}-{i}-{mode}.pcgm"
                (out/name).write_bytes(data)
                records.append(dict(family=f,index=i,mode=mode,file=name,height=h,diameter=d,triangles=m.triangles,
                    vertices=sum(len(v["positions"]) for v in rows.values()),surfaces=len(rows),bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    result=dict(schema="a07.service-detail.cpu.v2",native=False,records=records,masks=masks)
    (out/"service_receipt.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
