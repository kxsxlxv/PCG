"""Private archive selection for A01; only explicit lane flag differs in A/B."""
import argparse
import hashlib
import json
from pathlib import Path

ARCHIVE_SHA256="c689834c53074cf0029ff2c54ed0ec406e07f6d608af8f5c4e286f7054971a99"
# One per profile, plus no-party industrial slab for control.
IDS=(
    "osm:way:161855130", "osm:way:548563846", "osm:way:126050766",
    "osm:way:131319640", "osm:way:53742403", "osm:way:836715206",
    "osm:way:54254054", "osm:way:145032237", "osm:way:761519259",
    "osm:way:270205134", "osm:way:210834343",
)


def select(source):
    raw=Path(source).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ARCHIVE_SHA256:
        raise ValueError("Stage37 archive digest mismatch")
    rows=json.loads(raw)
    by_id={r["building_id"]:r for r in rows}
    if len(rows)!=54 or len(by_id)!=54:
        raise ValueError("Expected exact Stage37 release archive")
    baseline=[by_id[bid] for bid in IDS]
    for r in baseline:
        year=r["geo"].get("construction_year")
        if (r["use"]!="apartments" or r["roof"]!="flat" or
            year is None or int(year)<1990 or "archetype_lane" in r):
            raise ValueError("Incompatible archived control: "+r["building_id"])
    if len({r["archetype"] for r in baseline})!=10:
        raise ValueError("Pilot must cover all ten A01 profiles")
    candidate=[dict(r,archetype_lane="modern-residential") for r in baseline]
    return baseline,candidate


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    base,candidate=select(args.archive)
    args.out.mkdir(parents=True,exist_ok=True)
    for name,rows in (("baseline",base),("candidate",candidate)):
        (args.out/(name+"-cases.json")).write_text(json.dumps(rows,allow_nan=False),encoding="utf-8")
    print("A01_PILOT",len(base),len({r["archetype"] for r in base}),ARCHIVE_SHA256)


if __name__=="__main__":
    main()
