"""CPU-only synthetic industrial fixtures and quantitative receipt."""
import argparse
import hashlib
import json
from pathlib import Path
from dataclasses import asdict
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode,TIERS

from pcg.archetype_lanes.industrial_power.audit import rotational_error,structure_inventory

CASES={"CT01":((35,35),(65,60),(150,100)),"CT02":((28,32),(55,44),(85,55)),
       "CH01":((55,6),(120,9),(210,12)),"CH02":((20,2),(50,3),(95,5)),"CH03":((30,5),(65,10),(110,18))}

def cook(out:Path):
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    for family,dimensions in CASES.items():
        for j,(h,d) in enumerate(dimensions):
            s=ComponentSpec(f"synthetic/{family}/{j}",family,h,d,j,age=(.1,.45,.8)[j],paint=("bare","bands","checker")[j])
            p=canonical_plan(s)
            for tier in TIERS:
                for alt in (False,True):
                    mesh=generate(p,tier,alternate=alt)
                    data=encode(mesh); rows=decode(data)
                    name=f"{family}-{j}-{tier}-{'alt' if alt else 'base'}.pcgm"
                    (out/name).write_bytes(data)
                    records.append(dict(spec=asdict(s),plan=asdict(p),tier=tier,alternate=alt,file=name,
                        triangles=mesh.triangles,vertices=sum(len(v["positions"]) for v in rows.values()),
                        surfaces=len(rows),bounds=mesh.bounds,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),
                        profile_error=rotational_error(p,tier,alt),structure=structure_inventory(mesh)))
    result=dict(schema="a07.synthetic-industrial-cpu.v1",provenance="synthetic",native=False,records=records)
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2),encoding="utf-8")
    print(f"{len(records)} mesh files; synthetic CPU only")
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    cook(parser.parse_args().out)
