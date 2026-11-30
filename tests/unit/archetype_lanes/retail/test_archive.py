"""Adapter export regression on the eight Stage37 real OSM outlines."""
from copy import deepcopy
import json
import math
from pathlib import Path
import pytest
from pcg._grammar_bays import window_offsets
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design, integration
from stage35.adler_plan import export_adler
from stage35.archetype_lanes.retail.audit import audit

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))
assert len(ROWS)==8 and len({row["building_id"] for row in ROWS})==8

@pytest.mark.parametrize("row",ROWS,ids=[r["building_id"] for r in ROWS])
def test_archive_adapter(row):
    saved=deepcopy(row)
    report=audit(row)
    base=export_adler(row,lambda *_:(None,"unused"))
    spec=dict(row,archetype_lane="retail")
    pilot=export_adler(spec,lambda *_:(None,"unused"))
    assert pilot==export_adler(spec,lambda *_:(None,"unused"))
    assert row==saved
    for field in ("shell","geo","footprint","floor_levels","floors","top_m","eave_m","roof_actual","party_edges"):
        assert pilot[field]==base[field],field
    assert all(m["kind"] in integration.ROLES.values() and m["material"]!="guard" for m in pilot["modules"])
    assert all(":retail:" in m["id"] for m in pilot["modules"])
    n=sum(len(s["verts"])-2 for s in pilot["shell"]["surfaces"])
    counts=dict(near=n+sum(m["tris"] for m in pilot["modules"]),
                lite=n+sum(m["tris"] for m in pilot["lite_modules"]),far=n)
    assert counts==report["triangle_estimate"]
    assert 0<counts["far"]<=300 and counts["far"]<=counts["lite"]<=733 and counts["lite"]<=counts["near"]<=2200
    for tier in ("facades","lite_facades","far_facades"):
        for face in pilot[tier]:
            assert not (face["party"] or face["courtyard"]) or not face["openings"]
            local=face.get("profile",pilot["profile"])
            cc=window_offsets(face["length"],local["window_width"],local["spacing"],local["margin"])
            used=set()
            for opening in face["openings"]:
                if opening["role"]=="door":continue
                matches=[i for i,c in enumerate(cc) if abs(c-opening["u"]-opening["width"]*.5)<1e-6]
                assert len(matches)==1
                cell=(opening["floor"],matches[0])
                assert cell not in used
                used.add(cell)
                assert opening["width"]+.05<local["spacing"]+1e-6
    f=Footprint(row["building_id"],**row["footprint"])
    a=design.select(f,row["geo"]["observations_osm"],row["seed"],row["floors"],roof=row["roof"])
    assert a==design.select(f,row["geo"]["observations_osm"],row["seed"],row["floors"],roof=row["roof"])
    assert a.use=="retail" and a.levels[0]<=row["floors"]<=a.levels[1]
