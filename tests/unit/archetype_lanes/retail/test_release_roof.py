"""CPU candidate: roof assembly support, unchanged P03 shell/openings/Far."""
from pathlib import Path
import json
from copy import deepcopy
import pytest
from pcg.archetype_lanes.retail.occupied_bridge import APPROVED,TIERS,encode,readback
from pcg.archetype_lanes.retail.occupied_aperture_first import make as p03,CAP
from pcg.archetype_lanes.retail.release_roof import make
from pcg.archetype_lanes.retail.release import generate

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("bid",APPROVED)
def test_roof_composition(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    old=deepcopy(row);counts={}
    for tier in TIERS:
        prior,v0,n0,a0=p03(row,old,tier)
        recipe,vol,n,audit=make(row,old,tier)
        assert recipe["plan"]["architecture"]==prior["plan"]["architecture"]
        assert [p for p in recipe["plan"]["parts"] if p["kind"]=="shell"]==[p for p in prior["plan"]["parts"] if p["kind"]=="shell"]
        assert vol==v0 and n<=CAP[tier]
        assert audit["accessory_top_m"]<=row["top_m"]+1.115
        assert audit["occupied_top_m"]==row["top_m"]
        assert audit["section_openings"]==a0["section_openings"]
        assert [d for d in audit["details"] if d["role"]=="canopy" or d["support"]=="ground+podium_wall+canopy"]==[d for d in a0["details"] if d["role"]=="canopy" or d["support"]=="ground+podium_wall+canopy"]
        blob=encode(recipe)
        assert readback(blob,recipe,vol,n)["manifold"]
        assert blob==encode(make(row,old,tier)[0])
        if tier=="Far":assert recipe==prior and blob==encode(prior)
        if tier=="Near":
            assert n>n0
            assert any(d["id"].endswith(":body") for d in audit["details"])
            assert any(d["id"].endswith(":cap") for d in audit["details"])
        if tier=="Lite":assert n<n0
        counts[tier]=n
    assert counts["Far"]<counts["Lite"]<counts["Near"]
    assert row==old
    result,reason=generate(row,old,roof_refinement=True)
    assert reason is None and [result[t]["report"]["triangles"] for t in TIERS]==[counts[t] for t in TIERS]
    assert generate(row,old,roof_refinement=True)==(result,None)
    print(bid,counts)
