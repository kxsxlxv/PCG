"""Synthetic census gate regression; no claim of real geographic coverage."""
import hashlib
import json
from pathlib import Path
import pytest

def test_inventory_source_and_reasoned_fallback(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4]/"lab"))
    from stage35.archetype_lanes.retail import release_inventory as inv
    def feature(i,tags):
        x=39.9+.002*i;y=43.4
        return dict(type="Feature",id=f"test:inventory:{i}",properties=tags,
            geometry=dict(type="Polygon",coordinates=[[(x,y),(x+.0001,y),(x+.0001,y+.0001),(x,y+.0001),(x,y)]]))
    rows=[feature(0,{"building":"retail","building:part":"yes"}),
          feature(1,{"building":"retail","roof:shape":"unsupported-test"}),
          feature(2,{"building":"retail","building:levels":"1"}),
          feature(3,{"building":"house"})]
    raw=json.dumps(dict(type="FeatureCollection",features=rows)).encode()
    with pytest.raises(ValueError,match="Frozen source"):inv.inventory(raw,{})
    monkeypatch.setattr(inv,"SOURCE_SHA",hashlib.sha256(raw).hexdigest())
    report=inv.inventory(raw,{},finish_refinement=True)
    assert report["raw_ids"]==4 and len(report["cases"])==3
    assert report["counts"]["observed_part"]==1
    assert report["counts"]["unsupported_observed_roof"]==1
    assert all(not x["eligible"] and x["reason"] for x in report["cases"])
    assert report==inv.inventory(raw,{},finish_refinement=True)
