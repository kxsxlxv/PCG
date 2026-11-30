"""Synthetic unit fixtures only; no claimed real GIS coverage."""
import unittest
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages import design
from shapely.geometry import Polygon


class GarageDesignTests(unittest.TestCase):
    def make(self, width=3.4, depth=6.0):
        return Footprint("synthetic-a05", [(0,0),(width,0),(width,depth),(0,depth)])

    def test_single_short_face_and_no_generic_door(self):
        f=self.make()
        d=design.select(f,{"building":"garage"},17,1,roof="flat")
        layout,front,_=design.plan(f,d,1,2.7,(),17)
        g=design.gates(f,layout,front,d,17)
        self.assertEqual(len(g),1)
        self.assertAlmostEqual(next(fc.length for fc in layout.facades if fc.id==g[0].facade),3.4)
        self.assertTrue(all(not fc.openings for fc in layout.facades))
        self.assertEqual(layout.footprint_digest,f.digest())
        self.assertEqual(layout.floor_levels,(0.,2.7))

    def test_row_metric_and_deterministic(self):
        f=self.make(31.5,6.0)
        d=design.select(f,{"building":"garages"},17,1,roof="flat")
        layout,front,_=design.plan(f,d,1,2.7,(),17)
        gs=design.gates(f,layout,front,d,17)
        self.assertGreaterEqual(len(gs),9)
        self.assertEqual(gs,design.gates(f,layout,front,d,17))
        self.assertGreater(len({g.color for g in gs}),1)
        for g in gs:
            self.assertGreaterEqual(g.U-g.u,2.1)
            self.assertLessEqual(g.Z,2.7)
        for a,b in zip(gs,gs[1:]):
            self.assertGreaterEqual(b.u-a.U,.23)
        modules=design.attachments(f,layout,front,d,17,"flat",2.7,True)
        self.assertEqual(sum(m["kind"]=="garage_row" for m in modules),len(gs))
        self.assertEqual(len({m["id"] for m in modules}),len(modules))

    def test_party_and_obstacle(self):
        f=self.make()
        d=design.select(f,{"building":"garage"},17,1,roof="flat")
        party=tuple((0,i) for i in range(len(f.exterior)))
        layout,front,_=design.plan(f,d,1,2.7,party,17)
        self.assertIsNone(front)
        self.assertFalse(design.attachments(f,layout,front,d,17,"flat",2.7,True))
        layout,front,_=design.plan(f,d,1,2.7,(),17)
        fc=next(fc for fc in layout.facades if fc.id==design.gates(f,layout,front,d,17)[0].facade)
        obstacle=Polygon([fc.point(u,0,-p)[:2] for u,p in ((0,0),(fc.length,0),(fc.length,.2),(0,.2))])
        self.assertFalse(design.attachments(f,layout,front,d,17,"flat",2.7,True,[obstacle]))

    def test_parking_not_garage_overbuild(self):
        f=self.make(35,21)
        d=design.select(f,{"building":"parking","parking":"multi-storey"},17,4,roof="flat")
        self.assertEqual(d.subtype,"parking_deck")
        intent=design.parking_intent(f,d,4,12,((0,0),))
        self.assertEqual(intent["levels"],(0,3,6,9,12))
        self.assertTrue(all(x["edge"]!=(0,0) for x in intent["structural_bays"]))
        self.assertFalse(intent["native_supported"])
        self.assertIsNone(intent["ramp"])
        with self.assertRaises(ValueError):
            design.plan(f,d,4,12,(),17)

    def test_unsupported_parking_and_observed_roof(self):
        f=self.make()
        with self.assertRaises(ValueError):
            design.select(f,{"parking":"surface"},17,1)
        with self.assertRaises(ValueError):
            design.select(f,{"parking":"multi-storey"},17,1)
        self.assertEqual(design.select(f,{"building":"garage"},17,1,roof="gable").roof,"gable")


if __name__ == "__main__":
    unittest.main()
