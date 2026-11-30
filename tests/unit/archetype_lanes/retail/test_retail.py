"""Synthetic geometry unit cases only; no claimed OSM/native acceptance."""
import json
import unittest
from dataclasses import asdict
from shapely.geometry import Polygon
from pcg import adler
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design

class RetailTest(unittest.TestCase):
    def setUp(self):
        self.f=Footprint("synthetic:retail:L",[(0,0),(48,0),(48,20),(25,20),(25,32),(0,32)],
                         [[(5,8),(5,13),(10,13),(10,8)]])
    def test_select_deterministic_and_levels(self):
        for floors in range(1,11):
            a=design.select(self.f,{"building":"mall"},42,floors)
            self.assertEqual(a,design.select(self.f,{"building":"mall"},42,floors))
            self.assertLessEqual(a.levels[0],floors)
            self.assertGreaterEqual(a.levels[1],floors)
        self.assertIsNone(design.select(self.f,{},42,11))
    def test_all_subtypes(self):
        for key in design.IDS:
            with self.subTest(key=key):
                a=adler.BY_ID[key]
                party=((0,1),(1,0))
                plan,front,_=design.plan(self.f,a,2,9.,party,9)
                self.assertEqual(plan.digest(),design.plan(self.f,a,2,9.,party,9)[0].digest())
                self.assertEqual(plan.footprint_digest,self.f.digest())
                self.assertEqual(plan.floor_levels,(0.,4.5,9.))
                self.assertTrue(any(o.role=="door" for fc in plan.facades for o in fc.openings))
                self.assertTrue(all(not fc.openings for fc in plan.facades if fc.party or fc.courtyard))
                for fc in plan.facades:
                    for o in fc.openings:
                        self.assertGreaterEqual(o.u,0)
                        self.assertLessEqual(o.u+o.width,fc.length)
                        self.assertGreaterEqual(o.z,o.floor*4.5)
                        self.assertLessEqual(o.z+o.height,(o.floor+1)*4.5)
                for observed in (False,True):
                    mods=design.attachments(self.f,plan,front,a,9,"flat",9.,observed)
                    self.assertEqual(mods,design.attachments(self.f,plan,front,a,9,"flat",9.,observed))
                    self.assertEqual(len(mods),len({m["id"] for m in mods}))
                    self.assertTrue(mods)
                    self.assertTrue(all(m["Z"]<=9. for m in mods) if observed else True)
                    fs={fc.id:fc for fc in plan.facades}
                    for m in mods:
                        if "corners" in m:
                            self.assertTrue(self.f.polygon().covers(Polygon(m["corners"])))
                        else:
                            fc=fs[m["facade"]]
                            self.assertFalse(fc.party or fc.courtyard)
                            q=Polygon([fc.point(x,0,-v)[:2] for x,v in
                                ((m["u"],0),(m["U"],0),(m["U"],m["d1"]),(m["u"],m["d1"]))])
                            self.assertLessEqual(q.intersection(self.f.polygon()).area,1e-6)
                            self.assertFalse(any(m["u"]<o.u+o.width and m["U"]>o.u and
                                m["z"]<o.z+o.height and m["Z"]>o.z for o in fc.openings))
    def test_all_party(self):
        a=adler.BY_ID[design.M]
        party=tuple((0,i) for i in range(len(self.f.exterior)))
        p,front,_=design.plan(self.f,a,2,9.,party,1)
        self.assertIsNone(front)
        self.assertTrue(all(not fc.openings for fc in p.facades))
        self.assertEqual(design.attachments(self.f,p,front,a,1,"flat",9.,True),[])

if __name__=="__main__":
    unittest.main()
