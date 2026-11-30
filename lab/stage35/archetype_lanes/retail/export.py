"""Explicit retail export via the coordinator's canonical Adapter V1."""
import argparse
import json
from pathlib import Path
from stage35.adler_plan import export_adler
from stage35.plan_export import skeleton_roof_shell

def export_retail(spec):
    if spec.get("use")!="retail":
        raise ValueError("retail-only export")
    if spec.get("archetype_lane","retail")!="retail":
        raise ValueError("incompatible lane")
    return export_adler(dict(spec,archetype_lane="retail"),skeleton_roof_shell)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec",type=Path);p.add_argument("out",type=Path)
    args=p.parse_args()
    args.out.write_text(json.dumps(export_retail(json.loads(args.spec.read_text())),
        sort_keys=True,allow_nan=False),encoding="utf-8")
