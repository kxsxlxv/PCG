"""Five frozen GIS cases, actual corner geometry and hybrid budget."""
import json
from pathlib import Path
import sys
import pytest
from pcg.archetype_lanes.hotels import corner_gallery_probe as g
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=[s for s in json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text()) if s["area_m2"]>=600 and s["archetype"] in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery")]
@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_corner_and_hybrid(spec,capsys):
    baseline=export_plan(spec);before=json.dumps(baseline,sort_keys=True)
    r=g.build(spec,baseline);assert r==g.build(spec,baseline)
    assert 0<r["lite_triangles"]<=733 and r["retained_rhythm"]>0
    assert r["all_physical_triangles"]+r["corner_saved_triangles"]==r["old_all_physical_triangles"]
    if r["tradeoff"]["qualifying"]:
        assert r["physical_original_length"]>0 and r["retained_rhythm"]>=.85*r["near_length"]-1e-6
    assert r["roof_saved_triangles"]>=0 and all(g.manifold(m["triangles"])>0 for m in r["merged_coping"])
    assert r["lite_triangles"]==r["shell_triangles"]+r["fixed_reserve"]+sum(m["triangles"] for m in r["physical"])+sum(len(m["triangles"]) for m in r["opaque"])
    for m in r["physical"]:
        assert g.manifold(m["slab"])>0 and len(m["doors"])==len(m["original_ids"]) and m["guard_height"]>=.95
        assert m["triangles"]==len(m["slab"])+len(m["guards"])
    assert all(not m["access"] and g.manifold(m["triangles"])>0 for m in r["opaque"])
    assert not {i for m in r["physical"] for i in m["original_ids"]}&set(r["suppressed_original_access_ids"])
    assert json.dumps(export_plan(spec),sort_keys=True)==before
    with capsys.disabled():
        print("A02_V6_CORNER_HYBRID",spec["building_id"],json.dumps({k:r[k] for k in ("corner_merges","corner_saved_triangles","roof_saved_triangles","obsolete_fixed_triangles","all_physical_triangles","lite_triangles","near_length","old_lite_length","physical_original_length","opaque_length","retained_rhythm","tradeoff")}),flush=True)
