"""Offline occupied-volume audit on immutable actual case JSON produced by A04."""
import argparse
import json
from pathlib import Path
from dataclasses import asdict
from pcg.archetype_lanes.offices.occupied_sections import build_research

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cases",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError("new output required")
    rows=json.loads(a.cases.read_text(encoding="utf-8-sig"))
    a.output.mkdir()
    report=[]
    for spec in rows:
        try:r,reason=build_research(spec)
        except ValueError as exc:r,reason=None,str(exc)
        if r is None:report.append(dict(id=spec["building_id"],status="excluded",reason=reason));continue
        row=dict(id=spec["building_id"],status="research_only",triangles=r["triangles"],
                 terrace_m2=r["terrace_m2"],volume_m3=r["volume_m3"],
                 top_m=spec["top_m"],floor_levels=r["floor_levels"],
                 footprint_digest=r["footprint_digest"],roof_union_error_m2=r["roof_union_error_m2"])
        data=dict(row,shell=asdict(r["shell"]),sections=[asdict(s) for s in r["sections"]],walls=r["walls"])
        (a.output/(spec["building_id"].replace(":","-")+".json")).write_text(json.dumps(data,indent=2),encoding="utf-8")
        report.append(row)
    (a.output/"manifest.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
if __name__=="__main__":main()
