import math
import unittest

from shapely.geometry import Polygon
from pcg.adler import BY_ID
from pcg.footprint import Footprint
from pcg._grammar_bays import window_offsets
from pcg.archetype_lanes.modern_residential import PROFILES, select, plan, attachments, finish_intent
from pcg.archetype_lanes.modern_residential.grammar import OPAQUE_GUARD_PROFILES


class TestModernResidential(unittest.TestCase):
    def setUp(self):
        self.f = Footprint("synthetic-a01", ((0,0),(32,0),(32,14),(0,14)))

    def test_all_ten_profiles_canonical_bounds_and_determinism(self):
        signatures = set()
        for aid in PROFILES:
            with self.subTest(aid=aid):
                a = BY_ID[aid]
                x, front, overrides = plan(self.f,a,12,36.,{(0,1)},42)
                y, _, _ = plan(self.f,a,12,36.,{(0,1)},42)
                self.assertEqual(x.digest(),y.digest())
                self.assertEqual(x.footprint_digest,self.f.digest())
                self.assertEqual(x.floor_levels[-1],36.)
                self.assertEqual(len(x.facades),4)
                signatures.add(tuple((o.width,o.height,o.recess) for f in x.facades for o in f.openings))
                for f in x.facades:
                    self.assertTrue(not f.party or not f.openings)
                    p = overrides.get(f.id,x.profile)
                    cc = window_offsets(f.length,p.window_width,p.spacing,p.margin)
                    for o in f.openings:
                        self.assertGreater(o.width,0)
                        self.assertGreater(o.height,0)
                        self.assertGreaterEqual(o.u,0)
                        self.assertLessEqual(o.u+o.width,f.length+1e-8)
                        self.assertGreaterEqual(o.z,x.floor_levels[o.floor])
                        self.assertLessEqual(o.z+o.height,x.floor_levels[o.floor+1]+1e-8)
                        if o.role=="window":
                            self.assertLess(min(abs(o.u+o.width/2-c) for c in cc),1e-7)
                            self.assertLess(o.width,p.spacing)
                mods=attachments(self.f,x,front,a,42,"flat",36.,True)
                self.assertEqual(mods,attachments(self.f,y,front,a,42,"flat",36.,True))
                self.assertEqual(len({m["id"] for m in mods}),len(mods))
                for m in mods:
                    self.assertLessEqual(m["Z"]+m.get("guard",0),36.+1e-8)
                    fc=next(f for f in x.facades if f.id==m["facade"])
                    self.assertFalse(fc.party)
                    for o in fc.openings:
                        self.assertFalse(min(m["U"],o.u+o.width)>max(m["u"],o.u)+1e-7 and
                                         min(m["Z"],o.z+o.height)>max(m["z"],o.z)+1e-7)
                    shape=Polygon([fc.point(u,0,-d)[:2] for u,d in
                                   ((m["u"],0),(m["U"],0),(m["U"],m["d1"]),(m["u"],m["d1"]))])
                    self.assertLess(shape.intersection(self.f.polygon()).area,1e-6)
                    if m.get("guard"):
                        self.assertEqual(m["open_guard"],aid not in OPAQUE_GUARD_PROFILES)
                        self.assertTrue(any(o.role=="window" and
                            abs(x.floor_levels[o.floor]+.17-m["Z"])<1e-8 and
                            m["u"]+.07<o.u and o.u+o.width<m["U"]-.07 for o in fc.openings))
                rows=finish_intent(self.f,x,a,42,overrides)
                self.assertEqual(rows,finish_intent(self.f,y,a,42,overrides))
                for row in rows:
                    self.assertIn(row["z"],x.floor_levels)
                    self.assertIn(row["Z"],x.floor_levels)
                    fc=next(f for f in x.facades if f.id==row["facade"])
                    self.assertTrue(0<=row["u"]<row["U"]<=fc.length)
                    self.assertTrue(not fc.party or row["priority"]==0)
        self.assertEqual(len(signatures),10)

    def test_concavity_holes_obstacles(self):
        f=Footprint("synthetic-courtyard",((0,0),(32,0),(32,26),(19,26),(19,22),(0,22)),
                    (((5,5),(5,13),(13,13),(13,5)),))
        a=BY_ID["horizontal_terraces"]
        x,front,_=plan(f,a,10,31.,set(),7)
        obstacle=Polygon(((0,-3),(32,-3),(32,0),(0,0)))
        mods=attachments(f,x,front,a,7,"flat",31.,True,[obstacle])
        for m in mods:
            fc=next(face for face in x.facades if face.id==m["facade"])
            if m.get("guard"):
                self.assertFalse(fc.courtyard)
            shape=Polygon([fc.point(u,0,-d)[:2] for u,d in
                           ((m["u"],0),(m["U"],0),(m["U"],m["d1"]),(m["u"],m["d1"]))])
            self.assertLess(shape.intersection(obstacle).area,1e-6)
        self.assertEqual(x.footprint_digest,f.digest())
        self.assertTrue(any(fc.courtyard for fc in x.facades))

    def test_paired_balcony_pattern(self):
        a=BY_ID["staggered_balconies"]
        x,front,_=plan(self.f,a,12,36.,set(),42)
        modules=attachments(self.f,x,front,a,42,"flat",36.,True)
        by_facade={}
        for m in modules:
            if m.get("guard"):
                floor=round(m["z"]/3.)
                by_facade.setdefault(m["facade"],{}).setdefault(floor,set()).add(round(m["u"],5))
        self.assertTrue(by_facade)
        for bands in by_facade.values():
            for i in range(1,11,2):
                self.assertEqual(bands.get(i,set()),bands.get(i+1,set()))

    def test_era_and_scope(self):
        self.assertIsNone(select(self.f,1,9,1980,"flat"))
        self.assertIsNone(select(self.f,1,9,2020,"hip"))
        self.assertEqual(select(self.f,1,9,1995,"flat").id,"transitional_loggia")
        self.assertEqual(select(self.f,7,9,2020,"flat"),select(self.f,7,9,2020,"flat"))
        with self.assertRaises(ValueError):
            plan(self.f,BY_ID["plastered_hip"],2,6.,set(),1)


if __name__=="__main__":
    unittest.main()
