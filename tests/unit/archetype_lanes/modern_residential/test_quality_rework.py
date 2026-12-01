"""Stage24 hosted CPU: actual shared compiler snapshot, two real occupied cases.
Additional synthetic safety checks do not claim new GIS observations."""
import hashlib,importlib.util,json,tempfile,unittest
from pathlib import Path
from copy import deepcopy
import numpy as np
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes,TIERS
from pcg.archetype_lanes.modern_residential.occupied_export import encode

class QualityRework(unittest.TestCase):
    def test_exact_frozen_real_contours(self):
        here=Path(__file__).parent
        src=here/"pcs1_reference.py";raw=src.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("stage24_ref",src)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        cases=json.loads((here/"occupied_real_cases.json").read_text())
        for s in cases:
            with self.subTest(id=s["building_id"]),tempfile.TemporaryDirectory() as d:
                out,c=build(s);old={t:compact_guard_cards(out[t])["recipe"] for t in TIERS};frozen=deepcopy(old)
                fixed,report=repair_recipes(s,old)
                self.assertEqual(old,frozen)
                self.assertEqual((fixed,report),repair_recipes(s,old))
                self.assertEqual(len(report["facades"]),len(c["facades"]))
                for t in TIERS:
                    r=fixed[t];self.assertEqual(encode(r)[0],encode(old[t])[0])
                    f=Path(d)/f"{t}.pcs";compiler.compile_case(r["plan"],r,f)
                    a=f.read_bytes();compiler.compile_case(r["plan"],r,f);self.assertEqual(a,f.read_bytes())
                    ids={o["id"] for f in r["plan"]["architecture"]["facades"] for o in f["openings"]}
                    self.assertTrue(set(report["new_window_ids"])<=ids)
                print("STAGE24_REAL",s["building_id"],len(report["new_window_ids"]),len(report["entries"]),flush=True)
    def test_missing_context_rejected(self):
        with self.assertRaises(ValueError):repair_recipes({"use":"apartments"},{t:{} for t in TIERS})
