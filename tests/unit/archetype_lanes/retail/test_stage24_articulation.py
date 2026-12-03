"""Optional Stage24 physical commercial details, exact aperture and Far parity."""
from pathlib import Path
from copy import deepcopy
import json
import pytest
from pcg.archetype_lanes.retail.release import generate
from pcg.archetype_lanes.retail.frontage_rework import rework,TIERS
from pcg.archetype_lanes.retail.stage24_articulation import add_details,closed,CAP

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

def verify(source,recipes,audit):
    snapshot=deepcopy(recipes)
    out,report=add_details(source,recipes,audit)
    assert recipes==snapshot
    assert (out,report)==add_details(source,recipes,audit)
    assert out["Far"]==recipes["Far"]
    added=[]
    for tier in ("Near","Lite"):
        old=recipes[tier]["plan"];new=out[tier]["plan"]
        assert old["architecture"]==new["architecture"]
        parts=new["parts"][len(old["parts"]):]
        assert new["parts"][:len(old["parts"])]==old["parts"]
        assert all(p["role"] in ("canopy","belt") and p["family"]=="painted_trim" and len(p["triangles"])==12 and closed(p["triangles"]) for p in parts)
        assert report["triangles"][tier]==sum(len(p["triangles"]) for p in new["parts"])<=CAP[tier]
        added.append(parts)
    assert added[0]==added[1]
    return report

@pytest.mark.parametrize("bid",["osm:way:53276192","osm:way:98468697"])
def test_real_final_details(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    v,reason=generate(row,row,finish_refinement=True)
    assert reason is None
    recipes,audit=rework({t:v[t]["recipe"] for t in TIERS},row["obstacles"])
    verify(row,recipes,audit)

def synthetic():
    # Deliberately clear rectangular test fixture, not a real GIS observation.
    def face(i,a,b,n,openings):
        import math
        return dict(id=f"test:retail:facade:0:{i}",start=a,end=b,outward=n,length=math.dist(a,b),party=False,courtyard=False,openings=openings)
    door=dict(id="test:retail:entry",role="door",floor=0,u=8.,z=.05,width=2.,height=2.5,recess=.16)
    faces=[face(0,[0,0],[20,0],[0,-1],[door]),face(1,[20,0],[20,12],[1,0],[]),
           face(2,[20,12],[0,12],[0,1],[]),face(3,[0,12],[0,0],[-1,0],[])]
    plan=dict(id="test:retail",use="retail",architecture=dict(facades=faces,floor_levels=[0.,4.5]),parts=[])
    recipes={t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}
    source=dict(building_id="test:retail",use="retail",footprint=dict(exterior=[[0,0],[20,0],[20,12],[0,12]],holes=[]),obstacles=[])
    audit=dict(id=source["building_id"],facades=[dict(facade=f["id"],classification=k) for f,k in zip(faces,("primary_public","secondary_public","service","secondary_public"))])
    return source,recipes,audit

def test_clear_synthetic_service_frontage():
    row,recipes,audit=synthetic()
    report=verify(row,recipes,audit)
    kinds={d["kind"] for d in report["details"] if d["decision"]=="added"}
    assert "inferred_loading_shutter" in kinds and "inferred_service_personnel_panel" in kinds
    assert any(k.startswith("entry_canopy:") for k in kinds)
    assert report["triangles"]["Far"]==0

def test_obstructed_apron_does_not_invent_service_access():
    row,recipes,audit=synthetic()
    row["obstacles"]=[dict(exterior=[[-1,12.25],[21,12.25],[21,17],[-1,17]],holes=[])]
    report=verify(row,recipes,audit)
    kinds={d["kind"] for d in report["details"] if d["decision"]=="added"}
    assert "inferred_loading_shutter" not in kinds and "inferred_service_personnel_panel" not in kinds
