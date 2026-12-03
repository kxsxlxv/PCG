"""Mixed synthetic campus with five independent local-space meshes."""
import hashlib,json
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.scene_candidate import scene_candidate,alpha_key
from pcg.archetype_lanes.industrial_power.service_detail import ladder_mask
from pcg.archetype_lanes.industrial_power.compact_far import compact_mask
from pcg.archetype_lanes.industrial_power.far_cutout import dds,SIZE,coverage
from .cook import CASES

FAMILIES=("CT01","CT02","CH01","CH02","CH03")
POSITIONS=((-46.,0.),(26.,0.),(-32.,62.),(15.,56.),(48.,62.))
def cook(out):
    out.mkdir(parents=True,exist_ok=True);records=[];masks={}
    for key,levels in (("compact_ct02",compact_mask("CT02")),("compact_ch03",compact_mask("CH03")),("ladder",ladder_mask())):
        blob=dds(levels,SIZE);name=f"a07_cutout_{key}.dds";(out/name).write_bytes(blob)
        masks[key]=dict(file=name,bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),coverage=[coverage(v) for v in levels])
    for tier in ("Near","Lite","Far"):
        for arm in ("control","candidate","repeat"):
            for f,(x,y) in zip(FAMILIES,POSITIONS):
                h,d=CASES[f][1];p=canonical_plan(ComponentSpec(f"synthetic/{f}/1",f,h,d,1,age=.45,paint="bands"))
                m=scene_candidate(p,tier,compact_ch03=True) if arm=="candidate" else generate(p,tier)
                data=encode(m);rows=decode(data);name=f"{f}-{tier}-{arm}.pcgm";(out/name).write_bytes(data)
                records.append(dict(family=f,tier=tier,arm=arm,file=name,x=x,y=y,height=h,diameter=d,triangles=m.triangles,
                    vertices=sum(len(v["positions"]) for v in rows.values()),surfaces=len(rows),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),alpha=alpha_key(f,tier,m)))
    result=dict(schema="a07.mixed-scene.cpu.v1",native=False,records=records,masks=masks)
    (out/"scene_receipt.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result
