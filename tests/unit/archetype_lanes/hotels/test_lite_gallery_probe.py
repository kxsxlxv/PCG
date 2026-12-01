"""Actual physical slab/guard Lite feasibility, no Near mutation or activation."""
import json
from pathlib import Path
import sys
import pytest
from pcg.archetype_lanes.hotels import lite_gallery_probe as g
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=[s for s in json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text()) if s["area_m2"]>=600 and s["archetype"] in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery")]
@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_lite_physical_feasibility(spec,capsys):
    baseline=export_plan(spec);before=json.dumps(baseline,sort_keys=True)
    r=g.build(spec,baseline);assert r==g.build(spec,baseline)
    assert r["lite_total_triangles"]<=733 and r["selected"]
    assert r["lite_retained_original_runs"]+len(r["missing_original_ids"])==r["near_count"]
    assert all(g.manifold(m["slab"])>0 and len(m["guards"])==6 and len(m["doors"])==len(m["original_ids"]) and m["triangles"]==18 for m in r["selected"])
    assert json.dumps(export_plan(spec),sort_keys=True)==before
    with capsys.disabled():
        print("A02_LITE_PHYSICAL",spec["building_id"],json.dumps({k:r[k] for k in ("near_count","merged_count","all_merged_triangles","lite_retained_original_runs","lite_total_triangles","fixed_reserve_triangles","lite_band_length_m","near_band_length_m")}),flush=True)
