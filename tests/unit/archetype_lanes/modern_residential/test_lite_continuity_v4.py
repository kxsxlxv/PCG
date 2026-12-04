import json
import unittest
import warnings
from collections import Counter
from copy import deepcopy
from pathlib import Path
from pcg.archetype_lanes.modern_residential.lite_continuity_v4 import propose
from pcg.archetype_lanes.modern_residential.lite_balcony_rebalance import assemblies, key
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes, TIERS
from pcg.archetype_lanes.modern_residential.occupied_export import encode, roundtrip


class LiteContinuityV4Test(unittest.TestCase):
    def test_empty_and_cap(self):
        r = dict(plan=dict(parts=[], architecture=dict(facades=[])), keys=[])
        old = {t: deepcopy(r) for t in TIERS}
        self.assertEqual(propose(old)[0], r)
        with self.assertRaises(ValueError):
            propose(old, 734)

    def test_real_outline_invariants(self):
        sources = json.loads((Path(__file__).parent/"occupied_real_cases.json").read_text())
        audit = []
        for source in sources:
            with self.subTest(id=source["building_id"]):
                out, _ = build(source)
                recipes = {t: compact_guard_cards(out[t])["recipe"] for t in TIERS}
                recipes, _ = repair_recipes(source, recipes)
                old = deepcopy(recipes)
                new, report = propose(recipes)
                self.assertEqual(recipes, old)
                self.assertEqual((new, report), propose(recipes))
                before, after = assemblies(old["Lite"]), assemblies(new)
                self.assertTrue(set(before) <= set(after) <= set(assemblies(old["Near"])))
                self.assertTrue(all(after[k] == before[k] for k in before))
                self.assertEqual(new["plan"]["parts"][:len(old["Lite"]["plan"]["parts"])],
                                 old["Lite"]["plan"]["parts"])
                def ops(r):
                    return {o["id"]: o for f in r["plan"]["architecture"]["facades"] for o in f["openings"]}
                a, b = ops(old["Lite"]), ops(new)
                self.assertEqual(set(a), set(b))
                self.assertEqual(sorted(k for k in a if a[k] != b[k]), report.get("changed_openings", []))
                result = roundtrip(encode(new)[0], new)
                self.assertLessEqual(result["triangles"], max(733, report["triangles_before"]))
                if report["decision"] == "candidate":
                    self.assertLessEqual(result["triangles"], 733)
                    self.assertEqual(result["triangles"]-report["triangles_before"], 18*len(report["added"]))
                audit.append(dict(id=source["building_id"], near=len(assemblies(old["Near"])),
                                  lite_before=len(before), lite_after=len(after),
                                  missing_before=len(assemblies(old["Near"]))-len(before),
                                  **report))
        self.assertEqual(len(audit), len(sources))
        self.assertEqual(len({r["id"] for r in audit}), len(sources))
        summary = dict(cases=audit, decisions=dict(Counter(r["decision"] for r in audit)),
                       added=sum(len(r.get("added", [])) for r in audit))
        # Pytest captures stdout on success; preserve audit in warnings summary.
        warnings.warn("A01_LITE_CONTINUITY_V4_AUDIT " +
                      json.dumps(summary, sort_keys=True, separators=(",", ":")),
                      UserWarning, stacklevel=1)

    @staticmethod
    def _fixture():
        # Three consecutive exterior balconies, with the first retained in Lite.
        # Closed cuboid slabs and three guard cards; no mocked assembly discovery.
        def opening(floor, door):
            z = 3.0 * floor
            return dict(id=f"opening:{floor}", role="balcony_door" if door else "window",
                        floor=floor, u=1.0, width=1.0,
                        z=z if door else z+0.8, height=2.2 if door else 1.4)
        def pair(floor):
            z = 3.0 * floor
            v = [(0.5,-1,z-0.2),(2.5,-1,z-0.2),(2.5,0,z-0.2),(0.5,0,z-0.2),
                 (0.5,-1,z),(2.5,-1,z),(2.5,0,z),(0.5,0,z)]
            indices = [(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
                       (1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
            mid = f"synthetic:balcony:stack:{floor}"
            slab = dict(module=mid, assembly=mid, role="slab", host="f",
                        triangles=[[v[i] for i in tri] for tri in indices])
            guard = []
            for a,b in [(v[4],v[5]),(v[5],v[6]),(v[7],v[4])]:
                c,d = (b[0],b[1],z+1.1),(a[0],a[1],z+1.1)
                guard.extend([[a,b,c],[a,c,d]])
            return [slab,dict(module=mid+":guard", role="cutout_balcony",
                              kind="balcony_guard_card_union", host="f", triangles=guard)]
        def recipe(occupied):
            parts = [p for floor in occupied for p in pair(floor)]
            face = dict(id="f", party=False, courtyard=False, start=[0,0],
                        end=[4,0], length=4, openings=[opening(i,i in occupied) for i in (1,2,3)])
            return dict(plan=dict(parts=parts,architecture=dict(facades=[face])),
                        keys=sorted(key(p) for p in parts))
        return dict(Near=recipe((1,2,3)), Lite=recipe((1,)), Far=recipe(()))

    def test_positive_complete_stack_exact_budget(self):
        recipes = self._fixture()
        old = deepcopy(recipes)
        result, report = propose(recipes, cap=54)
        self.assertEqual(report["decision"], "candidate")
        self.assertEqual(report["triangles_before"], 18)
        self.assertEqual(report["triangles_after"], 54)
        self.assertEqual(len(report["added"]), 2)
        self.assertEqual(report["changed_openings"], ["opening:2","opening:3"])
        self.assertEqual(assemblies(result), assemblies(recipes["Near"]))
        self.assertEqual(recipes, old)
        self.assertEqual(propose(recipes, cap=54), (result, report))

    def test_complete_stack_rejects_one_triangle_short(self):
        recipes = self._fixture()
        result, report = propose(recipes, cap=53)
        self.assertEqual(report["decision"], "no_complete_stack_fits")
        self.assertEqual(result, recipes["Lite"])

    def test_complete_stack_rejects_terrace_and_tier_specific_parts(self):
        recipes = self._fixture()
        recipes["Far"]["plan"]["architecture"]["facades"][0]["openings"][1]["access_kind"] = "terrace"
        result, report = propose(recipes, cap=54)
        self.assertEqual(report["decision"], "no_complete_stack_fits")
        self.assertEqual(result, recipes["Lite"])
        recipes = self._fixture()
        recipes["Lite"]["plan"]["parts"].append(dict(module="tier-specific",role="slab",triangles=[]))
        result, report = propose(recipes, cap=54)
        self.assertEqual(report["decision"], "unverified_nonbalcony_geometry")
        self.assertEqual(result, recipes["Lite"])
