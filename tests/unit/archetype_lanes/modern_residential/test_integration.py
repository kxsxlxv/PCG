"""Exercise the actual shared opt-in exporter, not a mock adapter."""
import unittest
from copy import deepcopy

from pcg import adler
from pcg.archetype_lanes.modern_residential import grammar
from stage35.adler_plan import export_adler
from stage35.archetype_dispatch import load_lane


def fixture(aid):
    return dict(building_id="a01-adapter-fixture", archetype=aid, use="apartments",
                footprint=dict(exterior=[(0,0),(32,0),(32,16),(0,16)], holes=[]),
                floors=12, eave_m=36., top_m=36., roof="flat", seed=42,
                party_edges=[(0,1)], observed_roof=True, observed_height=True,
                geo=dict(construction_year=2020, observations_osm={"building":"apartments"}))


def unexpected(*args):
    raise AssertionError("flat shell must not call skeleton")


class IntegrationTest(unittest.TestCase):
    def test_all_profiles_export_and_lod(self):
        for aid in grammar.PROFILES:
            with self.subTest(aid=aid):
                spec=fixture(aid)
                original=deepcopy(spec)
                old=export_adler(spec,unexpected)
                tagged=dict(spec,archetype_lane="modern-residential")
                new=export_adler(tagged,unexpected)
                self.assertEqual(new,export_adler(tagged,unexpected))
                self.assertEqual(spec,original)
                self.assertEqual(old["shell"],new["shell"])
                self.assertEqual(new["floor_levels"][-1],spec["eave_m"])
                self.assertEqual(len(new["floor_levels"]),13)
                self.assertEqual(new["budget"],1800)
                self.assertEqual(new["lite_budget"],600)
                self.assertNotEqual(old["facades"],new["facades"])
                shell=sum(len(s["verts"])-2 for s in new["shell"]["surfaces"])
                for key,cap,facades in (("modules",1800,"facades"),("lite_modules",600,"lite_facades")):
                    modules=new[key]
                    self.assertLessEqual(shell+sum(m["tris"] for m in modules),cap)
                    self.assertTrue(set(m["id"] for m in modules)<=set(m["id"] for m in new["modules"]))
                    for f in new[facades]:
                        self.assertTrue(not f["party"] or not f["openings"])
                        for o in f["openings"]:
                            if o["role"]=="balcony_door":
                                self.assertTrue(any(m.get("guard") and m["facade"]==f["id"] and
                                    abs(m["Z"]-o["z"])<.04 and m["u"]<o["u"] and
                                    o["u"]+o["width"]<m["U"] for m in modules))
                self.assertFalse(any(o["role"]=="balcony_door" for f in new["far_facades"] for o in f["openings"]))
                self.assertEqual(old,export_adler(spec,unexpected))

    def test_signature_relief_survives_balcony_budget(self):
        for aid, kind in (("landmark_fins","fins"),("stacked_frame","piers"),
                          ("brick_deep_bays","piers"),("sectional_entrances","piers")):
            with self.subTest(aid=aid):
                spec=dict(fixture(aid), footprint=dict(exterior=[(0,0),(60,0),(60,24),(0,24)], holes=[]),
                          party_edges=[], archetype_lane="modern-residential")
                result=export_adler(spec,unexpected)
                for key in ("modules","lite_modules"):
                    modules=result[key]
                    self.assertGreaterEqual(sum(m["kind"]==kind for m in modules),2)
                    self.assertTrue(any(m["kind"]=="crown" for m in modules))
                    self.assertTrue(any(m.get("guard") for m in modules))
                self.assertEqual(len(result["floor_levels"]),13)

    def test_horizontal_ribbon_retains_principal_facade(self):
        spec=dict(fixture("horizontal_terraces"), archetype_lane="modern-residential",
                  footprint=dict(exterior=[(0,0),(60,0),(60,24),(0,24)], holes=[]),
                  party_edges=[])
        result=export_adler(spec,unexpected)
        front=next(f["id"] for f in result["facades"] if any(o["role"]=="door" for o in f["openings"]))
        for key in ("modules","lite_modules"):
            runs=[m for m in result[key] if m["kind"]=="gallery" and m["facade"]==front]
            self.assertTrue(runs)
            self.assertTrue(all(m["U"]-m["u"]>=3. for m in runs))
            self.assertTrue(all(not m["open_guard"] for m in runs))
            groups={}
            for m in runs:
                groups.setdefault(m["assembly"],[]).append(m)
            self.assertTrue(any(len(v)==spec["floors"]-1 for v in groups.values()))

    def test_opaque_relief_and_roof(self):
        spec=dict(fixture("stacked_frame"),archetype_lane="modern-residential",
                  footprint=dict(exterior=[(0,0),(60,0),(60,24),(0,24)],holes=[]),
                  party_edges=[],observed_height=False)
        plan=export_adler(spec,unexpected)
        for key in ("modules","lite_modules"):
            modules=plan[key]
            self.assertTrue(any(m["kind"]=="stack" for m in modules))
            self.assertTrue(any(m["kind"]=="core" and m["Z"]>36. for m in modules))
            self.assertEqual(sum(m["kind"]=="parapet" for m in modules),4)
            self.assertTrue(any(m["kind"]=="piers" for m in modules))
        observed=export_adler(dict(spec,observed_height=True),unexpected)
        self.assertEqual(observed["shell"],plan["shell"])
        self.assertTrue(all(m["Z"]+m.get("guard",0)<=36.+1e-8 for m in observed["modules"]))
        self.assertFalse(any(m["kind"] in ("parapet","core","equipment") for m in observed["modules"]))

    def test_stacked_frame_preserves_principal_balcony_pairs(self):
        spec=dict(fixture("stacked_frame"),archetype_lane="modern-residential",
                  footprint=dict(exterior=[(0,0),(60,0),(60,24),(0,24)],holes=[]),
                  party_edges=[],floors=18,eave_m=54.,top_m=54.,observed_height=False)
        plan=export_adler(spec,unexpected)
        front=next(f["id"] for f in plan["facades"] if any(o["role"]=="door" for o in f["openings"]))
        for key in ("modules","lite_modules"):
            modules=plan[key]
            self.assertTrue(any(m["kind"]=="stack" and m["facade"]==front for m in modules))
            groups={}
            for m in modules:
                if m.get("guard") and m["facade"]==front:
                    groups.setdefault(m["assembly"],[]).append(m)
            self.assertTrue(any(len(v)>=2 for v in groups.values()),key)

    def test_reject_invalid_routes(self):
        base=dict(fixture("industrial_grid"),archetype_lane="modern-residential")
        for spec in (dict(base,geo=dict(construction_year=1980)),
                     dict(base,geo=dict(construction_year=2001)),
                     dict(base,archetype="plastered_hip"),
                     dict(base,use="hotel"),dict(base,roof="hip")):
            with self.assertRaises(ValueError):
                export_adler(spec,unexpected)
        self.assertIsNone(load_lane(fixture("industrial_grid")))


if __name__=="__main__":
    unittest.main()
