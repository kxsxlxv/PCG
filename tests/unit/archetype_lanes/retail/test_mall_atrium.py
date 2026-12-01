"""Actual multi-storey mall entrance aperture composition (A06 optics unchanged)."""
import json
from pathlib import Path
import pytest
from pcg import adler
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design
ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text())

def test_real_large_mall_atrium():
    row=next(r for r in ROWS if r["building_id"]=="osm:way:98468697")
    fp=Footprint(row["building_id"],**row["footprint"])
    a=adler.BY_ID[design.M]
    p,front,_=design.plan(fp,a,row["floors"],row["eave_m"],tuple(map(tuple,row["party_edges"])),row["seed"])
    fid=f"{fp.building_id}:facade:{front[0]}:{front[1]}"
    f=next(fc for fc in p.facades if fc.id==fid)
    upper=[o for o in f.openings if o.floor>0]
    assert len(upper)>=4 and {o.floor for o in upper}==set(range(1,row["floors"]))
    assert all(o.role=="window" for o in upper)
    # Upper floor openings remain only on entrance facade, no service wall rows.
    assert not any(o.floor>0 for fc in p.facades if fc.id!=fid for o in fc.openings)
    mods=design.attachments(fp,p,front,a,row["seed"],row["roof"],row["eave_m"],row["observed_height"])
    assert any(m["kind"]=="retail_atrium_pier" for m in mods)
    assert not any(m["kind"]=="retail_entry_screen" for m in mods)
    assert len(upper)==sum(o.floor>0 for fc in p.facades for o in fc.openings)
