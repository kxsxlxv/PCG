"""Real audit-derived geometry fixtures; no runtime/semantic acceptance claimed."""
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from pcg.archetype_lanes.offices.occupied_lut_audit import check_lut
from pcg.archetype_lanes.offices.occupied_bridge import APPROVED,make_recipe,encode,readback,cook,require_case

class OccupiedBridge(unittest.TestCase):
    def cases(self):
        fixture=json.loads(Path(__file__).with_name("occupied-v5-reference.json").read_text())
        self.assertEqual({r["id"] for r in fixture["rows"]},set(APPROVED))
        for r in fixture["rows"]:
            ground=r["sections"][0]
            # Only audit-published fields reconstructed. Runtime preflight
            # uses full immutable resolved case list, never this test spec.
            case=dict(building_id=r["id"],use="office",archetype_lane="offices",
                      archetype=r["archetype"],floors=r["floors"],top_m=r["top_m"],
                      eave_m=r["top_m"],roof=r["roof"],observed_height=r["observed_height"],
                      party_edges=[],seed=3701,footprint=dict(exterior=ground["exterior"],holes=ground["holes"]),
                      geo=dict(floor_source=r["floor_source"],height_source=r["height_source"]))
            yield case,r
    def test_real_shell_readback(self):
        for case,ref in self.cases():
            for occupied in (False,True):
                with self.subTest(id=case["building_id"],occupied=occupied):
                    recipe,vol,n=make_recipe(case,ref,occupied)
                    blob=encode(recipe)
                    self.assertEqual(blob,encode(make_recipe(case,ref,occupied)[0]))
                    result=readback(blob,recipe,vol,n)
                    self.assertTrue(result["manifold"])
                    self.assertLessEqual(result["triangles"],300)
                    if occupied:self.assertEqual(result["triangles"],ref["triangles"])
                    with self.assertRaises((ValueError,struct.error)):readback(blob[:-4],recipe,vol,n)
                    with tempfile.TemporaryDirectory() as d:
                        path=Path(d)/"cook"
                        self.assertEqual(cook(case,ref,path,occupied),result)
                        self.assertEqual((path/"Near.pcgm").read_bytes(),(path/"Far.pcgm").read_bytes())
                        self.assertEqual((path/"Near.pcgm").read_bytes(),blob)
    def test_exact_pinned_shared_pcs1_roundtrip(self):
        # Read-only test fixture of exact UNIGINE compiler blob, NOT production
        # source, not a second implementation. Do not retain duplicate in merge.
        source=Path(__file__).with_name("stage36_semantic_reference.py.txt").read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(source)}\0".encode()+source).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        ns={"__name__":"a04_pinned_reference","__file__":"stage36_semantic_reference.py.txt"}
        exec(compile(source,"stage36_semantic_reference.py.txt","exec"),ns)
        for case,ref in self.cases():
            for occupied in (False,True):
                with self.subTest(id=case["building_id"],occupied=occupied), tempfile.TemporaryDirectory() as d:
                    recipe,vol,n=make_recipe(case,ref,occupied)
                    path=Path(d)/"semantic.bin"
                    report=ns["compile_case"](recipe["plan"],recipe,path)
                    data=path.read_bytes()
                    audit=check_lut(data,recipe,report)
                    self.assertGreater(audit["openings"],0)
                    self.assertEqual(audit["wall_keys"],len(recipe["plan"]["architecture"]["facades"]))
                    repeat=Path(d)/"repeat.bin"
                    ns["compile_case"](recipe["plan"],recipe,repeat)
                    self.assertEqual(data,repeat.read_bytes())
                    with self.assertRaises(ValueError):check_lut(data[:-4],recipe,report)
    def test_frozen_input_rejection(self):
        case,ref=next(self.cases())
        with self.assertRaises(ValueError):require_case(dict(case,top_m=case["top_m"]+.001),ref)
        with self.assertRaises(ValueError):require_case(dict(case,party_edges=[(0,0)]),ref)
        with self.assertRaises(ValueError):require_case(dict(case,building_id="osm:way:0"),ref)
import struct
if __name__=="__main__":unittest.main()
