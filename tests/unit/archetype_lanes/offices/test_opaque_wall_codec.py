"""CPU-only approved private opaque wall marker regression."""
import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
import numpy as np
from pcg.archetype_lanes.offices.occupied_bridge import make_recipe
from pcg.archetype_lanes.offices.opaque_wall_codec import tag_wall,rgb24
from test_occupied_bridge import OccupiedBridge

class OpaqueWallCodec(unittest.TestCase):
    def test_exact_rgb24(self):
        self.assertEqual(rgb24([0.,0.,0.]),0)
        self.assertEqual(rgb24([1.,1.,1.]),16777215)
        self.assertEqual(rgb24([1.,0.,0.]),16711680)
        with self.assertRaises(ValueError):rgb24([float("nan"),0,0])
    def test_original_shared_compiler_tag_diff(self):
        src=Path(__file__).with_name("stage36_semantic_reference.py.txt").read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(src)}\0".encode()+src).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        ns={"__name__":"a04_pinned_reference","__file__":"stage36_semantic_reference.py.txt"}
        exec(compile(src,"stage36_semantic_reference.py.txt","exec"),ns)
        for case,ref in OccupiedBridge().cases():
            recipe,vol,n=make_recipe(case,ref,False)
            with self.subTest(id=case["building_id"]),tempfile.TemporaryDirectory() as d:
                path=Path(d)/"semantic.bin";ns["compile_case"](recipe["plan"],recipe,path);original=path.read_bytes()
                tagged,report=tag_wall(original,original,recipe,case)
                self.assertGreater(report["tagged_floor_rows"],0)
                self.assertFalse(report["roof_marker"])
                self.assertEqual(original[:20],tagged[:20])
                a=np.frombuffer(original,dtype="<f4",offset=20).reshape(-1,4)
                b=np.frombuffer(tagged,dtype="<f4",offset=20).reshape(-1,4)
                diffs=np.argwhere(a!=b)
                self.assertEqual(set(diffs[:,0]),set(report["modified_texels"]))
                self.assertTrue(set(diffs[:,1])<={2,3})
                self.assertEqual(tag_wall(original,original,recipe,case),(tagged,report))
                with self.assertRaises(ValueError):tag_wall(tagged,original,recipe,case)
                with self.assertRaises(ValueError):tag_wall(tagged,tagged,recipe,case)
                with self.assertRaises(ValueError):tag_wall(original,original,recipe,dict(case,office_control=True))
                with self.assertRaises(ValueError):tag_wall(original,original,recipe,dict(case,occupied_research=True))
                with self.assertRaises(ValueError):tag_wall(original,original,recipe,dict(case,party_edges=[(0,0)]))
if __name__=="__main__":unittest.main()
