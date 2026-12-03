"""Final physical fascia: canonical roles, exact apertures, supports and budget."""
from pathlib import Path
import json
from copy import deepcopy
import pytest
from shapely.geometry import Polygon
from pcg.archetype_lanes.retail.occupied_bridge import APPROVED,TIERS,encode,readback
from pcg.archetype_lanes.retail.occupied_aperture_first import make as p03,CAP
from pcg.archetype_lanes.retail.release_finish import make
from pcg.archetype_lanes.retail.release import generate

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("bid",APPROVED)
def test_final_finish(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    old=deepcopy(row);counts={}
    for tier in TIERS:
        prior,v0,n0,a0=p03(row,old,tier)
        recipe,vol,n,audit=make(row,old,tier)
        assert recipe["plan"]["architecture"]==prior["plan"]["architecture"]
        assert [p for p in recipe["plan"]["parts"] if p["kind"]=="shell"]==[p for p in prior["plan"]["parts"] if p["kind"]=="shell"]
        assert vol==v0 and n<=CAP[tier]
        assert audit["accessory_top_m"]<=row["top_m"]+1.115
        assert audit["section_openings"]==a0["section_openings"]
        assert [d for d in audit["details"] if d["role"]=="canopy" or d["support"]=="ground+podium_wall+canopy"]==[d for d in a0["details"] if d["role"]=="canopy" or d["support"]=="ground+podium_wall+canopy"]
        fs={f["id"]:f for f in recipe["plan"]["architecture"]["facades"]}
        belts=[d for d in audit["details"] if d["role"]=="belt"]
        assert len(belts)>=2 and len({d["section"] for d in belts})==2
        for d in belts:
            f=fs[d["facade"]]
            assert d["family"]=="painted_trim" and d["support"]==f["id"]+":continuous_wall_anchor"
            assert all(d["Z"]<=o["z"]-.025 or d["z"]>=o["z"]+o["height"]+.025 for o in f["openings"])
            q=Polygon(d["footprint"],d["holes"])
            for other in audit["details"]:
                if other["id"]!=d["id"] and d["z"]<other["Z"]-1e-7 and d["Z"]>other["z"]+1e-7:
                    assert q.intersection(Polygon(other["footprint"],other["holes"])).area<1e-7
        blob=encode(recipe)
        assert readback(blob,recipe,vol,n)["manifold"]
        assert blob==encode(make(row,old,tier)[0])
        if tier=="Far":
            assert n<=260
            assert [p for p in recipe["plan"]["parts"] if p["role"]!="belt"]==prior["plan"]["parts"]
        if tier=="Lite":assert n<n0
        counts[tier]=n
    assert counts["Far"]<counts["Lite"]<counts["Near"]
    result,reason=generate(row,old,finish_refinement=True)
    assert reason is None and [result[t]["report"]["triangles"] for t in TIERS]==[counts[t] for t in TIERS]
    assert generate(row,old,finish_refinement=True)==(result,None) and row==old
    print(bid,counts)
