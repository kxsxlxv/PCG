import hashlib
import unittest
from pathlib import Path
import tempfile
import test_occupied_bridge as fixture_module
from pcg.archetype_lanes.offices.release import generate,dispatch,roof_prior
from pcg.archetype_lanes.offices.occupied_bridge import encode
from pcg.archetype_lanes.offices.occupied_lut_audit import check_lut

class Release(unittest.TestCase):
    def test_release_real_and_arbitrary_id(self):
        src=Path(__file__).with_name("stage36_semantic_reference.py.txt").read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(src)}\0".encode()+src).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        ns={"__name__":"pinned","__file__":"stage36_semantic_reference.py.txt"};exec(compile(src,"ref","exec"),ns)
        for case,ref in fixture_module.OccupiedBridge().cases():
            for spec,expected in ((case,ref),(dict(case,building_id=case["building_id"]+":arbitrary-test"),None)):
                with self.subTest(id=spec["building_id"]),tempfile.TemporaryDirectory() as d:
                    out,reason=generate(spec,expected)
                    self.assertIsNotNone(out,reason)
                    repeat,_=generate(spec,expected)
                    for tier,cap in (("Near",2200),("Lite",733),("Far",150)):
                        recipe,report=out[tier]
                        self.assertLessEqual(report["triangles"],cap)
                        self.assertEqual(encode(recipe),encode(repeat[tier][0]))
                        path=Path(d)/"semantic.bin";oracle=ns["compile_case"](recipe["plan"],recipe,path)
                        check_lut(path.read_bytes(),recipe,oracle)
                        self.assertEqual(oracle["roof_color_linear"][3],.72)
                    self.assertLess(out["Lite"][1]["triangles"],out["Near"][1]["triangles"])
                    legacy,why=generate(spec,expected,version=1)
                    self.assertIsNotNone(legacy,why)
                    self.assertEqual(out["Near"][0]["plan"]["architecture"],legacy["Near"][0]["plan"]["architecture"])
                    self.assertEqual(out["Far"][1]["triangles"],legacy["Far"][1]["triangles"])
                    if spec["archetype"]=="modern_ribbon":self.assertTrue(any(x["role"]=="belt" for x in out["Near"][1]["details"]))
                    for q in out["Near"][1]["details"]:
                        if q["role"]=="equipment":self.assertTrue(q["anchor"]["roof_support"] and q["anchor"]["edge_aligned"])
                    print("A04_FINAL2_CPU",spec["building_id"],*[out[t][1]["triangles"] for t in ("Near","Lite","Far")],flush=True)
    def test_fallback(self):
        case,ref=next(fixture_module.OccupiedBridge().cases())
        for spec in (dict(case,party_edges=[(0,0)]),dict(case,roof="hip"),dict(case,geo={})):
            result,meta=dispatch(spec,lambda s:("common",s["building_id"]))
            self.assertEqual(result,("common",spec["building_id"]))
            self.assertEqual(meta["source"],"common")
            self.assertTrue(meta["reason"])
        self.assertIsNone(roof_prior(dict(case,geo={"observations_osm":{"roof:colour":"red"}})))
if __name__=="__main__":unittest.main()
