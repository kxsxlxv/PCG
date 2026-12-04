"""Read-only A05 audit of frozen Stage35/37 case JSON. No native renderer.
Usage: PYTHONPATH=src python lab/stage35/archetype_lanes/garages/audit.py CASES.json
"""
import argparse
import hashlib
import json
from pathlib import Path
from shapely.geometry import Polygon
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages import design


def audit_case(row):
    f=Footprint(row["building_id"],row["footprint"]["exterior"],row["footprint"].get("holes",()))
    geo=row["geo"]
    party=tuple(map(tuple,row.get("party_edges",())))
    h,floors,seed,roof=row["eave_m"],row["floors"],row["seed"],row["roof"]
    year=geo.get("construction_year")
    obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in row.get("obstacles",())]
    d=design.select(f,geo["observations_osm"],seed,floors,year,roof)
    if d.subtype.startswith("parking_"):
        raise ValueError("actual parking envelope observation required; do not infer open deck")
    layout,front,_=design.plan(f,d,floors,h,party,seed)
    gs=design.gates(f,layout,front,d,seed,year)
    modules=design.attachments(f,layout,front,d,seed,roof,h,row["observed_height"],obstacles,year)
    if not gs or sum(m["kind"]=="garage_row" for m in modules)!=len(gs):
        raise ValueError("no complete unobstructed gate arrangement")
    assert layout.footprint_digest==f.digest() and layout.floor_levels[-1]==h
    assert all(not fc.openings for fc in layout.facades if fc.party)
    assert all(o.role!="door" for fc in layout.facades for o in fc.openings)
    assert modules==design.attachments(f,layout,front,d,seed,roof,h,row["observed_height"],obstacles,year)
    faces={fc.id:fc for fc in layout.facades}
    bounds=[]
    for m in modules:
        fc=faces[m["facade"]]
        assert not fc.party
        q=Polygon([fc.point(u,0,-v)[:2] for u,v in
                   ((m["u"],m["d0"]),(m["U"],m["d0"]),(m["U"],m["d1"]),(m["u"],m["d1"]))])
        assert all(q.intersection(o).area<1e-6 for o in obstacles)
        assert q.intersection(f.polygon()).area<1e-6
        for other,low,high in bounds:
            if min(high,m["Z"])>max(low,m["z"])+1e-7:
                assert q.intersection(other).area<1e-6
        bounds.append((q,m["z"],m["Z"]))
    return dict(id=f.building_id,subtype=d.subtype,area_m2=round(f.polygon().area,3),
                floors=floors,floor_source=geo.get("floor_source"),height_source=geo.get("height_source"),
                party_edges=len(party),gates=len(gs),upper_windows=sum(len(fc.openings) for fc in layout.facades),
                near_addon_triangles=12*len(modules),
                lite_addon_triangles=12*sum(not m["secondary"] for m in modules),
                plan_digest=layout.digest())


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("cases",type=Path)
    args=parser.parse_args()
    raw=args.cases.read_bytes()
    rows=json.loads(raw)
    accepted=[]; rejected=[]; seen=set()
    for row in rows:
        if row.get("use")!="garage":
            continue
        bid=row["building_id"]
        if not bid.startswith("osm:") or bid in seen:
            rejected.append(dict(id=bid,reason="non-OSM or duplicate ID")); continue
        seen.add(bid)
        try:
            accepted.append(audit_case(row))
        except (ValueError,AssertionError) as exc:
            rejected.append(dict(id=bid,reason=str(exc) or "geometry assertion"))
    print(json.dumps(dict(source_sha256=hashlib.sha256(raw).hexdigest(),
                          candidate_count=len(seen),accepted=accepted,rejected=rejected,
                          note="Addon triangle estimates only. No shell/compiler/native acceptance."),
                     ensure_ascii=False,indent=2))
    if rejected or not accepted:
        raise SystemExit(1)


if __name__=="__main__":
    main()
