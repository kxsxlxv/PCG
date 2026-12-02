"""Create paired A/B pilot from the exact frozen Stage37 archive, no substitutions."""
import argparse
import hashlib
import json
from pathlib import Path

SOURCE_SHA256 = "c689834c53074cf0029ff2c54ed0ec406e07f6d608af8f5c4e286f7054971a99"
IDS = ["osm:way:725235321","osm:way:207637471","osm:way:207637526","osm:way:260633950","osm:way:260633951","osm:relation:538592","osm:way:207638211","osm:way:272265259","osm:way:80186697","osm:way:207637857"]
def select(raw):
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Wrong Stage37 release-cases.json SHA256")
    rows = [r for r in json.loads(raw) if r["use"] == "hotel"]
    if [r["building_id"] for r in rows] != IDS:
        raise ValueError("Frozen A02 case roster changed")
    if any("archetype_lane" in r for r in rows):
        raise ValueError("Baseline must be untagged")
    return rows, [dict(r, archetype_lane="hotels") for r in rows]

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    baseline, candidate = select(args.archive.read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    for name, rows in (("baseline", baseline), ("candidate", candidate)):
        (args.output / (name+"-cases.json")).write_text(json.dumps(rows,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("A02 matched pairs:",len(baseline),SOURCE_SHA256)
