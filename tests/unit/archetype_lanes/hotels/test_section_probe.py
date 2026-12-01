"""Proposed occupied-section authoring data, unactivated and no native claim."""
import json
from pathlib import Path
import math
import numpy as np
import pytest
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg.archetype_lanes.hotels.massing_probe import mesh

ROOT=Path(__file__).resolve().parents[4]
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))
PROBES=[s for s in CASES if s["archetype"] in ("terraced_aparthotel","panoramic_hotel","resort_room_wing") and s["floors"]>=4]

@pytest.mark.parametrize("spec",PROBES,ids=lambda s:s["building_id"])
def test_section_plan(spec):
    m=mesh(spec)
    assert m and mesh(spec)==m
    lo,hi=m["sections"]
    assert lo["floors"][0]==0 and lo["floors"][1]==hi["floors"][0]
    assert hi["floors"][1]==spec["floors"] and hi["z"][1]==spec["top_m"]
    assert lo["z"][1]==hi["z"][0]
    assert lo["floors"][1]==(spec["floors"]-2 if spec["archetype"]=="terraced_aparthotel" else 2)
    a,b=Polygon(lo["polygon"]),Polygon(hi["polygon"])
    assert a.buffer(5e-7).covers(b)
    roof=[Polygon(r["exterior"],r["holes"]) for r in m["roof_regions"]]
    assert abs(sum(g.area for g in roof)-unary_union(roof).area)<1e-5
    assert a.symmetric_difference(unary_union(roof)).area<1e-5
    v=np.asarray(m["vertices"]);tri=np.asarray([v[list(t)] for _,t in m["triangles"]])
    assert len(tri)<=300
    assert np.min(np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1))>2e-6
    volume=np.sum(np.einsum("ij,ij->i",tri[:,0],np.cross(tri[:,1],tri[:,2])))/6
    assert math.isclose(volume,a.area*lo["z"][1]+b.area*(hi["z"][1]-hi["z"][0]),rel_tol=1e-9)
    walls=m["section_walls"]
    assert len({w["id"] for w in walls})==len(walls)
    assert sorted(i for w in walls for i in w["triangle_indices"])==[i for i,(r,t) in enumerate(m["triangles"]) if r=="wall"]
    assert all(w["length"]>0 and abs(math.hypot(*w["outward"])-1)<1e-10 for w in walls)
