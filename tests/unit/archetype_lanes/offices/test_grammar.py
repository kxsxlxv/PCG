"""Synthetic contract tests only; real GIS/native acceptance is separate."""
import unittest
from pcg.footprint import Footprint
from pcg.archetype_lanes.offices import grammar as g

class OfficeGrammar(unittest.TestCase):
    def setUp(self):
        self.f=Footprint("synthetic:office",[(0,0),(28,0),(28,16),(15,16),(15,12),(0,12)])
    def test_classification(self):
        for tags in ({"building":"office"},{"building":"commercial","office":"company"}):
            self.assertEqual(g.classify(tags),"office")
        for tags in ({"office":"company"},{"building":"commercial"},{"building":"house","office":"company"},
                     {"building":"office","building:part":"yes"},{"building":"office","tourism":"hotel"},
                     {"building":"commercial","office":"no"}):
            self.assertIsNone(g.classify(tags))
    def test_selection(self):
        self.assertEqual(g.select("x",4,10),g.select("x",4,10))
        self.assertIsNone(g.select("x",4,10,year=1900,override="glass_grid"))
        self.assertIsNone(g.select("x",4,20,"hip"))
    def test_layout_and_modules(self):
        for a in g.OFFICES:
            levels=max(a.levels[0],min(6,a.levels[1]))
            h=levels*3.6
            layout,front,overrides=g.plan(self.f,a,levels,h,[(0,0)],17)
            same,_,_=g.plan(self.f,a,levels,h,[(0,0)],17)
            self.assertEqual(layout.digest(),same.digest())
            self.assertEqual(layout.footprint_digest,self.f.digest())
            self.assertAlmostEqual(layout.floor_levels[-1],h,delta=1e-6)
            self.assertTrue(any(f.openings for f in layout.facades))
            for f in layout.facades:
                if f.party:self.assertFalse(f.openings)
                for o in f.openings:
                    self.assertIn(o.role,("door","window"))
                    self.assertGreaterEqual(o.u,0)
                    self.assertLessEqual(o.u+o.width,f.length+1e-8)
                    self.assertLessEqual(o.z+o.height,layout.floor_levels[o.floor+1]+1e-8)
            m=g.attachments(self.f,layout,front,a,17,a.roof,h,True)
            self.assertEqual(m,g.attachments(self.f,layout,front,a,17,a.roof,h,True))
            for x in m:
                self.assertLessEqual(x["Z"],h)
                self.assertNotEqual(x["facade"],self.f.building_id+":facade:0:0")
                self.assertNotIn(x["kind"],("balcony","gallery","stagger"))
    def test_short_facets_and_hole(self):
        f=Footprint("synthetic:facets",[(0,0),(8,0),(9,1),(9,8),(0,8)], [[(2,2),(2,5),(5,5),(5,2)]])
        a=g.BY_ID["glass_grid"]
        layout,_,overrides=g.plan(f,a,5,18,[],1)
        self.assertTrue(overrides)
        self.assertTrue(any(x.courtyard for x in layout.facades))
        self.assertEqual(layout.footprint_digest,f.digest())
    def test_low_pitch(self):
        for a in g.OFFICES:
            n=a.levels[0]
            layout,_,_=g.plan(self.f,a,n,n*1.8,[],1)
            self.assertTrue(any(f.openings for f in layout.facades))

if __name__=="__main__":
    unittest.main()
