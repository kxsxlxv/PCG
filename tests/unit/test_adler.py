import math
import unittest

from shapely.geometry import Polygon
from shapely.ops import unary_union

from pcg import adler
from pcg.footprint import Footprint
from stage35.adler_plan import balcony_access, profile_roof


def rotate(ring):
    angle=.43
    return [(x*math.cos(angle)-y*math.sin(angle),x*math.sin(angle)+y*math.cos(angle)) for x,y in ring]


class AdlerGrammarTests(unittest.TestCase):
    def test_preserves_rotated_courtyard_and_reentrant_outline(self):
        exterior=rotate([(0,0),(20,0),(20,15),(16,15),(16,20),(0,20)])
        hole=rotate([(5,5),(5,11),(10,11),(10,5)])
        foot=Footprint("adler-fixture",exterior,[hole])
        for policy in ("shed","gable","mansard"):
            with self.subTest(roof=policy):
                shell=profile_roof(foot,6,2.7,policy)
                sections=[Polygon([shell.vertices[i][:2] for i in face.vertices])
                          for face in shell.surfaces if face.role=="roof"]
                self.assertAlmostEqual(unary_union(sections).symmetric_difference(foot.polygon()).area,0.)
                self.assertAlmostEqual(max(vertex[2] for vertex in shell.vertices),8.7)

    def test_deterministic_weighted_selection_respects_observed_use_floors_and_roof(self):
        ids=["osm:way:"+str(i) for i in range(100)]
        first=[adler.select("house",bid,3701,2,"hip") for bid in ids]
        second=[adler.select("house",bid,3701,2,"hip") for bid in reversed(ids)]
        self.assertEqual(first,second[::-1])
        self.assertGreater(len(set(first)),1)
        self.assertTrue(all(a.roof=="hip" and a.use=="house" and a.id!="courtyard_house" for a in first))
        self.assertIsNone(adler.select("apartments","osm:way:1",3701,9,year=1980))
        self.assertEqual(adler.select("apartments","osm:way:1",3701,9,year=1998).id,"transitional_loggia")

    def test_party_wall_and_budgeted_balcony_access(self):
        foot=Footprint("adler-fixture",[(0,0),(14,0),(14,8),(0,8)])
        archetype=adler.BY_ID["villa_loggia"]
        party=((0,0),)
        layout,front,_=adler.plan(foot,archetype,2,5.7,party,3701)
        attachments=adler.attachments(foot,layout,front,archetype,3701,"hip",5.7,False)
        self.assertTrue(all(not fc.openings for fc in layout.facades if fc.party))
        self.assertTrue(all(not m["facade"].endswith(":0:0") for m in attachments))
        without=balcony_access(layout,[])
        with_deck=balcony_access(layout,attachments)
        self.assertFalse(any(o.role=="balcony_door" for fc in without.facades for o in fc.openings))
        self.assertTrue(any(o.role=="balcony_door" for fc in with_deck.facades for o in fc.openings))

    def test_narrow_facets_use_smaller_bays_without_modifying_outline(self):
        foot=Footprint("adler-faceted",[(0,0),(14,0),(14,14),(12,15),(10,15.4),(0,14)])
        archetype=adler.BY_ID["landmark_fins"]
        layout,_,overrides=adler.plan(foot,archetype,9,27,(),3701)
        self.assertTrue(overrides)
        self.assertEqual(layout.footprint_digest,foot.digest())
        for face in layout.facades:
            if face.id in overrides:
                self.assertTrue(face.openings)
                self.assertTrue(all(o.u>0 and o.u+o.width<face.length for o in face.openings))
