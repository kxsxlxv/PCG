"""E5.4 isolated static distance and material A/B receipts."""
import hashlib,json
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.compact_far import compact_candidate,compact_mask
from pcg.archetype_lanes.industrial_power.far_stability import stable_frame
from pcg.archetype_lanes.industrial_power.far_cutout import dds,SIZE,coverage
from pcg.archetype_lanes.industrial_power.service_detail import service_candidate,ladder_mask
from .cook import CASES

def cook(out):
    out.mkdir(parents=True,exist_ok=True);records=[];masks={}
    for key,levels in (("compact_ch03",compact_mask("CH03")),("ladder",ladder_mask())):
        blob=dds(levels,SIZE);name=f"a07_cutout_{key}.dds";(out/name).write_bytes(blob)
        masks[key]=dict(file=name,bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),coverage=[coverage(v) for v in levels])
    for f in ("CH03","CH01"):
        for i,(h,d) in enumerate(CASES[f]):
            p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i,age=(.1,.45,.8)[i],paint=("bare","bands","checker")[i]))
            if f=="CH03":
                variants=(("solid",generate(p,"Far")),("compact",compact_candidate(p)),("stable",stable_frame(p)))
            else:
                m=service_candidate(p,"Near",refined=True);variants=(("v3",m),("v4",m),("v5",m))
            for mode,m in variants:
                data=encode(m);rows=decode(data);name=f"{f}-{i}-{mode}.pcgm"
                (out/name).write_bytes(data)
                records.append(dict(family=f,index=i,mode=mode,tier=m.tier,file=name,height=h,diameter=d,triangles=m.triangles,
                    vertices=sum(len(v["positions"]) for v in rows.values()),surfaces=len(rows),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),alpha="a07_ind_cutout" in rows))
    result=dict(schema="a07.far-stability.cpu.v1",native=False,records=records,masks=masks)
    (out/"stability_receipt.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
