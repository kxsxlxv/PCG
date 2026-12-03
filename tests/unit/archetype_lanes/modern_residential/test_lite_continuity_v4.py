import json
import unittest
from copy import deepcopy
from pathlib import Path
from pcg.archetype_lanes.modern_residential.lite_continuity_v4 import propose
from pcg.archetype_lanes.modern_residential.lite_balcony_rebalance import assemblies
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
                print("A01_LITE_CONTINUITY_V4", source["building_id"], json.dumps(report, sort_keys=True))
