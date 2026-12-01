"""Reusable occupied-section research fixtures; never activate shared exporter."""
import json
from pathlib import Path
import math
import pytest
from shapely.geometry import Polygon, MultiPolygon, box
from shapely.ops import unary_union
from pcg.archetype_lanes.retail.section_mapping import section_mapping, roof_polygons

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))
IDS=("osm:way:53276192","osm:way:98468697")

def decode(records):
    return unary_union([Polygon(p["exterior"],p["holes"]) for p in records])

@pytest.mark.parametrize("bid",IDS)
def test_exact_section_contract(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    plan=section_mapping(row)
    assert plan["schema"]=="a03.occupied-section-research.v2"
    assert not plan["native_activation"] and "inferred" in plan["source"]
    assert plan==section_mapping(row)
    low,high=plan["sections"]
    original=Polygon(row["footprint"]["exterior"],row["footprint"]["holes"])
    base=Polygon(low["rings"][0],low["rings"][1:])
    upper=Polygon(high["rings"][0],high["rings"][1:])
    assert original.symmetric_difference(base).area<1e-6
    assert base.covers(upper) and high["support"]==low["id"]
    assert low["floor_interval"]==[0,high["floor_interval"][0]]
    assert high["floor_interval"][1]==row["floors"]
    roofs=plan["roof_faces"]
    assert len({r["id"] for r in roofs})==2
    podium,top=[decode(r["polygons"]) for r in roofs]
    assert podium.symmetric_difference(base.difference(upper)).area<1e-6
    assert top.symmetric_difference(upper).area<1e-6
    assert podium.intersection(top).area<1e-8
    assert podium.union(top).symmetric_difference(base).area<1e-6
    assert [r["z"] for r in roofs]==[low["Z"],high["Z"]]
    for section,poly in ((low,base),(high,upper)):
        for f in section["facades"]:
            a,b=f["start"],f["end"]
            nx,ny=f["outward"]
            assert math.hypot(nx,ny)==pytest.approx(1)
            assert (b[0]-a[0])*nx+(b[1]-a[1])*ny==pytest.approx(0,abs=1e-8)
            assert f["length"]==pytest.approx(math.dist(a,b))
            assert f["local_to_global_z"]==section["z"]
            assert f["global_floor_interval"]==section["floor_interval"]
            assert f["id"]==f'{section["id"]}:facade:{f["ring"]}:{f["edge"]}'

def test_polygon_serialization_courtyard_and_disconnected_partitions():
    base=Polygon([(0,0),(40,0),(40,40),(0,40)],holes=[[(14,14),(26,14),(26,26),(14,26)]])
    upper=base.buffer(-3,join_style=2)
    roof=base.difference(upper)
    assert roof.geom_type=="MultiPolygon"
    records=roof_polygons(roof)
    assert len(records)==2 and sum(len(r["holes"]) for r in records)==2
    assert decode(records).symmetric_difference(roof).area<1e-8
    reverse=MultiPolygon(list(reversed(list(roof.geoms))))
    assert records==roof_polygons(reverse)
    for record in records:
        poly=Polygon(record["exterior"],record["holes"])
        assert poly.exterior.is_ccw and all(not h.is_ccw for h in poly.interiors)

@pytest.mark.parametrize("shape",[Polygon(),Polygon([(0,0),(2,2),(0,2),(2,0)]),box(0,0,1,1).boundary])
def test_bad_partition_rejected(shape):
    with pytest.raises(ValueError,match="Invalid exposed roof"):
        roof_polygons(shape)

@pytest.mark.parametrize("patch",[{"party_edges":[[0,0]]},{"roof":"hip"},{"floors":1},
    {"geo":{"observations_osm":{"building:part":"yes"}}},{"eave_m":0}])
def test_unsupported_sections_rejected(patch):
    row=next(r for r in ROWS if r["building_id"]==IDS[0])
    assert section_mapping(dict(row,**patch)) is None
