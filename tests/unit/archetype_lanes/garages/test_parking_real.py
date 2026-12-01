"""Regression on the real parking outline from V4 source-hashed survey."""
import unittest
from shapely.geometry import Polygon, Point
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages.parking import Solid,structure,mesh,containment_audit,entry_bay
from pcg.archetype_lanes.garages.parking_far import open_far

# Exact coordinates from evidence/archetypes-garages-46534294295-1/evidence/parking-survey.json.
RING=[(-18.984375227126293,3.3777916999533772),(-13.424708308535628,-12.866322462446988),
(-12.12028319365345,-16.695040998980403),(-9.935521119390614,-15.96014772169292),
(-2.438046744442545,-13.434085724875331),(0.9267881426494569,-7.432528198696673),
(14.42221400164999,-2.8855884363874793),(20.323453805875033,-0.8991035558283329),
(15.021124942228198,14.74803149420768)]
class RealParkingTests(unittest.TestCase):
    def test_real_oblique_containment(self):
        f=Footprint("osm:way:1010954712",RING)
        self.assertEqual(f.digest(),"e74c544af3645102efb3de085235b5635f5077ae06f6fbf4a2ad6db6512fdebe")
        for mode in ("open","closed"):
            for tier in ("Near","Lite"):
                solids=structure(f,(0,3.2,6.4,9.600000000000001),envelope=mode,tier=tier,access=mode=="open")
                result=containment_audit(f.polygon(),solids)
                self.assertLess(result["outside_area_m2"],1e-7)
                self.assertTrue(len(mesh(solids))>0)
    def test_actual_open_far_and_ground_access(self):
        f=Footprint("osm:way:1010954712",RING)
        levels=(0,3.2,6.4,9.600000000000001)
        entry=entry_bay(f)
        i=entry["edge"][1];a,b=f.exterior[i],f.exterior[(i+1)%len(f.exterior)]
        import math
        u=(entry["u"]+entry["U"])*.5/math.dist(a,b)
        mid=Point(a[0]+u*(b[0]-a[0]),a[1]+u*(b[1]-a[1]))
        caps={"Near":6000,"Lite":3600,"Far":300}
        counts={}
        for tier,cap in caps.items():
            if tier=="Far":
                solids,report=open_far(f,levels,access=True)
                self.assertEqual(report["edge_coverage"],9)
                self.assertFalse(report["closed_proxy"])
            else:
                solids=structure(f,levels,envelope="open",tier=tier,access=True)
            containment_audit(f.polygon(),solids)
            counts[tier]=len(mesh(solids))
            self.assertLessEqual(counts[tier],cap)
            self.assertEqual(min(s.low for s in solids),0.)
            self.assertEqual(max(s.high for s in solids),levels[-1])
            decks=[s for s in solids if s.role in ("deck","roof")]
            self.assertEqual(len(decks),4)
            self.assertTrue(all(s.xy.equals(f.polygon()) for s in decks))
            self.assertFalse(any(s.role=="far_envelope" for s in solids))
            self.assertFalse(any(s.xy.covers(mid) and s.low<.5<s.high for s in solids))
            groups={}
            for s in solids:
                if s.role=="column":groups.setdefault(s.xy.wkb,[]).append(s)
            self.assertTrue(groups)
            self.assertTrue(all(len(v)==3 for v in groups.values()))
        print("A05_REAL_OPEN_PARKING",counts,"entry",entry)
    def test_real_overhang_rejected(self):
        f=Polygon([(0,0),(10,0),(10,10),(0,10)])
        s=Solid("column",Polygon([(9.99,0),(10.01,0),(10.01,1),(9.99,1)]),0,1)
        with self.assertRaises(ValueError):containment_audit(f,[s])

if __name__=="__main__":
    unittest.main()
