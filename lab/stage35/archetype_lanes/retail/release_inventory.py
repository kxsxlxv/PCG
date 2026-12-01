"""CPU-only A03 eligibility census on the frozen Adler source.

Natural deterministic selection, not the controlled pilot subtype assignment.
The coordinator remains responsible for complete mixed-use/part reconciliation.
No production writes. Reports a per-ID reason for every explicitly retail
feature, including invalid geometry, tagged parts and unsupported categories.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from shapely.strtree import STRtree
from shapely.errors import ShapelyError
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design
from pcg.archetype_lanes.retail.release import generate
from pcg.archetype_lanes.retail.occupied_bridge import SOURCE_SHA,TIERS
from stage35.adler_cases import case,classify,int_tag,metric_shape,ROOF,construction_year,rings

def retail_tag(t):
    return t.get("building") in {"retail","supermarket","mall"} or t.get("shop") in {"mall","department_store","supermarket"}

def inventory(raw,ages,seed=3701,roof_refinement=False,finish_refinement=False):
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError("Frozen source mismatch")
    features=json.loads(raw)["features"]
    ids=[f["id"] for f in features]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate raw source ID")
    geoms=[metric_shape(f) for f in features]
    tree=STRtree(geoms)
    parts={i for i,f in enumerate(features) if f["properties"].get("building:part")}
    result=[]
    for i,(f,poly) in enumerate(zip(features,geoms,strict=True)):
        t=f["properties"];bid=f["id"]
        if not retail_tag(t):continue
        row=dict(id=bid,eligible=False,reason=None,archetype=None,triangles=None)
        result.append(row)
        if i in parts:row["reason"]="observed_part";continue
        if classify(t)!="retail":row["reason"]="common_classification_not_retail";continue
        if poly.geom_type!="Polygon" or not poly.is_valid or poly.is_empty or poly.area<=0:
            row["reason"]="invalid_or_multipart_footprint";continue
        # Do not infer occupied parts for a parent already carrying observed
        # part geometry. Positive overlap with any tagged part is conservative.
        try:
            if any(j in parts and (not geoms[j].is_valid or poly.intersection(geoms[j]).area>1e-6)
                   for j in tree.query(poly,predicate="intersects")):
                row["reason"]="overlapping_or_invalid_observed_part";continue
        except ShapelyError:
            row["reason"]="observed_part_relation_unresolved";continue
        age=ages.get(bid)
        floors=int_tag(t,"building:levels") or (age.get("floors") if age else None)
        if floors is None:floors=2
        if t.get("roof:shape") and t["roof:shape"] not in ROOF:
            row["reason"]="unsupported_observed_roof";continue
        try:
            a=poly.centroid
            fp=Footprint(bid,**rings(poly,a.x,a.y))
            subtype=design.select(fp,t,seed,floors,construction_year(t,age)[0],ROOF.get(t.get("roof:shape")))
            if subtype is None:row["reason"]="incompatible_levels";continue
            row["archetype"]=subtype.id
            spec=case((poly,t,bid),subtype,geoms,tree,seed,False,age)
            variants,reason=generate(spec,spec,roof_refinement=roof_refinement,finish_refinement=finish_refinement)
            row.update(eligible=variants is not None,reason=reason,
                floors=spec["floors"],floor_source=spec["geo"]["floor_source"],top_m=spec["top_m"],
                height_source=spec["geo"]["height_source"],roof=spec["roof"],party_edges=len(spec["party_edges"]),
                triangles={tier:variants[tier]["report"]["triangles"] for tier in TIERS} if variants else None)
        except (ValueError,TypeError,KeyError,ArithmeticError,ShapelyError) as e:
            row["reason"]="canonical_case_rejected:"+str(e)
    reasons=Counter(r["reason"] or "eligible" for r in result)
    return dict(schema="a03.release-eligibility.v1",source_sha256=SOURCE_SHA,raw_ids=len(ids),
        seed=seed,roof_refinement=roof_refinement,finish_refinement=finish_refinement,attribution="© OpenStreetMap contributors",scope="explicit retail tags; natural A03 selection; all other source IDs use common pipeline",
        counts=dict(reasons),cases=result)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("extract",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--age-matches",type=Path)
    p.add_argument("--roof-refinement",action="store_true")
    p.add_argument("--finish-refinement",action="store_true")
    a=p.parse_args()
    age_raw=a.age_matches.read_bytes() if a.age_matches else None
    result=inventory(a.extract.read_bytes(),json.loads(age_raw) if age_raw else {},roof_refinement=a.roof_refinement,finish_refinement=a.finish_refinement)
    result["age_sha256"]=hashlib.sha256(age_raw).hexdigest() if age_raw else None
    if a.output.exists():raise ValueError("Refusing overwrite")
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print("A03_RELEASE_INVENTORY",result["counts"],flush=True)

if __name__=="__main__":
    main()
