"""Standalone CPU cutout comparison; writes exact candidate PCG2 and shared DDS.
No dependency on Blender, no change to default cook.
"""
import argparse,json,hashlib
from pathlib import Path
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.far_cutout import far_candidate,mask_base,mip_chain,dds,coverage,MODES,SIZE
from pcg.archetype_lanes.industrial_power.compact_far import compact_candidate,compact_mask
def cook(out):
    out.mkdir(parents=True,exist_ok=True); records=[]; masks={}
    for mode in MODES:
        levels=mip_chain(mask_base(mode),SIZE,mode=mode)
        data=dds(levels,SIZE); name=f"a07_cutout_{mode}.dds"
        (out/name).write_bytes(data)
        masks[mode]=dict(file=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),coverage=[coverage(x) for x in levels])
    for family in ("CT02","CH03"):
        mode="compact_"+family.lower(); levels=compact_mask(family)
        data=dds(levels,SIZE); name=f"a07_cutout_{mode}.dds"
        (out/name).write_bytes(data)
        masks[mode]=dict(file=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),coverage=[coverage(x) for x in levels])
    mode="refined_ch03"; levels=compact_mask("CH03",refined=True)
    data=dds(levels,SIZE); name=f"a07_cutout_{mode}.dds"
    (out/name).write_bytes(data)
    masks[mode]=dict(file=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),coverage=[coverage(x) for x in levels])
    for f,dims in {"CT02":((28,32),(55,44),(85,55)),"CH03":((30,5),(65,10),(110,18))}.items():
        for i,(h,d) in enumerate(dims):
            p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i))
            base=generate(p,"Far")
            for mode in ("solid",*MODES,"compact","refined"):
                r=None if mode in ("solid","compact","refined") else far_candidate(p,mode)
                m=compact_candidate(p,refined=mode=="refined") if mode in ("compact","refined") else base if r is None else r.mesh; data=encode(m)
                name=f"{f}-{i}-{mode}.pcgm"; (out/name).write_bytes(data)
                rows=decode((out/name).read_bytes())
                records.append(dict(family=f,index=i,height=h,diameter=d,mode=mode,file=name,
                    triangles=m.triangles,surfaces=len(rows),vertices=sum(len(v["positions"]) for v in rows.values()),
                    bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),cards=sum(q.role=="a07_ind_cutout" for q in m.primitives)))
    receipt=dict(schema="a07.far-cutout.cpu.v4",native=False,masks=masks,records=records)
    (out/"cutout_receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);cook(p.parse_args().out)
