"""Pilot02 exact-subset Far economics; real audit-derived geometry only."""
import hashlib
import tempfile
import unittest
from pathlib import Path
import numpy as np
import test_occupied_bridge as fixture_module
from pcg.archetype_lanes.offices.occupied_pilot02 import build as original
from pcg.archetype_lanes.offices.occupied_economy_far import build,FAR_CAP
from pcg.archetype_lanes.offices.occupied_bridge import encode
from pcg.archetype_lanes.offices.occupied_lut_audit import check_lut

class EconomyFar(unittest.TestCase):
    def test_exact_subset_and_original_semantics(self):
        src=Path(__file__).with_name("stage36_semantic_reference.py.txt").read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(src)}\0".encode()+src).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        ns={"__name__":"pinned","__file__":"stage36_semantic_reference.py.txt"};exec(compile(src,"ref","exec"),ns)
        wanted={"osm:way:112288889":112,"osm:way:209058989":144,"osm:way:53293152":104}
        def compile_recipe(recipe,path):
            oracle=ns["compile_case"](recipe["plan"],recipe,path)
            data=path.read_bytes();check_lut(data,recipe,oracle)
            return data
        def wall_records(data,recipe):
            a=np.frombuffer(data,dtype="<f4",offset=20).reshape(-1,4)
            r={}
            for i,k in enumerate(recipe["keys"]):
                if k[1]!="wall":continue
                h0,h1,h2,h3=a[4*i:4*i+4]
                bays,nf,start,door=map(int,h1);f=int(h3[0])
                # Absolute storage offsets may be relocated by the unchanged
                # compiler after removing detail keys. Compare record VALUES.
                ext_len=int(a[f+nf,3])
                r[k]=(h0.tobytes(),h1[:2].tobytes(),h2.tobytes(),h3[1:].tobytes(),
                      a[start:start+2*bays*nf].tobytes(),a[door:door+2].tobytes() if door else None,
                      a[f:f+nf+ext_len].tobytes())
            return r
        for case,ref in fixture_module.OccupiedBridge().cases():
            bid=case["building_id"]
            with self.subTest(id=bid),tempfile.TemporaryDirectory() as d:
                path=Path(d)/"semantic.bin"
                for tier in ("Near","Lite"):
                    a,ar=original(case,ref,tier);b,br=build(case,ref,tier)
                    self.assertEqual(ar,br)
                    self.assertEqual(encode(a),encode(b))
                    self.assertEqual(compile_recipe(a,path),compile_recipe(b,path))
                a,ar=original(case,ref,"Far");b,br=build(case,ref,"Far")
                self.assertEqual(br["triangles"],wanted[bid])
                self.assertLessEqual(br["triangles"],FAR_CAP)
                self.assertEqual(a["plan"]["architecture"],b["plan"]["architecture"])
                self.assertEqual([x for x in a["plan"]["parts"] if x["kind"]=="shell"],[x for x in b["plan"]["parts"] if x["kind"]=="shell"])
                self.assertTrue(all(x in a["plan"]["parts"] for x in b["plan"]["parts"]))
                self.assertTrue(all(x["priority"]==0 or x["role"]=="parapet" for x in br["details"]))
                self.assertEqual(br["complete_lower_coping_retained"],bid=="osm:way:209058989")
                self.assertEqual(encode(b),encode(build(case,ref,"Far")[0]))
                self.assertEqual(wall_records(compile_recipe(a,path),a),wall_records(compile_recipe(b,path),b))
                print("A04_ECONOMY_FAR",bid,ar["triangles"],br["triangles"],br["aperture_count"],flush=True)
if __name__=="__main__":unittest.main()
