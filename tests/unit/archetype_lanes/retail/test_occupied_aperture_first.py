"""Pilot03 research regression: no opening sacrifice and real geometry LOD."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
import math
from shapely.geometry import Polygon
from pcg.archetype_lanes.retail.occupied_podium import prototype
from pcg.archetype_lanes.retail.occupied_bridge import APPROVED,TIERS,make_recipe,encode,readback
from pcg.archetype_lanes.retail.occupied_details import make as pilot02
from pcg.archetype_lanes.retail.occupied_aperture_first import make,CAP,cook_details

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

def openings(recipe):
    return {o["id"]:o for f in recipe["plan"]["architecture"]["facades"] for o in f["openings"]}

@pytest.mark.parametrize("bid",APPROVED)
def test_aperture_first(bid,tmp_path):
    case=next(r for r in ROWS if r["building_id"]==bid)
    old=deepcopy(case)
    shell,vol,n0=make_recipe(case,old,True)
    baseline= openings(shell)
    model=prototype(case)
    lower=Polygon(model["base_rings"][0],model["base_rings"][1:])
    upper=Polygon(model["upper_rings"][0],model["upper_rings"][1:])
    terrace=lower.difference(upper)
    obstacles=[Polygon(o["exterior"],o["holes"]) for o in case["obstacles"]]
    prior=pilot02(case,old,"Near")[0]
    prior_area=sum(o["width"]*o["height"] for o in openings(prior).values() if o["role"]=="window")
    report=cook_details(case,old,tmp_path/"cook")
    refs=None
    for tier in TIERS:
        recipe,expected,n,audit=make(case,old,tier)
        ops=openings(recipe)
        assert all(ops[k]==v for k,v in baseline.items())
        if refs is None:refs=ops
        assert ops==refs
        assert audit["aperture_area_m2"]>prior_area
        assert expected==vol and audit["shell_triangles"]==n0
        assert [p for p in recipe["plan"]["parts"] if p["kind"]=="shell"]==shell["plan"]["parts"]
        assert n==report[tier]["triangles"]<=CAP[tier]
        assert audit["roof_union_error_m2"]<1e-6 and audit["nonwalkable"]
        assert audit["accessory_top_m"]<=case["top_m"]+1.115
        assert any(p["role"]=="canopy" for p in audit["details"])
        def shape(p):
            return Polygon(p["footprint"],p["holes"])
        canopy=next(p for p in audit["details"] if p["role"]=="canopy")
        piers=[p for p in audit["details"] if p["support"]=="ground+podium_wall+canopy"]
        assert len(piers)==2
        for pier in piers:
            assert pier["z"]==0 and math.isclose(pier["Z"],canopy["z"],abs_tol=1e-8)
            assert shape(canopy).buffer(1e-8).covers(shape(pier))
            assert all(shape(pier).intersection(o).area<1e-7 for o in obstacles)
        for p in audit["details"]:
            q=shape(p)
            if p["role"]=="parapet":
                host=upper if p["section"]=="upper" else terrace
                assert host.buffer(1e-8).covers(q)
            if p["role"]=="equipment":
                assert p["z"]==case["top_m"] and upper.buffer(1e-8).covers(q)
        for i,p in enumerate(audit["details"]):
            for q in audit["details"][:i]:
                if p["z"]<q["Z"]-1e-7 and p["Z"]>q["z"]+1e-7:
                    assert shape(p).intersection(shape(q)).area<1e-7
        assert readback(encode(recipe),recipe,expected,n)["manifold"]
        assert encode(recipe)==encode(make(case,old,tier)[0])
    assert report["Far"]["triangles"]<report["Lite"]["triangles"]<report["Near"]["triangles"]
    assert case==old
    print(bid,{t:(report[t]["triangles"],report[t]["section_openings"],report[t]["aperture_area_m2"]) for t in TIERS})
