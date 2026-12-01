"""Actual frozen OSM, real binary/recipe roundtrip and fail-closed geometry."""
from copy import deepcopy
import json
from pathlib import Path
import numpy as np
import pytest
import sys
from pcg.archetype_lanes.hotels import occupied_export as e, massing_probe,section_architecture
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=[s for s in json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text()) if s["building_id"] in e.IDS]
@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_real_occupied_export(spec,tmp_path,capsys):
    a=e.canonical(spec);assert a==e.canonical(spec)
    baseline=export_plan(spec)
    unchanged=json.dumps(baseline,sort_keys=True,allow_nan=False)
    dest=tmp_path/"case";reports=e.export_case(spec,baseline,dest)
    assert len({r["shell_triangles"] for r in reports.values()})==1
    assert reports["Near"]["accessible_terraces"] and reports["Lite"]["accessible_terraces"]
    assert reports["Near"]["guard_triangles"]>0
    for tier,r in reports.items():
        assert 0<r["triangles"]<=e.BUDGETS[tier]
        recipe,meta=e.tier_recipe(spec,a,baseline,tier)
        blob,_=e.encode(recipe)
        assert e.roundtrip(blob,json.loads(json.dumps(recipe)))["sha256"]==r["sha256"]
        assert (dest/(tier+".pcgm")).read_bytes()==blob
        if not meta["accessible_terraces"]:
            assert not any(o.get("access_kind")=="terrace" for f in recipe["plan"]["architecture"]["facades"] for o in f["openings"])
        with pytest.raises(ValueError):e.roundtrip(blob[:-1],recipe)
    assert not spec.get("occupied_section_experiment")
    assert json.dumps(baseline,sort_keys=True,allow_nan=False)==unchanged
    assert json.dumps(export_plan(spec),sort_keys=True,allow_nan=False)==unchanged
    with capsys.disabled():
        print("A02_OCCUPIED_CPU",spec["building_id"],json.dumps({tier:{k:r[k] for k in ("triangles","shell_triangles","guard_triangles","accessible_terraces")} for tier,r in reports.items()},sort_keys=True),flush=True)

def test_reject_malformed():
    spec=CASES[0];m=massing_probe.mesh(spec);a=section_architecture.build(spec)
    bad=deepcopy(a);bad["facades"][1]["shell_wall_id"]=bad["facades"][0]["shell_wall_id"]
    with pytest.raises(ValueError):e.validate(spec,m,bad)
    bad=deepcopy(m);bad["sections"][1]["polygon"][0]=(1000.,1000.)
    with pytest.raises(ValueError):e.validate(spec,bad,a)
    bad=deepcopy(a);f=next(f for f in bad["facades"] if f["party"]);f["openings"]=[dict(floor=0)]
    with pytest.raises(ValueError):e.validate(spec,m,bad)
    bad=deepcopy(m);bad["triangles"].append(bad["triangles"][0])
    with pytest.raises(ValueError):e.validate(spec,bad,a)
    bad=deepcopy(m);bad["triangles"][0]=("base",(-1,1,2))
    with pytest.raises(ValueError):e.validate(spec,bad,a)
    bad=deepcopy(a);bad["terraces"][0]["guards"].pop()
    with pytest.raises(ValueError):e.guard_parts(spec,m,bad)
    with pytest.raises(ValueError):e.canonical(dict(spec,archetype_lane=None))
    with pytest.raises(ValueError):e.canonical(dict(spec,building_id="osm:way:0"))
