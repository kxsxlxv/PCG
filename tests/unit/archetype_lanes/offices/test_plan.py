"""Stage35 integration tests on synthetic footprints, not OSM evidence."""
import unittest
from pcg.archetype_lanes.offices import grammar as g
from pcg.footprint import Footprint
from stage35.archetype_lanes.offices.prepare import compile_plan

class OfficePlan(unittest.TestCase):
    def spec(self,kind="glass_grid",observed=True):
        return dict(building_id="synthetic:office-plan",seed=71,archetype=kind,use="office",
                    footprint=dict(exterior=[(0,0),(24,0),(24,16),(0,16)],holes=[]),
                    floors=8,eave_m=28.8,top_m=28.8,roof="flat",observed_roof=True,
                    observed_height=observed,party_edges=[(0,1)],obstacles=[],
                    geo=dict(construction_year=2005))
    def test_tiers_and_openings(self):
        spec=self.spec("modern_ribbon")
        plan=compile_plan(spec)
        self.assertEqual(plan,compile_plan(spec))
        self.assertEqual(plan["footprint"],spec["footprint"])
        self.assertEqual(plan["facades"],plan["lite_facades"])
        self.assertEqual(plan["facades"],plan["far_facades"])
        self.assertEqual(plan["planned_triangles"]["Far"],12)
        self.assertLessEqual(plan["planned_triangles"]["Lite"],733)
        self.assertLessEqual(plan["planned_triangles"]["Near"],2200)
        self.assertGreater(plan["planned_triangles"]["Near"],plan["planned_triangles"]["Far"])
        self.assertLessEqual(max(v[2] for v in plan["shell"]["vertices"]),spec["top_m"])
        self.assertTrue(all(m["Z"]<=spec["top_m"] for m in plan["modules"]))
    def test_roof_and_night(self):
        p=compile_plan(self.spec(observed=False))
        self.assertTrue(any(m["kind"]=="core" for m in p["modules"]))
        self.assertTrue(all(m["kind"]!="equipment" for m in p["lite_modules"]))
        self.assertTrue(p["office_night_intent"])
        self.assertEqual(p["office_night_intent"],compile_plan(self.spec(observed=False))["office_night_intent"])
        self.assertTrue(any(m["lit"] for m in p["office_night_intent"]))
        self.assertTrue(any(not m["lit"] for m in p["office_night_intent"]))
    def test_short_footprint_with_hole(self):
        spec=self.spec()
        spec["footprint"]["holes"]=[[(6,6),(6,9),(9,9),(9,6)]]
        plan=compile_plan(spec)
        self.assertTrue(any(f["courtyard"] for f in plan["facades"]))
        self.assertGreater(plan["planned_triangles"]["Far"],12)
        self.assertEqual(plan["footprint"],spec["footprint"])

if __name__=="__main__":unittest.main()
