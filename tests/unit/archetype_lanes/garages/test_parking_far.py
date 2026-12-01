"""Synthetic open Far budget and structural continuity tests."""
import unittest
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages.parking_far import open_far
from pcg.archetype_lanes.garages.parking import mesh

class OpenParkingFarTests(unittest.TestCase):
    def test_typical(self):
        f=Footprint("synthetic:open-parking",[(0,0),(35,0),(35,21),(0,21)])
        levels=(0,3.2,6.4,9.6,12.8)
        solids,report=open_far(f,levels,access=True)
        self.assertLessEqual(report["triangles"],300)
        self.assertEqual(report["edge_coverage"],4)
        self.assertFalse(report["closed_proxy"])
        self.assertEqual(len([s for s in solids if s.role in ("deck","roof")]),5)
        self.assertTrue(all(f.polygon().covers(s.xy) for s in solids))
        self.assertFalse(any(s.role=="far_envelope" for s in solids))
        self.assertTrue(all(s.xy.area<f.polygon().area*.2 for s in solids if s.role=="column"))
        self.assertEqual(mesh(solids),mesh(open_far(f,levels,access=True)[0]))
        groups={}
        for s in solids:
            if s.role=="column":groups.setdefault(s.xy.wkb,[]).append(s)
        self.assertTrue(groups)
        self.assertTrue(all(len(v)==4 for v in groups.values()))
    def test_party_and_budget(self):
        f=Footprint("synthetic:party-parking",[(0,0),(21,0),(21,14),(0,14)])
        solids,report=open_far(f,(0,3.2,6.4),((0,0),),access=True)
        self.assertLessEqual(report["triangles"],300)
        self.assertEqual(report["edge_coverage"],3)
        self.assertEqual(len([s for s in solids if s.role=="wall"]),2)
        with self.assertRaises(ValueError):
            open_far(f,(0,3.2,6.4),((0,0),),cap=12)
    def test_open_top_preserves_barrier(self):
        f=Footprint("synthetic:open-roof",[(0,0),(21,0),(21,14),(0,14)])
        solids,report=open_far(f,(0,3.2,6.4,7.45),roof="open_top")
        self.assertEqual(max(s.high for s in solids),7.45)
        self.assertFalse(any(s.role=="roof" for s in solids))
        self.assertTrue(any(s.role=="parapet" and s.high==7.45 for s in solids))
        self.assertLessEqual(report["triangles"],300)

if __name__=="__main__":
    unittest.main()
