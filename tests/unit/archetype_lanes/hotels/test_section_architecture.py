"""Actual frozen OSM section access/guard authoring; not a native cook."""
import json
from pathlib import Path
import math
import pytest
from shapely.geometry import Polygon,LineString
from pcg.archetype_lanes.hotels import section_architecture,massing_probe
ROOT=Path(__file__).resolve().parents[4]
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))
PROBES=[s for s in CASES if s["archetype"] in ("terraced_aparthotel","panoramic_hotel","resort_room_wing") and s["floors"]>=4]
@pytest.mark.parametrize("spec",PROBES,ids=lambda s:s["building_id"])
def test_section_facades_and_usable_terrace(spec):
    plan=section_architecture.build(spec)
    assert plan and section_architecture.build(spec)==plan
    shell=massing_probe.mesh(spec)
    assert len(plan["facades"])==len(shell["section_walls"])
    assert plan["floor_levels"][-1]==spec["eave_m"]
    assert {f["shell_wall_id"] for f in plan["facades"]}=={w["id"] for w in shell["section_walls"]}
    assert len(plan["terraces"])==shell["terrace_components"]
    by_id={f["id"]:f for f in plan["facades"]}
    openings=[o for f in plan["facades"] for o in f["openings"]]
    assert len({o["id"] for o in openings})==len(openings)
    assert sum(o.get("access_kind")=="terrace" for o in openings)==len(plan["terraces"])
    assert any(o["role"]=="door" and o["floor"]==0 for o in openings)
    for t,region in zip(plan["terraces"],[r for r in shell["roof_regions"] if r["role"]=="terrace"],strict=True):
        poly=Polygon(region["exterior"],region["holes"])
        assert poly.buffer(5e-7).covers(Polygon(t["landing"]))
        assert Polygon(t["landing"]).area>=1.3
        assert t["guard_length_m"]>0
        assert math.isclose(t["guard_length_m"]+t["shell_wall_boundary_m"],poly.length,abs_tol=1e-5)
        f=by_id[t["access_facade"]]
        assert f["section"]=="upper" and not f["party"]
        o=next(o for o in f["openings"] if o["id"]==t["access_opening"])
        assert o["role"]=="door" and o["access_kind"]=="terrace"
        assert math.isclose(o["z"],t["z"]+.08,abs_tol=1e-8)
        assert all(g["height"]==1.10 and g["required"] for g in t["guards"])
