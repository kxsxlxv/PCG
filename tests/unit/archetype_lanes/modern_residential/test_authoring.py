import unittest

from shapely.geometry import Polygon
from pcg.adler import BY_ID
from pcg.footprint import Footprint
from pcg.material_grammar import assignment_at,digest
from pcg.archetype_lanes.modern_residential import grammar
from pcg.archetype_lanes.modern_residential.finish_design import author
from pcg.archetype_lanes.modern_residential.occupied_research import propose,compile_research_shell


class AuthoringTest(unittest.TestCase):
    def setUp(self):
        self.f=Footprint("a01-reference",( (0,0),(60,0),(60,24),(0,24) ))

    def test_opaque_authoring_all_profiles(self):
        for aid in grammar.PROFILES:
            with self.subTest(aid=aid):
                x,_,_=grammar.plan(self.f,BY_ID[aid],12,36.,{(0,1)},42)
                a=author(x,aid,42,2024)
                self.assertEqual(digest(a),digest(author(x,aid,42,2024)))
                self.assertEqual(a["footprint_digest"],self.f.digest())
                self.assertGreater(author(x,aid,42,2005)["styles"]["body"]["condition"],
                                   a["styles"]["body"]["condition"])
                self.assertEqual(a["styles"]["roof"]["family"],"membrane")
                self.assertNotEqual(a["styles"]["base"]["linear_rgb"],a["styles"]["body"]["linear_rgb"])
                for f in x.facades:
                    row=a["facades"][f.id]
                    if f.party:
                        self.assertEqual(row["zones"],[])
                        self.assertEqual(row["default"]["window_system"],"none")
                    else:
                        self.assertEqual(assignment_at(a,f.id,f.length/2,.1)["finish"],"base")
                        self.assertTrue(row["zones"])
                self.assertNotIn("tier",a)

    def test_segmented_macro_color_field(self):
        points=tuple((x,0) for x in range(0,40,4))+tuple((40,y) for y in range(0,20,4))+tuple((x,20) for x in range(40,0,-4))+tuple((0,y) for y in range(20,0,-4))
        fp=Footprint("segmented",points)
        x,_,_=grammar.plan(fp,BY_ID["industrial_grid"],12,36.,set(),42)
        a=author(x,"industrial_grid",42,2024)
        finishes={f["default"]["finish"] for f in a["facades"].values()}
        self.assertEqual(finishes,{"body","accent"})
        self.assertEqual(a,author(x,"industrial_grid",42,2024))

    def test_occupied_nested_support(self):
        for aid in ("stacked_frame","horizontal_terraces","sectional_entrances"):
            p=propose(self.f,aid,12,36.)
            self.assertIsNotNone(p)
            self.assertEqual(p,propose(self.f,aid,12,36.))
            self.assertEqual(p["max_top"],36.)
            rows=p["sections"]
            self.assertEqual(rows[0]["exterior"],[list(x) for x in self.f.exterior])
            self.assertEqual(rows[0]["floor_start"],0)
            self.assertEqual(rows[-1]["floor_end"],12)
            self.assertEqual(rows[-1]["z1"],36.)
            for lo,hi in zip(rows,rows[1:]):
                a,b=Polygon(lo["exterior"]),Polygon(hi["exterior"])
                self.assertTrue(a.covers(b))
                self.assertLess(b.area,a.area)
                self.assertEqual(lo["floor_end"],hi["floor_start"])
                self.assertEqual(lo["z1"],hi["z0"])

    def test_closed_occupied_shell(self):
        for aid in ("stacked_frame","horizontal_terraces","sectional_entrances"):
            p=propose(self.f,aid,12,36.)
            mesh=compile_research_shell(p)
            self.assertIsNotNone(mesh,aid)
            self.assertEqual(mesh,compile_research_shell(p))
            self.assertAlmostEqual(mesh["volume_m3"],mesh["expected_volume_m3"],places=5)
            self.assertGreater(mesh["terrace_area_m2"],0.)
            self.assertLessEqual(mesh["triangle_count"],300)
            self.assertEqual(max(v[2] for v in mesh["vertices"]),36.)
            self.assertEqual(set(mesh["roles"]),{"wall","base","terrace","roof"})
            self.assertGreater(mesh["triangle_count"],12)
        self.assertIsNone(compile_research_shell(None))

    def test_occupied_abstention(self):
        self.assertIsNone(propose(self.f,"stacked_frame",12,36.,party=[(0,1)]))
        self.assertIsNone(propose(self.f,"stacked_frame",12,36.,observations={"building:part":"yes"}))
        self.assertIsNone(propose(self.f,"stacked_frame",12,36.,observations={"roof:shape":"hip"}))
        self.assertIsNone(propose(self.f,"industrial_grid",12,36.))
        f=Footprint("narrow",((0,0),(60,0),(60,5),(0,5)))
        self.assertIsNone(propose(f,"horizontal_terraces",12,36.))


if __name__=="__main__":
    unittest.main()
