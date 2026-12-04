import unittest,json,tempfile,importlib.util,warnings
from copy import deepcopy
from pathlib import Path
from pcg.archetype_lanes.modern_residential.horizontal_lite_v3 import propose
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes,TIERS
from pcg.archetype_lanes.modern_residential.occupied_export import encode,roundtrip
from pcg.archetype_lanes.modern_residential.lite_balcony_rebalance import assemblies
class HorizontalLiteV3(unittest.TestCase):
    def test_exact_frozen_outlines(self):
        here=Path(__file__).parent
        spec=importlib.util.spec_from_file_location("horizontal_v3_ref",here/"pcs1_reference.py")
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        for s in json.loads((here/"occupied_real_cases.json").read_text()):
            out,_=build(s);r={t:compact_guard_cards(out[t])["recipe"] for t in TIERS}
            r,_=repair_recipes(s,r);old=deepcopy(r)
            new,q=propose(s,r)
            self.assertEqual(r,old)
            self.assertEqual((new,q),propose(s,r))
            if s["archetype"]!="horizontal_terraces":
                self.assertEqual(q["decision"],"unsupported_profile");self.assertEqual(new,r["Lite"]);continue
            self.assertEqual(q["decision"],"candidate",q)
            self.assertGreaterEqual(q["score_after"][0],q["score_before"][0]+.05)
            self.assertGreaterEqual(q["score_after"][1],q["score_before"][1])
            self.assertLessEqual(q["triangles_after"],q["triangles_before"])
            self.assertTrue(set(assemblies(new))<=set(assemblies(r["Near"])))
            self.assertEqual(roundtrip(encode(new)[0],new)["triangles"],q["triangles_after"])
            before={o["id"] for f in r["Lite"]["plan"]["architecture"]["facades"] for o in f["openings"]}
            after={o["id"] for f in new["plan"]["architecture"]["facades"] for o in f["openings"]}
            self.assertEqual(before,after)
            with tempfile.TemporaryDirectory() as d:
                f=Path(d)/"lite.pcs";compiler.compile_case(new["plan"],new,f);first=f.read_bytes()
                compiler.compile_case(new["plan"],new,f);self.assertEqual(first,f.read_bytes())
            warnings.warn("A01_HORIZONTAL_V3 "+json.dumps(q,sort_keys=True),UserWarning)
