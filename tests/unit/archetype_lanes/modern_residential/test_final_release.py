"""Final-1 actual existing PCS1 + PCG2 integration gate."""
import hashlib,importlib.util,json,tempfile,unittest,warnings
from copy import deepcopy
from pathlib import Path
from shapely.geometry import Polygon
from pcg.archetype_lanes.modern_residential.final_release import build,try_recipes,overlap
from pcg.archetype_lanes.modern_residential.occupied_export import TIERS,BUDGETS,tier_recipe,encode
from .test_occupied_pcs1 import audit_lut

class FinalRelease(unittest.TestCase):
    def test_release(self):
        here=Path(__file__).parent;source=here/"pcs1_reference.py"
        raw=source.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("a01_final_compiler",source)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        for s in json.loads((here/"occupied_real_cases.json").read_text()):
            with self.subTest(id=s["building_id"]),tempfile.TemporaryDirectory() as tmp:
                out,c=build(s);again,_=build(s)
                self.assertTrue(set(out["Lite"]["balcony_groups"])<=set(out["Near"]["balcony_groups"]))
                self.assertTrue(set(out["Lite"]["relief_groups"])<=set(out["Near"]["relief_groups"]))
                for tier in TIERS:
                    a=out[tier];r=a["recipe"];old=tier_recipe(s,c,tier)
                    self.assertEqual(a["blob"],again[tier]["blob"])
                    self.assertLessEqual(a["audit"]["triangles"],BUDGETS[tier])
                    self.assertEqual(r["plan"]["parts"][:len(old["plan"]["parts"])],old["plan"]["parts"])
                    self.assertFalse(any(overlap(x,y) for x in a["balconies"] for y in a["relief"]))
                    sem=Path(tmp)/f"{tier}.bin";compiler.compile_case(r["plan"],r,sem);audit=audit_lut(sem,r)
                    self.assertEqual(audit["guard_keys"],(len(c["guards"]) if tier!="Far" else 0)+3*len(a["balconies"]))
                    if tier=="Far":
                        self.assertEqual(a["blob"],encode(old)[0])
                        ctrl=Path(tmp)/"ctrl.bin";compiler.compile_case(old["plan"],old,ctrl)
                        self.assertEqual(sem.read_bytes(),ctrl.read_bytes())
                    warnings.warn(f'A01_FINAL_CPU {s["building_id"]} {tier} tris={a["audit"]["triangles"]} balconies={len(a["balconies"])} relief={len(a["relief"])} apertures={audit["opening_count"]}',UserWarning)
                # Prove arbitrary ID rather than frozen-ID routing; clearly synthetic.
                variant=deepcopy(s);variant["building_id"]="synthetic:release-alias"
                got,reason=try_recipes(variant)
                self.assertIsNotNone(got,reason)
                for field,value in (("party_edges",[(0,0)]),("roof","gabled"),("use","hotel")):
                    rejected=deepcopy(s);rejected[field]=value
                    self.assertIsNone(try_recipes(rejected)[0])
