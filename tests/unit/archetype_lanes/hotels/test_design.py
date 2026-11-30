"""A02 grammar contract tests; synthetic cases are not OSM evidence."""
from dataclasses import asdict
import math

import pytest
from shapely.geometry import Polygon

from pcg import adler
from pcg.footprint import Footprint
from pcg.archetype_lanes.hotels import design


@pytest.mark.parametrize("name", sorted(design.RULES))
def test_hotel_layout_and_modules(name):
    f = Footprint("synthetic:a02:"+name, [(0,0),(32,0),(32,16),(0,16)])
    archetype = adler.BY_ID[name]
    party = ((0,1),)
    layout, front, overrides = design.plan(f,archetype,4,12.4,party,71)
    a = design.attachments(f,layout,front,archetype,71,"flat",12.4,True)
    again = design.plan(f,archetype,4,12.4,party,71)
    assert layout.digest()==again[0].digest()
    assert a==design.attachments(f,again[0],again[1],archetype,71,"flat",12.4,True)
    assert layout.footprint_digest==f.digest()
    assert layout.floor_levels[-1]==12.4
    assert a and len({m["id"] for m in a})==len(a)
    for fc in layout.facades:
        if fc.party:
            assert not fc.openings and not any(m["facade"]==fc.id for m in a)
        for o in fc.openings:
            assert 0<o.u and o.u+o.width<fc.length
            assert layout.floor_levels[o.floor]<=o.z
            assert o.z+o.height<layout.floor_levels[o.floor+1]
        for i,o in enumerate(fc.openings):
            for q in fc.openings[:i]:
                assert o.u+o.width<=q.u or q.u+q.width<=o.u or o.z+o.height<=q.z or q.z+q.height<=o.z
    by_id={fc.id:fc for fc in layout.facades}
    occupied=[]
    for m in a:
        fc=by_id[m["facade"]]
        shape=Polygon([fc.point(x,0,-d)[:2] for x,d in
          ((m["u"],m["d0"]),(m["U"],m["d0"]),(m["U"],m["d1"]),(m["u"],m["d1"]))])
        assert shape.intersection(f.polygon()).area<1e-6
        high=m["Z"]+m.get("guard",0)
        assert high<=12.4
        for q,z,Z in occupied:
            assert m["z"]>=Z-1e-7 or high<=z+1e-7 or shape.intersection(q).area<1e-6
        occupied.append((shape,m["z"],high))


def test_obstacle_and_courtyard():
    f=Footprint("synthetic:a02:hole",[(0,0),(30,0),(30,22),(0,22)],
                [[(8,8),(20,8),(20,14),(8,14)]])
    archetype=adler.BY_ID["resort_room_wing"]
    layout,front,_=design.plan(f,archetype,4,12.4,(),1)
    obs=Polygon([(-5,-5),(35,-5),(35,0),(-5,0)])
    modules=design.attachments(f,layout,front,archetype,1,"flat",12.4,True,[obs])
    facades={fc.id:fc for fc in layout.facades}
    for m in modules:
        fc=facades[m["facade"]]
        assert not fc.courtyard
        q=Polygon([fc.point(x,0,-d)[:2] for x,d in
                   ((m["u"],m["d0"]),(m["U"],m["d0"]),(m["U"],m["d1"]),(m["u"],m["d1"]))])
        assert q.intersection(obs).area<1e-6


def test_private_guesthouse_excluded():
    f=Footprint("synthetic:a02:house",[(0,0),(8,0),(8,8),(0,8)])
    with pytest.raises(ValueError):
        design.plan(f,adler.BY_ID["private_guesthouse"],3,9,(),1)


def test_setback_is_unconsumed_and_preserves_envelope():
    spec=dict(archetype="terraced_aparthotel",roof="flat",floors=6,eave_m=18.6,top_m=18.6,
              footprint=dict(exterior=[(0,0),(36,0),(36,24),(0,24)]))
    s=design.setback_candidate(spec)
    assert s["source"]=="inferred_candidate_not_active"
    assert s["lower_floors"]+s["upper_floors"]==6 and s["top_m"]==18.6
    assert Polygon(spec["footprint"]["exterior"]).covers(Polygon(s["upper_ring"]))
    assert design.setback_candidate(dict(spec,party_edges=[(0,1)])) is None
    assert design.setback_candidate(dict(spec,geo={"observations_osm":{"building:part":"yes"}})) is None
