"""Prepare paired retail pilot cases from the frozen real Adler extract only."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
from shapely.strtree import STRtree
from pcg import adler
from pcg.footprint import Footprint
from pcg.archetypes import stable
from pcg.archetype_lanes.retail import design
from stage35.adler_cases import case, classify, int_tag, metric_shape, ROOF, construction_year, rings

SOURCE_SHA256="106ef6741a40d2831feabf63625b90c65185eb01ca6adf8818dbcfe62648e9db"
# Explicitly controlled subtypes: all eight retail examples from Stage37 archive,
# including the small 1-floor mall proxy; not asserted actual architecture.
CONTROLLED = (
    ("osm:way:321097667",design.N),
    ("osm:way:54147487",design.M),
    ("osm:way:53276192",design.G),
    ("osm:way:54253640",design.C),
    ("osm:way:98468697",design.M),
    ("osm:way:965528057",design.C),
    ("osm:way:209887587",design.M),
    ("osm:way:728085066",design.C),
)
SEED=3701

def candidate_rows(features, ages):
    geometries=[metric_shape(feature) for feature in features]
    index=STRtree(geometries)
    entries={}
    for feature, geometry in zip(features,geometries,strict=True):
        if geometry.geom_type=="Polygon" and geometry.is_valid and classify(feature["properties"])=="retail":
            bid=feature["id"]
            if bid in entries:
                raise ValueError(f"duplicate retail ID {bid}")
            entries[bid]=(geometry,feature["properties"],bid)
    rows=[]
    excluded=Counter()
    for bid,key in CONTROLLED:
        if bid not in entries:
            raise ValueError(f"Frozen controlled real retail ID missing: {bid}")
        row=case(entries[bid],adler.BY_ID[key],geometries,index,SEED,True,ages.get(bid))
        rows.append(row)
    used={row["building_id"] for row in rows}
    # Two independent natural selections, stratified by size. Prefer
    # actual tagged height, then a courtyard, then stable ID hash.
    for band, eligible in (
            ("large", lambda area: area>=1000),
            ("small", lambda area: 40<=area<=350)):
        candidates=sorted((entry for entry in entries.values() if entry[2] not in used and eligible(entry[0].area)),
            key=lambda entry:(not bool(entry[1].get("height")),not bool(entry[0].interiors),
                stable(entry[2],SEED,"retail-natural",band)))
        for poly,tags,bid in candidates:
            floors=int_tag(tags,"building:levels") or (ages.get(bid) or {}).get("floors")
            if floors is None:
                excluded[f"{band}: no observed floors"]+=1
                continue
            roof=ROOF.get(tags.get("roof:shape"))
            if tags.get("roof:shape") and roof!="flat":
                excluded[f"{band}: nonflat observed roof outside first pilot"]+=1
                continue
            anchor=poly.centroid
            fp=Footprint(bid,**rings(poly,anchor.x,anchor.y))
            a=design.select(fp,tags,SEED,floors,construction_year(tags,ages.get(bid))[0],roof)
            if a is None:
                excluded[f"{band}: incompatible levels"]+=1
                continue
            try:
                row=case((poly,tags,bid),a,geometries,index,SEED,False,ages.get(bid))
                # Far contract is fail closed; do not simplify the contour.
                n=sum(len(r) for r in (fp.exterior,*fp.holes))
                if 4*n+4*len(fp.holes)-4>300:
                    raise ValueError("Far shell exceeds first-pilot bound")
            except ValueError as exc:
                excluded[f"{band}: {exc}"]+=1
                continue
            rows.append(row)
            used.add(bid)
            break
        else:
            excluded[f"{band}: no admissible candidate"]+=1
    return rows,dict(excluded),len(entries)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extract",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--age-matches",type=Path)
    args=parser.parse_args()
    raw=args.extract.read_bytes()
    source=hashlib.sha256(raw).hexdigest()
    if source!=SOURCE_SHA256:
        raise ValueError(f"Frozen Adler extract SHA mismatch: {source}")
    ages_raw=args.age_matches.read_bytes() if args.age_matches else None
    ages=json.loads(ages_raw) if ages_raw else {}
    rows,exclusions,inventory=candidate_rows(json.loads(raw)["features"],ages)
    assert 8<=len(rows)<=10 and len({r["building_id"] for r in rows})==len(rows)
    out=args.output
    out.mkdir(parents=True,exist_ok=False)
    def write(name,obj):
        path=out/name
        path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False),encoding="utf-8")
        return hashlib.sha256(path.read_bytes()).hexdigest()
    baseline=write("baseline.json",rows)
    pilot=write("pilot.json",[dict(row,archetype_lane="retail") for row in rows])
    write("selection.json",dict(source_sha256=source,attribution="© OpenStreetMap contributors",
        ages_sha256=hashlib.sha256(ages_raw).hexdigest() if ages_raw else None,
        baseline_sha256=baseline,pilot_sha256=pilot,inventory=inventory,exclusions=exclusions,
        cases=[dict(id=r["building_id"],archetype=r["archetype"],selection=r["geo"]["selection"],
                    area_m2=r["area_m2"],floors=r["floors"],floor_source=r["geo"]["floor_source"],
                    top_m=r["top_m"],height_source=r["geo"]["height_source"],roof=r["roof"],
                    roof_source=r["geo"]["roof_source"],party_edges=len(r["party_edges"]),
                    holes=len(r["footprint"]["holes"])) for r in rows]))

if __name__=="__main__":
    main()
