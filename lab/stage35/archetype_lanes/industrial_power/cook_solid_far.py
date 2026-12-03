"""Standalone solid Far baseline/candidate receipts."""
import argparse,hashlib,json
from pathlib import Path
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.solid_far import solid_candidate,FAMILIES
from .cook import CASES

def cook(out):
    out.mkdir(parents=True,exist_ok=True);rows=[]
    for f in FAMILIES:
        for i,(h,d) in enumerate(CASES[f]):
            p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i,age=(.1,.45,.8)[i],paint=("bare","bands","checker")[i]))
            for mode in ("solid","compact"):
                m=generate(p,"Far") if mode=="solid" else solid_candidate(p)
                data=encode(m);decoded=decode(data);name=f"{f}-{i}-{mode}.pcgm"
                (out/name).write_bytes(data)
                rows.append(dict(family=f,index=i,mode=mode,file=name,height=h,diameter=d,triangles=m.triangles,
                    vertices=sum(len(v["positions"]) for v in decoded.values()),surfaces=len(decoded),bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    result=dict(schema="a07.solid-far.cpu.v1",native=False,records=rows)
    (out/"solid_receipt.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
