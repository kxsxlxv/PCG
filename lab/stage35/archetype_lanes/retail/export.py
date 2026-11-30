"""Explicit experiment entrypoint. Does not change normal Stage35 dispatch.
Run with PYTHONPATH=src:lab python -m stage35.archetype_lanes.retail.export spec.json out.json
"""
from dataclasses import asdict
import argparse
import json
from pathlib import Path
from shapely.geometry import Polygon
from pcg import adler
from pcg.footprint import Footprint
from pcg.geometry import Shell, Surface
from pcg.archetype_lanes.retail import design
from stage35.adler_plan import export_adler, allocate_modules
from stage35.plan_export import skeleton_roof_shell

def export_retail(spec):
    if spec.get("use")!="retail" or spec.get("archetype") not in design.IDS:
        raise ValueError("retail-only prototype")
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    a=adler.BY_ID[spec["archetype"]]
    eave=spec["eave_m"]
    base=export_adler(spec,skeleton_roof_shell)
    layout,front,overrides=design.plan(f,a,spec["floors"],eave,
        tuple(map(tuple,spec.get("party_edges",()))),spec["seed"])
    s=base["shell"]
    shell=Shell(f.building_id,tuple(map(tuple,s["vertices"])),
        tuple(Surface(row["id"],row["role"],tuple(row["verts"])) for row in s["surfaces"]),())
    obstacles=[Polygon(row["exterior"],row.get("holes",())) for row in spec.get("obstacles",())]
    candidates=design.attachments(f,layout,front,a,spec["seed"],base["roof_actual"],eave,
        spec["observed_height"],obstacles)
    near,omitted=allocate_modules(candidates,shell,base["budget"])
    lite,omit_lite=allocate_modules([m for m in near if not m["secondary"]],shell,base["lite_budget"])
    records=[dict(asdict(fc),profile=asdict(overrides[fc.id])) if fc.id in overrides
             else asdict(fc) for fc in layout.facades]
    return dict(base,facades=records,lite_facades=records,far_facades=records,
        profile=asdict(layout.profile),floor_levels=layout.floor_levels,modules=near,
        lite_modules=lite,omitted_near=omitted,
        omitted_lite=omitted+omit_lite+[m["id"] for m in near if m["secondary"]])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec",type=Path);p.add_argument("out",type=Path)
    args=p.parse_args()
    args.out.write_text(json.dumps(export_retail(json.loads(args.spec.read_text())),
        sort_keys=True,allow_nan=False),encoding="utf-8")
