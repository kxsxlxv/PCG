"""Actual frozen contour and unsupported inputs for service light layout."""
import unittest
from shapely.geometry import box
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages.parking_release import generate_parking
from pcg.archetype_lanes.garages.stage24_service import plan_service_lights, ceiling_regions
from test_parking_real import RING

class ServicePlan(unittest.TestCase):
    def test_exact_parking(self):
        bid="osm:way:1010954712";f=Footprint(bid,RING)
        p=generate_parking(f,(0,3.2000000000000006,6.400000000000001,9.600000000000001),form="inferred_open",allow_inferred_open=True)
        self.assertEqual(p["status"],"OK",p)
        self.assertEqual(p["far_version"],2)
        tiers={t:v["solids"] for t,v in p["tiers"].items()}
        a=plan_service_lights(bid,tiers)
        self.assertEqual(a,plan_service_lights(bid,tiers))
        self.assertEqual(len(a["fixtures"]),12)
        self.assertEqual(len(a["levels"]),3)
        self.assertEqual(a["added_triangles"],0)
        self.assertFalse(a["actual_light_sources"])
        self.assertEqual(len(set(x["id"] for x in a["fixtures"])),12)
        for t,solids in tiers.items():
            reg=ceiling_regions(solids)
            for x in a["fixtures"]:
                u,v=x["center"];hx,hy=x["half_extent"]
                self.assertTrue(reg[x["ceiling_z"]].buffer(1e-7).covers(box(u-hx,v-hy,u+hx,v+hy)))
                self.assertEqual(x["night_profile"],7)
                self.assertEqual(x["kind"],"opaque_service_luminaire")
        print("A05_STAGE24_SERVICE",a)
    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):plan_service_lights("missing",{"Near":()})

if __name__=="__main__":unittest.main()
