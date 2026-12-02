"""R1 design-bound guard tests. Synthetic slab fixtures exercise eligibility;
frozen archive is a separate acceptance gate, not implied by these tests."""
from copy import deepcopy
from pathlib import Path
import json
import pytest
from shapely.geometry import Polygon
from pcg.archetype_lanes.hotels import hotel_v3 as v, gallery_export as g, occupied_export as b

DATA=Path(__file__).resolve().parents[4]/"lab/stage35/archetype_lanes/hotels/pilot-osm.json"
def test_source_footer_priors():
    specs={x["building_id"]:x for x in json.loads(DATA.read_text())}
    for bid in (*v.PAIR,v.BRIDGE):
        spec=specs[bid];recipes={t:{"plan":{"id":bid,"use":"hotel","parts":[]}} for t in v.TIERS}
        fixed,source=v.apply_footer(spec,recipes)
        assert source and all(fixed[t]==fixed["Near"] for t in v.TIERS)
        assert "roof_color_srgb" not in recipes["Near"]["plan"]
        if bid in v.PAIR:
            assert fixed["Near"]["plan"]["roof_color_srgb"]=={"srgb":[.5]*3,"confidence":.35}
            recipes["Near"]["plan"]["roof_color_srgb"]={"srgb":[.1]*3,"confidence":1}
        else:
            assert fixed["Near"]["plan"]["building_condition"]["construction_year"]==2014
            recipes["Near"]["plan"]["building_condition"]={"construction_year":2020}
        with pytest.raises(ValueError):v.apply_footer(spec,recipes)
        wrong=deepcopy(spec);wrong["geo"]["observations_osm"]={}
        with pytest.raises(ValueError):v.footer_prior(wrong)
    assert v.footer_prior(specs["osm:way:725235321"])==({},{})

def fixture():
    # 3m floors, 30m main elevation, repeated 20m existing decks.
    bid=v.PILOTS[0];levels=[0.,3.,6.,9.,12.]
    fp={"exterior":[[0,0],[30,0],[30,12],[0,12]],"holes":[]}
    spec=dict(building_id=bid,floors=4,roof="flat",footprint=fp,obstacles=[])
    f=dict(id="main",start=[0,0],end=[30,0],outward=[0,-1],length=30.,
           party=False,courtyard=False,openings=[dict(id="entry",role="door",floor=0,u=1,z=0,width=3,height=2.35)])
    parts=[]
    for fl in range(1,4):
        z=levels[fl]+.02;Z=z+.15;mid=f"deck{fl}"
        poly=Polygon([(5,0),(25,0),(25,-1.2),(5,-1.2)])
        parts.append(g.make_part(mid,"slab","balcony_slab",b.prism(poly,z,Z)))
        ts=[]
        for (x,y),(X,Y) in (((5,0),(5,-1.2)),((5,-1.2),(25,-1.2)),((25,-1.2),(25,0))):
            A,B,C,D=(x,y,Z),(X,Y,Z),(X,Y,Z+.96),(x,y,Z+.96)
            ts.extend([[A,B,C],[A,C,D]])
        parts.append(g.guard_part(mid+":guard",ts))
        f["openings"].append(dict(id=f"door{fl}",role="balcony_door",floor=fl,u=10,z=Z,width=2,height=2.))
    recipe=dict(plan=dict(id=bid,use="hotel",decision={"actual_roof":"flat"},architecture=dict(facades=[f],floor_levels=levels),parts=parts),
        keys=sorted((p["module"],p["role"],-1) for p in parts))
    return spec,{t:deepcopy(recipe) for t in v.TIERS}

def test_coherent_existing_stack():
    spec,recipes=fixture();snapshot=deepcopy(recipes)
    out,audit=v.macro_stack(spec,recipes)
    assert audit["status"]=="candidate" and audit["candidate_thickness_m"]==.42
    assert recipes==snapshot and out["Far"]==snapshot["Far"]
    assert v.macro_stack(spec,recipes)==(out,audit)
    for t in ("Near","Lite"):
        assert out[t]["keys"]==recipes[t]["keys"]
        assert out[t]["plan"]["architecture"]==recipes[t]["plan"]["architecture"]
        for old,new in zip(recipes[t]["plan"]["parts"],out[t]["plan"]["parts"]):
            if old["kind"]=="guard_sheet":assert old==new
            else:
                p,q=v.points(old),v.points(new)
                assert p[:,2].max()==q[:,2].max()
                assert q[:,2].max()-q[:,2].min()==pytest.approx(.42)
                assert (p[:,:2]==q[:,:2]).all()
                assert len(old["triangles"])==len(new["triangles"])

@pytest.mark.parametrize("reason",["missing_lite","lower_window","obstacle"])
def test_fallback_is_exact(reason):
    spec,recipes=fixture()
    if reason=="missing_lite":
        recipes["Lite"]["plan"]["parts"]=recipes["Lite"]["plan"]["parts"][:-2]
    elif reason=="lower_window":
        for t in v.TIERS:
            recipes[t]["plan"]["architecture"]["facades"][0]["openings"].append(
                dict(id="high_window",role="window",floor=0,u=12,z=1.,width=2.,height=2.))
    else:spec["obstacles"]=[{"exterior":[[6,-1],[7,-1],[7,-.5],[6,-.5]],"holes":[]}]
    out,audit=v.macro_stack(spec,recipes)
    assert audit["status"]=="fallback" and out==recipes

def test_archived_roof_schema_and_realized_precedence():
    spec,recipes=fixture()
    expected=v.macro_stack(spec,recipes)
    archived=deepcopy(spec);archived["roof_actual"]=archived.pop("roof")
    assert v.macro_stack(archived,recipes)==expected
    archived["roof"]="flat";archived["roof_actual"]="hip"
    assert v.macro_stack(archived,recipes)[0]==recipes
    archived["roof_actual"]="flat"
    recipes["Lite"]["plan"]["decision"]["actual_roof"]="hip"
    out,audit=v.macro_stack(archived,recipes)
    assert out==recipes and audit["status"]=="fallback"
