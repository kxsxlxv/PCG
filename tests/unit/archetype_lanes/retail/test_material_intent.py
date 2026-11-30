"""Shared material authoring and section mapping: real archived GIS cases."""
import json
from pathlib import Path
import pytest
from pcg import adler
from pcg.footprint import Footprint
from pcg.material_grammar import assignment_at
from pcg.archetype_lanes.retail import design
from pcg.archetype_lanes.retail.material_intent import material_intent
from pcg.archetype_lanes.retail.section_mapping import section_mapping
ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text())

@pytest.mark.parametrize("row",ROWS,ids=[r["building_id"] for r in ROWS])
def test_real_material_intent(row):
    fp=Footprint(row["building_id"],**row["footprint"])
    layout,_,_=design.plan(fp,adler.BY_ID[row["archetype"]],row["floors"],row["eave_m"],
                           tuple(map(tuple,row["party_edges"])),row["seed"])
    plan,h=material_intent(layout,row["archetype"],row["seed"],row["roof"])
    assert (plan,h)==material_intent(layout,row["archetype"],row["seed"],row["roof"])
    assert plan["footprint_digest"]==fp.digest()
    for f in layout.facades:
        assert assignment_at(plan,f.id,f.length*.5,.1)["finish"]=="plinth"
        if f.party or not f.openings:
            assert plan["facades"][f.id]["default"]["window_system"]=="none"

@pytest.mark.parametrize("bid",["osm:way:53276192","osm:way:98468697"])
def test_section_wall_mapping(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    plan=section_mapping(row)
    assert plan==section_mapping(row) and not plan["native_activation"]
    a,b=plan["sections"]
    assert a["floor_interval"][0]==0 and b["floor_interval"][1]==row["floors"]
    assert a["Z"]==b["z"] and b["Z"]==row["top_m"]
    assert all(f["section"]==s["id"] for s in plan["sections"] for f in s["facades"])
    assert len({f["id"] for s in plan["sections"] for f in s["facades"]})==sum(len(s["facades"]) for s in plan["sections"])
    assert sum(r["area_m2"] for r in plan["roof_faces"])==pytest.approx(row["area_m2"],rel=1e-5)
    assert section_mapping(dict(row,party_edges=[[0,0]])) is None
    openings=[o for s in plan["sections"] for f in s["facades"] for o in f["openings"]]
    assert sum(o["role"]=="door" for o in openings)==1
    assert any(o["role"]=="window" for f in b["facades"] for o in f["openings"])
    assert all(o["role"]=="window" and o["floor"]>=b["floor_interval"][0] for f in b["facades"] for o in f["openings"])
    assert all(o["z"]>=b["z"] and o["z"]+o["height"]<=b["Z"]+1e-8 for f in b["facades"] for o in f["openings"])
