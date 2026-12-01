"""A03 occupied pilot02 actual serialized geometry and scope gates."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from pcg.archetype_lanes.retail.occupied_bridge import APPROVED,TIERS,make_recipe,encode,readback
from pcg.archetype_lanes.retail.occupied_details import make,CAP,cook_details

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("bid",APPROVED)
def test_detail_tiers(bid,tmp_path):
    case=next(r for r in ROWS if r["building_id"]==bid)
    old=deepcopy(case)
    control,vol,shell=make_recipe(case,old,True)
    result=cook_details(case,old,tmp_path/"cook")
    reference=None
    for tier in TIERS:
        recipe,expected,n,audit=make(case,old,tier)
        fs=recipe["plan"]["architecture"]["facades"]
        if reference is None:reference=fs
        assert fs==reference
        assert expected==vol and audit["shell_triangles"]==shell
        assert [p for p in recipe["plan"]["parts"] if p["kind"]=="shell"]==control["plan"]["parts"]
        assert result[tier]["triangles"]==n<=CAP[tier]
        assert audit["roof_union_error_m2"]<1e-6 and audit["nonwalkable"]
        assert audit["accessory_top_m"]<=case["top_m"]+1.115
        assert any(p["role"]=="canopy" for p in audit["details"])
        assert any(p["role"]=="piers" for p in audit["details"])
        assert readback(encode(recipe),recipe,expected,n)["manifold"]
        assert encode(recipe)==encode(make(case,old,tier)[0])
        assert (tmp_path/"cook"/(tier+".pcgm")).read_bytes()==encode(recipe)
    assert result["Far"]["triangles"]<=result["Lite"]["triangles"]<=result["Near"]["triangles"]
    assert case==old
    print(bid,{t:result[t]["triangles"] for t in TIERS},
          {t:[x["role"] for x in result[t]["details"]] for t in TIERS})
