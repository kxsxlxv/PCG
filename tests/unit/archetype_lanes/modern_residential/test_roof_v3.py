import unittest
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.roof_v3 import inset,roof_colour,boundary
class RoofV3Test(unittest.TestCase):
    def fixture(self):
        tris=[[[0,0,9],[10,0,9],[10,8,9]],[[0,0,9],[10,8,9],[0,8,9]]]
        part=dict(module="b:roof",role="roof",family="roof",kind="shell",triangles=tris,uv=[[v[:2] for v in t] for t in tris])
        r=dict(plan=dict(id="b",decision=dict(actual_roof="flat"),architecture=dict(floor_levels=[0,3,6,9],facades=[]),parts=[part]),keys=[["b:roof","roof",-1]])
        s=dict(roof="flat",top_m=9,eave_m=9,geo=dict(construction_year=2020))
        return s,r
    def test_patch(self):
        s,r=self.fixture();old=deepcopy(r);new,q=inset(s,r,100)
        self.assertEqual(q["decision"],"candidate",q)
        self.assertEqual(r,old)
        self.assertEqual((new,q),inset(s,r,100))
        self.assertEqual(boundary(r["plan"]["parts"][0]["triangles"]),boundary([t for p in new["plan"]["parts"] for t in p["triangles"]]))
        self.assertAlmostEqual(q["volume_removed_m3"],q["inner_area_m2"]*.32)
        self.assertEqual(inset(s,r,2)[1]["decision"],"budget")
    def test_colour_provenance(self):
        s,r=self.fixture()
        a,q=roof_colour(s,r["plan"]);self.assertEqual(a["source"],"regional_design_prior")
        s["geo"]["observations_osm"]={"roof:colour":"grey"}
        self.assertEqual(roof_colour(s,r["plan"])[0]["source"],"OSM")
        r["plan"]["roof_color_srgb"]={"srgb":[.5]*3}
        self.assertIsNone(roof_colour(s,r["plan"])[0])
    def test_unsafe(self):
        s,r=self.fixture();r["plan"]["architecture"]["facades"]=[dict(openings=[dict(z=7.,height=1.8)])]
        self.assertEqual(inset(s,r,100)[1]["decision"],"top_aperture_clearance")
