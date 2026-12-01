"""Release adapter: native pilot identity, non-whitelisted deterministic inputs and fallback."""
import json
from copy import deepcopy
from pathlib import Path
import pytest
from pcg.archetype_lanes.retail.release import generate
from pcg.archetype_lanes.retail.occupied_bridge import APPROVED,TIERS,encode
from pcg.archetype_lanes.retail.occupied_aperture_first import make
ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("bid",APPROVED)
def test_release_matches_verified_p03(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    old=deepcopy(row)
    variants,reason=generate(row,old)
    assert reason is None
    for tier in TIERS:
        assert variants[tier]["mesh"]==encode(make(row,old,tier)[0])
    assert [variants[t]["report"]["triangles"] for t in TIERS]=={
        APPROVED[0]:[200,188,128],APPROVED[1]:[656,404,200]}[bid]
    assert generate(row,old)==(variants,None) and row==old

@pytest.mark.parametrize("bid",APPROVED)
def test_nonwhitelisted_regression_fixture(bid):
    # Synthetic re-identification of an archived metric contour, not an OSM observation.
    row=deepcopy(next(r for r in ROWS if r["building_id"]==bid))
    row["building_id"]="test:portable:"+bid
    variants,reason=generate(row,deepcopy(row))
    assert reason is None and variants
    for tier in TIERS:
        assert variants[tier]["recipe"]["plan"]["id"]==row["building_id"]
        assert all(k[0].startswith(row["building_id"]+":") for k in variants[tier]["recipe"]["keys"])
    assert generate(row,deepcopy(row))==(variants,None)

def test_actual_archived_scope():
    for row in ROWS:
        result,reason=generate(row,deepcopy(row))
        if row["building_id"] in APPROVED:assert result and reason is None
        else:assert result is None and reason

@pytest.mark.parametrize("patch,reason",[
    ({"party_edges":[[0,0]]},"party_wall"),({"roof":"hip"},"nonflat_roof"),
    ({"floors":1},"insufficient_floors"),({"use":"house"},"not_retail"),
    ({"archetype":"covered_shopping_gallery"},"unsupported_occupied_subtype")])
def test_fallback(patch,reason):
    row=deepcopy(next(r for r in ROWS if r["building_id"]==APPROVED[0]))
    row.update(patch)
    assert generate(row,deepcopy(row))==(None,reason)

def test_frozen_mismatch():
    row=deepcopy(next(r for r in ROWS if r["building_id"]==APPROVED[0]))
    frozen=deepcopy(row);row["footprint"]["exterior"][0][0]+=.01
    result,reason=generate(row,frozen)
    assert result is None and "footprint" in reason.lower()
