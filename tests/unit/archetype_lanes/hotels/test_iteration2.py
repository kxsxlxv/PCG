"""Regressions from A02 first real native visual review."""
import json
from pathlib import Path
import sys
import pytest
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.archetype_lanes.hotels.roof_design import flat_roof_modules

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("spec", [s for s in CASES if s["roof"]=="flat"],ids=lambda s:s["building_id"])
def test_roof_modules_and_budget(spec):
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"]["holes"])
    modules=flat_roof_modules(spec,f)
    assert modules==flat_roof_modules(spec,f)
    assert not flat_roof_modules(dict(spec,observed_height=True),f)
    rings=(f.exterior,*f.holes)
    party=[LineString([rings[r][i],rings[r][(i+1)%len(rings[r])]]) for r,i in spec["party_edges"]]
    shapes=[Polygon(m["corners"]) for m in modules]
    assert all(g.is_valid and g.exterior.is_ccw and f.polygon().buffer(2e-7).covers(g) for g in shapes)
    assert sum(g.area for g in shapes)-unary_union(shapes).area<1e-5
    assert all(g.intersection(q).length<1e-6 for g in shapes for q in party)
    expected=sum(len(r) for r in rings)-len(party)
    assert sum(m["kind"]=="parapet" for m in modules)==expected
    plan=export_plan(spec)
    near=plan["modules"];lite=plan["lite_modules"]
    assert sum(m["kind"]=="parapet" for m in near)==expected
    assert sum(m["kind"]=="parapet" for m in lite)==expected
    assert all(m["kind"]!="equipment" for m in lite)
    assert sum(m["tris"] for m in lite)<sum(m["tris"] for m in near)

@pytest.mark.parametrize("spec",[s for s in CASES if s["archetype"] in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery")],ids=lambda s:s["building_id"])
def test_full_principal_deck_stack_survives_lite(spec):
    plan=export_plan(spec)
    front=max((f for f in plan["facades"] if not f["party"] and not f["courtyard"]),
              key=lambda f:(any(o["role"]=="door" for o in f["openings"]),f["length"]))
    a=[m for m in plan["modules"] if m.get("guard") and m.get("facade")==front["id"]]
    b=[m for m in plan["lite_modules"] if m.get("guard") and m.get("facade")==front["id"]]
    assert {m["id"] for m in a}=={m["id"] for m in b}
    assert len({round(m["z"],4) for m in b})==spec["floors"]-1
    assert sum(m["U"]-m["u"] for m in b)/(front["length"]*(spec["floors"]-1))>.5
