"""Stage24 source-level repair on actual archived contours and exact final generator."""
from pathlib import Path
import json
from copy import deepcopy
from dataclasses import asdict
import pytest
from pcg import adler
from pcg.footprint import Footprint
from pcg._grammar_bays import window_offsets
from pcg.archetype_lanes.retail import design
from pcg.archetype_lanes.retail.release import generate
from pcg.archetype_lanes.retail.frontage_rework import rework,TIERS,rectangle,rect_overlap

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

def simple(row):
    fp=Footprint(row["building_id"],**row["footprint"])
    layout,front,overrides=design.plan(fp,adler.BY_ID[row["archetype"]],row["floors"],row["eave_m"],[tuple(p) for p in row["party_edges"]],row["seed"])
    arch=asdict(layout)
    for f in arch["facades"]:
        if f["id"] in overrides:f["profile"]=asdict(overrides[f["id"]])
        f["openings"]=list(f["openings"])
    arch["facades"]=list(arch["facades"])
    plan=dict(id=row["building_id"],use="retail",decision=dict(archetype=dict(id=row["archetype"])),architecture=arch,parts=[])
    return {t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}

def check(recipes,row):
    snapshot=deepcopy(recipes)
    out,audit=rework(recipes,row["obstacles"])
    assert snapshot==recipes and (out,audit)==rework(recipes,row["obstacles"])
    fs=out["Near"]["plan"]["architecture"]["facades"]
    for t in TIERS:
        assert out[t]["plan"]["architecture"]["facades"]==fs
        assert out[t]["plan"]["parts"]==recipes[t]["plan"]["parts"]
        assert out[t]["keys"]==recipes[t]["keys"]
    old={f["id"]:f for f in recipes["Near"]["plan"]["architecture"]["facades"]}
    assert len(audit["facades"])==len(fs)
    for f,record in zip(fs,audit["facades"]):
        assert record["candidate_area_m2"]>=record["original_area_m2"]-1e-8
        if f["party"] or f["courtyard"]:assert f["openings"]==old[f["id"]]["openings"]
        profile=f.get("profile",out["Near"]["plan"]["architecture"]["profile"])
        cc=window_offsets(f["length"],profile["window_width"],profile["spacing"],profile["margin"])
        for i,o in enumerate(f["openings"]):
            if o["role"]=="window":
                assert any(abs(c-o["u"]-o["width"]*.5)<1e-6 for c in cc)
            if o["role"]=="door":
                assert o["floor"]==0
                if ":stage24:entry" in o["id"]:assert o["z"]==0
                else:assert o in old[f["id"]]["openings"]
            assert not any(rect_overlap(rectangle(o),rectangle(p),eps=-1e-7) for p in f["openings"][:i])
        assert all(o in f["openings"] for o in old[f["id"]]["openings"] if o["role"]=="door")
    return audit

@pytest.mark.parametrize("row",ROWS,ids=lambda r:r["building_id"])
def test_real_contour_frontage(row):
    a=check(simple(row),row)
    assert a["secondary_entries"]<=3

@pytest.mark.parametrize("bid",["osm:way:53276192","osm:way:98468697"])
def test_exact_final_recipe(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    v,reason=generate(row,row,finish_refinement=True)
    assert reason is None
    a=check({t:v[t]["recipe"] for t in TIERS},row)
    assert sum(x["candidate_area_m2"] for x in a["facades"])>sum(x["original_area_m2"] for x in a["facades"])
