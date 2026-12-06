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
    def test_serialized_party_edges_preserve_plan(self):
        import json
        spec=self.spec("modern_ribbon")
        serialized=json.loads(json.dumps(spec))
        original=json.dumps(serialized,sort_keys=True)
        a=compile_plan(spec)
        b=compile_plan(serialized)
        self.assertEqual(json.loads(json.dumps(a)),json.loads(json.dumps(b)))
        self.assertEqual(original,json.dumps(serialized,sort_keys=True))
        for key in ("facades","lite_facades","far_facades"):
            party=[f for f in b[key] if f["party"]]
            self.assertEqual(len(party),1)
            self.assertEqual(party[0]["id"],spec["building_id"]+":facade:0:1")
            self.assertFalse(party[0]["openings"])
    def test_adapter_direct_and_control(self):
        from stage35.adler_plan import export_adler
        from stage35.plan_export import skeleton_roof_shell
        spec=dict(self.spec("modern_ribbon"),archetype_lane="offices")
        a=export_adler(spec,skeleton_roof_shell)
        b=export_adler(dict(spec,office_control=True),skeleton_roof_shell)
        self.assertEqual(a["shell"],b["shell"])
        self.assertEqual(a["footprint"],b["footprint"])
        self.assertNotEqual(a["facades"],b["facades"])
        self.assertTrue(all(not f["openings"] for f in a["facades"] if f["party"]))
        self.assertEqual(a["facades"],a["far_facades"])
        with self.assertRaises(ValueError):
            export_adler(dict(spec,use="hotel"),skeleton_roof_shell)
    def test_roof_and_night(self):
        p=compile_plan(self.spec(observed=False))
        self.assertTrue(any(m["kind"]=="core" for m in p["modules"]))
        self.assertTrue(all(m["kind"]!="equipment" for m in p["lite_modules"]))
        self.assertTrue(p["office_night_intent"])
        self.assertEqual(p["office_night_intent"],compile_plan(self.spec(observed=False))["office_night_intent"])
        self.assertTrue(any(m["lit"] for m in p["office_night_intent"]))
        self.assertTrue(any(not m["lit"] for m in p["office_night_intent"]))
    def test_anchored_piers_and_complete_parapet(self):
        p=compile_plan(self.spec("office_stone_grid",observed=False))
        piers=[m for m in p["modules"] if m["kind"]=="piers"]
        self.assertTrue(piers)
        self.assertTrue(all(m["z"]<.10 for m in piers))
        self.assertTrue(any(m["kind"]=="piers" for m in p["lite_modules"]))
        parapet=[m for m in p["modules"] if m["kind"]=="parapet"]
        self.assertEqual(len(parapet),4)
        self.assertEqual(len([m for m in p["lite_modules"] if m["kind"]=="parapet"]),4)
        q=compile_plan(self.spec("office_stone_grid",observed=True))
        self.assertFalse(any(m["kind"]=="parapet" for m in q["modules"]))
        self.assertTrue(all(m["Z"]<=q["top_m"]+1e-6 for m in q["modules"]))
    def test_lite_signature_on_all_exposed_faces(self):
        for kind in ("civic_block","office_stone_grid"):
            spec=self.spec(kind,observed=False)
            spec["footprint"]["exterior"]=[(0,0),(46,0),(46,31),(0,31)]
            spec["party_edges"]=[]
            p=compile_plan(spec)
            a={m["facade"] for m in p["modules"] if m["kind"]=="piers"}
            b={m["facade"] for m in p["lite_modules"] if m["kind"]=="piers"}
            self.assertTrue(a)
            self.assertEqual(a,b)
            signature=[m for m in p["modules"] if str(m.get("assembly","")).startswith("a04:signature:")]
            self.assertTrue(signature)
            self.assertLessEqual(len(signature),20)
            self.assertEqual({m["id"] for m in signature},
                {m["id"] for m in p["lite_modules"] if str(m.get("assembly","")).startswith("a04:signature:")})
    def test_glass_entry_canopy(self):
        spec=self.spec("glass_grid")
        spec["party_edges"]=[]
        p=compile_plan(spec)
        self.assertTrue(any(m["kind"]=="canopy" for m in p["modules"]))
        self.assertTrue(any(m["kind"]=="canopy" for m in p["lite_modules"]))
    def test_opaque_contract_and_macro_axes(self):
        spec=self.spec("office_stone_grid",observed=False)
        spec["footprint"]["exterior"]=[(0,0),(44,0),(44,22),(0,22)]
        spec["party_edges"]=[(0,0)]
        p=compile_plan(spec)
        q=compile_plan(spec)
        self.assertEqual(p["office_opaque_material_digest"],q["office_opaque_material_digest"])
        self.assertTrue(any(m["kind"]=="piers" and m["d1"]>=.55 for m in p["modules"]))
        self.assertTrue(any(m["kind"]=="piers" and m["d1"]>=.55 for m in p["lite_modules"]))
        self.assertEqual(p["facades"],p["far_facades"])
    def test_bounded_stone_and_glass_relief(self):
        for kind in ("office_stone_grid","glass_grid"):
            spec=self.spec(kind,observed=False)
            spec["footprint"]["exterior"]=[(0,0),(54,0),(54,32),(0,32)]
            spec["party_edges"]=[]
            p=compile_plan(spec)
            cap=8 if kind=="office_stone_grid" else 4
            piers=[m for m in p["modules"] if m["kind"]=="piers"]
            for fid in {m["facade"] for m in piers}:
                self.assertLessEqual(sum(m["facade"]==fid for m in piers),cap)
            self.assertTrue(any(m["d1"]>=.55 for m in piers))
    def test_short_footprint_with_hole(self):
        spec=self.spec()
        spec["footprint"]["holes"]=[[(6,6),(6,9),(9,9),(9,6)]]
        plan=compile_plan(spec)
        self.assertTrue(any(f["courtyard"] for f in plan["facades"]))
        self.assertGreater(plan["planned_triangles"]["Far"],12)
        self.assertEqual(plan["footprint"],spec["footprint"])

if __name__=="__main__":unittest.main()
