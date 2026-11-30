"""V3 distributed gallery and canonical opaque finish regression."""
import json
from pathlib import Path
import sys
import pytest
from pcg import adler
from pcg.footprint import Footprint
from pcg.material_grammar import digest,assignment_at
from pcg.archetype_lanes.hotels import design,opaque_intent
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_opaque_authoring(spec):
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"]["holes"])
    layout,front,_=design.plan(f,adler.BY_ID[spec["archetype"]],spec["floors"],spec["eave_m"],tuple(map(tuple,spec["party_edges"])),spec["seed"])
    a=opaque_intent.build(spec,layout,front)
    assert digest(a)==digest(opaque_intent.build(spec,layout,front))
    assert a["roof_finish"]=="roof"
    obs=spec["geo"]["observations_osm"]
    if opaque_intent.rgb(obs.get("building:colour")):
        assert a["styles"]["body"]["linear_rgb"]==opaque_intent.rgb(obs["building:colour"])
    for fc in layout.facades:
        x=assignment_at(a,fc.id,fc.length/2,.2)
        assert x["finish"] in ("entry","base")
        if fc.party:assert x["window_system"]==x["guard"]=="none"

@pytest.mark.parametrize("spec",[s for s in CASES if s["archetype"] in ("terraced_aparthotel","sanatorium_gallery")],ids=lambda s:s["building_id"])
def test_distributed_lite(spec):
    plan=export_plan(spec)
    near=[m for m in plan["modules"] if m.get("guard")]
    lite=[m for m in plan["lite_modules"] if m.get("guard")]
    assert len({m["facade"] for m in lite})>=2
    assert {m["id"] for m in lite}<={m["id"] for m in near}
    assert len({round(m["z"],4) for m in lite})==spec["floors"]-1
