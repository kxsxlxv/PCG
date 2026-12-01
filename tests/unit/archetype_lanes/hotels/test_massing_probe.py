"""Actual frozen OSM terrace section probes; no native acceptance claim."""
import json
from pathlib import Path
import math
import numpy as np
import pytest
from pcg.archetype_lanes.hotels.massing_probe import mesh, candidate

ROOT=Path(__file__).resolve().parents[4]
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))
TERRACES=[s for s in CASES if s["archetype"]=="terraced_aparthotel"]

@pytest.mark.parametrize("spec",TERRACES,ids=[s["building_id"] for s in TERRACES])
def test_closed_occupied_setback(spec):
    assert len(TERRACES)==2
    m=mesh(spec)
    assert m and mesh(spec)==m
    v=np.asarray(m["vertices"])
    t=np.asarray([v[list(ids)] for _,ids in m["triangles"]])
    assert np.isfinite(t).all()
    areas=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)*.5
    assert np.min(areas)>1e-6
    volume=np.sum(np.einsum("ij,ij->i",t[:,0],np.cross(t[:,1],t[:,2])))/6
    expected=m["base_area"]*m["terrace_z"]+m["upper_area"]*(m["top_m"]-m["terrace_z"])
    assert math.isclose(volume,expected,rel_tol=1e-9)
    assert 0<len(t)<=300
    assert math.isclose(v[:,2].max(),spec["top_m"],abs_tol=1e-8)
    assert m["terrace_area"]>200
    assert m["party_edges"]==len(spec["party_edges"])
    assert m["terrace_components"]==(2 if m["party_edges"] else 1)

def test_reject_hip_and_nonhotel():
    assert candidate(dict(TERRACES[0],roof="hip")) is None
    assert candidate(dict(TERRACES[0],archetype="family_inn")) is None
