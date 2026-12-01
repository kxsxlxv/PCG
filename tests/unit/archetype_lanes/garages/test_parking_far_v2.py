"""Real GIS Far V2 release gate, independently closed stepped components."""
import unittest
from collections import Counter
import math
from shapely.geometry import Point
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages.parking import RimDeck, structure, mesh, containment_audit, entry_bay
from pcg.archetype_lanes.garages.parking_far_v2 import open_far_v2
from test_parking_real import RING
from pcg.archetype_lanes.garages.parking_release import generate_parking

class FarV2(unittest.TestCase):
    def test_exact_real_case(self):
        f=Footprint("osm:way:1010954712",RING)
        levels=(0,3.2000000000000006,6.400000000000001,9.600000000000001)
        solids,r=open_far_v2(f,levels,access=True)
        self.assertEqual(r["edge_coverage"],9)
        self.assertGreaterEqual(r["column_stacks"],7)
        self.assertLessEqual(len(mesh(solids)),300)
        self.assertEqual(len(mesh(solids)),296, r)
        self.assertEqual(mesh(solids),mesh(open_far_v2(f,levels,access=True)[0]))
        containment_audit(f.polygon(),solids)
        rims=[s for s in solids if isinstance(s,RimDeck)]
        self.assertEqual(len(rims),2)
        self.assertEqual([s.high for s in rims],list(levels[1:3]))
        self.assertTrue(all(s.xy.equals(f.polygon()) and s.rim_high-s.high>.56 for s in rims))
        unchanged=[s for s in solids if s.role in ("deck","roof") and not isinstance(s,RimDeck)]
        self.assertEqual(unchanged,[s for s in structure(f,levels,envelope="open",tier="Lite",access=True) if s.role=="roof" or s.role=="deck" and s.low==0.])
        for s in solids:
            directed=Counter()
            for _,(a,b,c) in mesh([s]):
                for x,y in ((a,b),(b,c),(c,a)):directed[(x,y)]+=1
            self.assertTrue(all(n==1 and directed[(y,x)]==1 for (x,y),n in directed.items()))
        e=entry_bay(f);i=e["edge"][1];a,b=f.exterior[i],f.exterior[(i+1)%len(f.exterior)]
        u=(e["u"]+e["U"])*.5/math.dist(a,b)
        mid=Point(a[0]+u*(b[0]-a[0]),a[1]+u*(b[1]-a[1]))
        self.assertFalse(any(s.xy.covers(mid) and s.low<.5<s.high for s in solids))
        print("A05_FINAL1_REAL_FAR",r)
    def test_release_explicit_provenance(self):
        f=Footprint("arbitrary:parking",[(0,0),(20,0),(20,20),(0,20)])
        z=(0,3.2,6.4,9.6)
        self.assertEqual(generate_parking(f,z,form="unknown")["status"],"COMMON_FALLBACK")
        self.assertEqual(generate_parking(f,z,form="inferred_open")["status"],"COMMON_FALLBACK")
        r=generate_parking(f,z,form="inferred_open",allow_inferred_open=True)
        self.assertEqual(r["status"],"OK",r.get("reason"))
        self.assertFalse(r["observed_form"])
        self.assertLessEqual(r["tiers"]["Far"]["count"],300)
        self.assertEqual(r["tiers"]["Far"]["triangles"],generate_parking(f,z,form="inferred_open",allow_inferred_open=True)["tiers"]["Far"]["triangles"])
    def test_reject_incompatible(self):
        f=Footprint("test",[(0,0),(20,0),(20,20),(0,20)])
        for kw in (dict(cap=50),dict(party=((0,0),)),dict(roof="open_top")):
            with self.assertRaises(ValueError):open_far_v2(f,(0,3.2,6.4,9.6),**kw)

if __name__=="__main__":unittest.main()
