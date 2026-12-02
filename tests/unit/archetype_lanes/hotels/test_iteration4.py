"""V4 actual shared export: coherent full-stack wing geometry in both LODs."""
import json
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))
@pytest.mark.parametrize("spec",[s for s in CASES if s["area_m2"]>=600 and s["archetype"] in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery")],ids=lambda s:s["building_id"])
def test_coherent_wing_both_lods(spec):
    plan=export_plan(spec)
    near=[m for m in plan["modules"] if m.get("guard")]
    lite=[m for m in plan["lite_modules"] if m.get("guard")]
    assert near and {m["id"] for m in near}=={m["id"] for m in lite}
    for fid in {m["facade"] for m in near}:
        assert len({round(m["z"],6) for m in near if m["facade"]==fid})==spec["floors"]-1
    assert len({m["facade"] for m in lite})>=2
    assert sum(m["tris"] for m in lite)<=733
    assert any(m["kind"]=="wing_pier" for m in plan["modules"]) or len({m["facade"] for m in near})>=3
