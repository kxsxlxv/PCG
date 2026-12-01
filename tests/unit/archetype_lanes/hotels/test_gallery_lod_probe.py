"""V6 independent gallery coverage and actual closed supported opaque Far bands."""
import json
from pathlib import Path
import sys
import pytest
from shapely.geometry import Polygon
from pcg.archetype_lanes.hotels import gallery_lod_probe as g
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=[s for s in json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text()) if s["area_m2"]>=600 and s["archetype"] in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery")]
@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_far_nonwalkable_bands(spec,capsys):
    baseline=export_plan(spec);before=json.dumps(baseline,sort_keys=True)
    a=g.build(spec,baseline);assert a==g.build(spec,baseline)
    assert a["near_gallery_length_m"]>=a["v4_gallery_length_m"]>0
    assert a["far_opaque_length_m"]>0 and a["far_opaque_length_m"]<=a["near_gallery_length_m"]+1e-6
    assert a["far_access_openings"]==0 and a["far_total_triangles"]<=300
    assert a["far_total_triangles"]==a["far_shell_triangles"]+sum(len(m["triangles"]) for m in a["far_ribbons"])
    for m in a["far_ribbons"]:
        assert not m["access"] and m["material"]=="concrete" and len(m["triangles"])==8 and g.manifold(m["triangles"])>0
    for fid in {m["facade"] for m in a["far_ribbons"]}:
        assert {m["floor"] for m in a["far_ribbons"] if m["facade"]==fid}=={r["floor"] for r in a["near_coverage"] if r["facade"]==fid}
    assert json.dumps(export_plan(spec),sort_keys=True)==before
    with capsys.disabled():
        print("A02_V6_GALLERY_RESEARCH",spec["building_id"],json.dumps({k:round(a[k],2) for k in ("near_gallery_length_m","v4_gallery_length_m","far_opaque_length_m","far_total_triangles","near_estimated_module_triangles")}),flush=True)
