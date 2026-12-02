"""Synthetic eligibility tests, not archived geometry acceptance."""
from copy import deepcopy
import pytest
from shapely.geometry import Polygon
from pcg.archetype_lanes.hotels import entry_macro as e, gallery_export as g, occupied_export as b

def fixture():
    bid=e.PAIR[0]
    spec=dict(building_id=bid,geo={"observations_osm":{"roof:colour":"grey","building:colour":"floralwhite","building:levels":"8"}},
        footprint={"exterior":[[0,0],[44,0],[44,12],[0,12]],"holes":[]},obstacles=[])
    f=dict(id="main",start=[0,0],end=[44,0],outward=[0,-1],length=44.,party=False,courtyard=False,
        openings=[dict(id="door",role="door",floor=0,u=20.4,z=.05,width=3.2,height=2.35)])
    def part(mid,role,u,U,d,D,z,Z):
        return g.make_part("main:a02:"+mid,role,"concrete",b.prism(Polygon([(u,-d),(U,-d),(U,-D),(u,-D)]),z,Z))
    parts=[part("porte_cochere:0","porte_cochere",18.75,25.25,0,3.6,2.7,2.98),
           part("post:0","post",18.87,19.19,3.12,3.44,0,2.7),
           part("post:1","post",24.81,25.13,3.12,3.44,0,2.7)]
    r=dict(plan=dict(id=bid,use="hotel",architecture=dict(facades=[f],floor_levels=[0,3.2,6.4]),parts=parts),
        keys=sorted((p["module"],p["role"],-1) for p in parts))
    rs={t:deepcopy(r) for t in e.TIERS}
    rs["Far"]["plan"]["parts"]=[];rs["Far"]["keys"]=[]
    return spec,rs

def test_explicit_opt_in_and_deterministic_pair():
    spec,rs=fixture();snapshot=deepcopy(rs)
    assert e.propose(spec,rs)[0]==rs
    out,a=e.propose(spec,rs,enabled=True)
    assert a["status"]=="candidate",a
    assert rs==snapshot and out["Far"]==rs["Far"]
    assert e.propose(spec,rs,enabled=True)==(out,a)
    for t in ("Near","Lite"):
        assert out[t]["plan"]["parts"][1:]==rs[t]["plan"]["parts"][1:]
        assert out[t]["keys"]==rs[t]["keys"]
        assert a["tiers"][t]["after_width_m"]==8
        assert len(out[t]["plan"]["parts"][0]["triangles"])==12

@pytest.mark.parametrize("reason",["obstacle","window","missing_post","wrong_identity"])
def test_fallback_preserves_all_bytes(reason):
    spec,rs=fixture()
    if reason=="obstacle":
        spec["obstacles"]=[{"exterior":[[18.1,-1],[18.6,-1],[18.6,-.5],[18.1,-.5]],"holes":[]}]
    elif reason=="window":
        for t in e.TIERS:
            rs[t]["plan"]["architecture"]["facades"][0]["openings"].append(
                dict(id="upper",role="window",floor=0,u=18.1,z=2.5,width=.5,height=.5))
    elif reason=="missing_post":rs["Lite"]["plan"]["parts"].pop()
    else:spec["geo"]["observations_osm"]["roof:colour"]="red"
    out,a=e.propose(spec,rs,enabled=True)
    assert a["status"]=="fallback" and out==rs


def test_legacy_recipe_unchanged_schema_and_far_upper_conversion():
    from pcg.archetype_lanes.hotels import entry_legacy as legacy
    import numpy as np
    spec,rs=fixture()
    for t in ("Near","Lite"):
        for p in rs[t]["plan"]["parts"]:
            p["kind"]="detail";p.pop("surface_material")
        shell=g.make_part("host","wall","wall",b.prism(Polygon([(0,0),(44,0),(44,12),(0,12)]),0,6.4),"shell")
        shell.pop("surface_material")
        rs[t]["plan"]["parts"].append(shell)
        rs[t]["keys"].append(("host","wall",-1))
    for t in e.TIERS:
        rs[t]["plan"]["architecture"]["facades"][0]["openings"].append(
            dict(id="upper",role="window" if t=="Far" else "balcony_door",floor=1,u=21.,z=3.37,width=1.6,height=2.2))
    snapshot=deepcopy(rs);out,a=e.propose(spec,rs,enabled=True)
    assert a["status"]=="candidate",a
    assert rs==snapshot and out["Far"]==rs["Far"]
    for t in ("Near","Lite"):
        r=rs[t];f=out[t]
        raw,_=b.encode(r,lambda p:"wall" if p["kind"]=="shell" else "concrete",quantized_normals=True)
        changed,receipt=legacy.replay(raw,r,f,a["tiers"][t]["module"])
        assert changed!=raw and len(changed)==len(raw)
        assert receipt["exact_archived_reconstruction"] and receipt["unchanged_normals"]
        assert f["plan"]["parts"][0]["kind"]=="detail" and "surface_material" not in f["plan"]["parts"][0]
        bad=deepcopy(f);bad["plan"]["parts"][1]["uv"][0][0][0]+=.1
        with pytest.raises(ValueError):legacy.replay(raw,r,bad,a["tiers"][t]["module"])
        bad=deepcopy(r);bad["plan"]["parts"][0]["uv"][0][0][0]+=.1
        with pytest.raises(ValueError):legacy.audit(raw,bad)

def test_far_nonpermitted_aperture_change_rejected():
    spec,rs=fixture()
    for t in e.TIERS:
        rs[t]["plan"]["architecture"]["facades"][0]["openings"].append(
            dict(id="upper",role="window",floor=1,u=21. if t!="Far" else 22.,z=3.37,width=1.6,height=2.2))
    out,a=e.propose(spec,rs,enabled=True)
    assert a["status"]=="fallback" and out==rs
