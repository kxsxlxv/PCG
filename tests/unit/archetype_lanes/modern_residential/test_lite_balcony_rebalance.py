import unittest
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.lite_balcony_rebalance import rebalance,assemblies

class LiteRebalanceTest(unittest.TestCase):
    def test_no_proven_balconies(self):
        r=dict(plan=dict(parts=[],architecture=dict(facades=[])),keys=[])
        old={"Near":deepcopy(r),"Lite":deepcopy(r),"Far":deepcopy(r)}
        new,report=rebalance(old)
        self.assertEqual(new,r)
        self.assertEqual(report["decision"],"no_proven_subset")
        self.assertEqual(old["Lite"],r)
    def test_incomplete_assembly_fails(self):
        r=dict(plan=dict(parts=[dict(module="f:balcony:0:1",role="slab",assembly="f:balcony:0:1",triangles=[])],architecture=dict(facades=[])),keys=[])
        with self.assertRaises(ValueError):assemblies(r)

    def test_two_frozen_real_outlines(self):
        import json,warnings,tempfile,hashlib,importlib.util
        from pathlib import Path
        from pcg.archetype_lanes.modern_residential.final_release import build
        from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
        from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes,TIERS
        from pcg.archetype_lanes.modern_residential.occupied_export import encode,roundtrip
        here=Path(__file__).parent
        src=here/"pcs1_reference.py";raw=src.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("lite_reference",src)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        for source in json.loads((here/"occupied_real_cases.json").read_text()):
            with self.subTest(id=source["building_id"]),tempfile.TemporaryDirectory() as d:
                out,c=build(source);recipes={t:compact_guard_cards(out[t])["recipe"] for t in TIERS}
                recipes,_=repair_recipes(source,recipes)
                old=deepcopy(recipes);new,report=rebalance(recipes)
                self.assertEqual(recipes,old)
                self.assertEqual((new,report),rebalance(recipes))
                a=roundtrip(encode(new)[0],new);self.assertLessEqual(a["triangles"],733)
                self.assertTrue(set(assemblies(new))<=set(assemblies(old["Near"])))
                base_ids={o["id"] for f in old["Lite"]["plan"]["architecture"]["facades"] for o in f["openings"]}
                final_ids={o["id"] for f in new["plan"]["architecture"]["facades"] for o in f["openings"]}
                self.assertEqual(base_ids,final_ids)
                sem=Path(d)/"lite.pcs";compiler.compile_case(new["plan"],new,sem)
                first=sem.read_bytes();compiler.compile_case(new["plan"],new,sem)
                self.assertEqual(first,sem.read_bytes())
                warnings.warn("A01_LITE_REAL "+source["building_id"]+" "+json.dumps(report,sort_keys=True),UserWarning)
