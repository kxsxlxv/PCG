"""Offline occupied-volume audit on immutable actual case JSON produced by A04."""
import argparse
import json
import hashlib
from collections import Counter
from pathlib import Path
from dataclasses import asdict
from pcg.archetype_lanes.offices.occupied_sections import build_research

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cases",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError("new output required")
    raw=a.cases.read_bytes()
    rows=json.loads(raw.decode("utf-8-sig"))
    if len({s["building_id"] for s in rows})!=len(rows):raise ValueError("duplicate audit IDs")
    a.output.mkdir()
    report=[]
    for spec in rows:
        try:r,reason=build_research(spec)
        except ValueError as exc:r,reason=None,str(exc)
        meta=dict(id=spec["building_id"],archetype=spec["archetype"],floors=spec["floors"],
                  observed_height=spec["observed_height"],top_m=spec["top_m"],roof=spec["roof"],
                  floor_source=spec["geo"]["floor_source"],height_source=spec["geo"]["height_source"],
                  party_edges=len(spec.get("party_edges",[])),holes=len(spec["footprint"].get("holes",[])))
        if r is None:report.append(dict(meta,status="excluded",reason=reason));continue
        row=dict(meta,status="research_only",triangles=r["triangles"],
                 terrace_m2=r["terrace_m2"],volume_m3=r["volume_m3"],
                 floor_levels=r["floor_levels"],sections=[asdict(s) for s in r["sections"]],section_records=r["section_records"],roof_records=r["roof_records"],
                 footprint_digest=r["footprint_digest"],roof_union_error_m2=r["roof_union_error_m2"])
        data=dict(row,shell=asdict(r["shell"]),sections=[asdict(s) for s in r["sections"]],walls=r["walls"])
        (a.output/(spec["building_id"].replace(":","-")+".json")).write_text(json.dumps(data,indent=2),encoding="utf-8")
        report.append(row)
    manifest=dict(input_sha256=hashlib.sha256(raw).hexdigest(),source="frozen real office extract resolved case list",
                  total=len(report),eligible=sum(r["status"]=="research_only" for r in report),
                  excluded_reasons=dict(Counter(r["reason"] for r in report if r["status"]=="excluded")),rows=report)
    (a.output/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
if __name__=="__main__":main()
