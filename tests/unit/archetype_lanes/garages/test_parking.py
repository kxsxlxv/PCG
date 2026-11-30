"""Synthetic parking mesh contract checks; not real OSM acceptance."""
import math
import unittest
from shapely.geometry import Polygon
from pcg.archetype_lanes.garages.parking import mesh, structure


class Fixture:
    def __init__(self, exterior, holes=()):
        self.exterior, self.holes = exterior, holes

    def polygon(self):
        return Polygon(self.exterior,self.holes)


class ParkingMeshTests(unittest.TestCase):
    def test_matrix(self):
        fixtures = (
            Fixture(((0,0),(35,0),(35,21),(0,21))),
            Fixture(((0,0),(30,0),(30,12),(12,12),(12,25),(0,25))),
            Fixture(((0,0),(35,0),(35,30),(0,30)),(((10,10),(10,20),(25,20),(25,10)),)),
        )
        for f in fixtures:
            for mode in ("open","closed"):
                for tier in ("Near","Lite","Far"):
                    with self.subTest(f=f.exterior,mode=mode,tier=tier):
                        s=structure(f,(0,3,6,9,12),((0,0),),envelope=mode,tier=tier)
                        t=mesh(s)
                        self.assertEqual(min(x.low for x in s),0)
                        self.assertEqual(max(x.high for x in s),12)
                        self.assertTrue(all(f.polygon().covers(x.xy) for x in s))
                        for i,a in enumerate(s):
                            for b in s[:i]:
                                if min(a.high,b.high)>max(a.low,b.low)+1e-8:
                                    self.assertLess(a.xy.intersection(b.xy).area,1e-7)
                        for _,(a,b,c) in t:
                            self.assertTrue(all(math.isfinite(x) for v in (a,b,c) for x in v))
                            u=[b[i]-a[i] for i in range(3)]
                            v=[c[i]-a[i] for i in range(3)]
                            cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
                            self.assertGreater(math.hypot(*cross),1e-10)
                        self.assertEqual(t,mesh(structure(f,(0,3,6,9,12),((0,0),),envelope=mode,tier=tier)))
                        if tier=="Far":
                            self.assertLessEqual(len(t),300)

    def test_open_top_and_lod(self):
        f=Fixture(((0,0),(35,0),(35,21),(0,21)))
        tiers={}
        for tier in ("Near","Lite","Far"):
            s=structure(f,(0,3,6,9,10.05),((0,0),),envelope="open",tier=tier,roof="open_top")
            self.assertEqual(max(x.high for x in s),10.05)
            self.assertFalse(any(x.role=="roof" for x in s))
            self.assertTrue(all(f.polygon().covers(x.xy) for x in s))
            tiers[tier]=len(mesh(s))
            for i,a in enumerate(s):
                for b in s[:i]:
                    if min(a.high,b.high)>max(a.low,b.low)+1e-8:
                        self.assertLess(a.xy.intersection(b.xy).area,1e-7)
        self.assertGreater(tiers["Near"],tiers["Lite"])
        self.assertGreater(tiers["Lite"],tiers["Far"])

    def test_fail_closed(self):
        f=Fixture(((0,0),(35,0),(35,21),(0,21)))
        with self.assertRaises(ValueError):
            structure(f,(0,2,4),envelope="open")
        with self.assertRaises(ValueError):
            structure(f,(0,3,6),envelope="unknown")
        with self.assertRaises(ValueError):
            structure(f,(0,3,6),envelope="open",roof="open_top")
        with self.assertRaises(ValueError):
            structure(f,(0,3,6),((0,99),),envelope="open")


if __name__=="__main__":
    unittest.main()
