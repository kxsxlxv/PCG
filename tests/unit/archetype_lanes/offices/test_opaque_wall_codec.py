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
import test_occupied_bridge as fixture_module

class OpaqueWallCodec(unittest.TestCase):
    def test_party_and_courtyard_untouched(self):
        from collections import defaultdict
        from dataclasses import asdict
        from pcg.footprint import Footprint
        from pcg.massing import _flat
        from pcg.archetype_lanes.offices import grammar as g
        from pcg.archetype_lanes.offices.occupied_bridge import part
        case=dict(building_id="synthetic:opaque-office",archetype="office_stone_grid",
            use="office",archetype_lane="offices",floors=5,eave_m=18.,top_m=18.,
            roof="flat",seed=3701,party_edges=[(0,0)],geo={"construction_year":2005},
            footprint={"exterior":[(0,0),(40,0),(40,30),(0,30)],"holes":[[(10,10),(10,20),(20,20),(20,10)]]})
        fp=Footprint(case["building_id"],**case["footprint"])
        layout,_,overrides=g.plan(fp,g.BY_ID[case["archetype"]],5,18.,case["party_edges"],case["seed"])
        fs=[dict(asdict(f),profile=asdict(overrides.get(f.id,layout.profile))) for f in layout.facades]
        bywall={f["id"].replace(":facade:",":wall:"):f for f in fs}
        shell=_flat(fp,18.)
        roles={s.id:s.role for s in shell.surfaces};groups=defaultdict(list)
        for sid,ids in shell.triangles():
            role=roles[sid];key=sid if role=="wall" else sid.rsplit(":",1)[0]
            groups[(key,role)].append(tuple(shell.vertices[i] for i in ids))
        parts=[part(mid,role,ts,bywall.get(mid)) for (mid,role),ts in sorted(groups.items())]
        recipe=dict(plan=dict(id=case["building_id"],use="office",decision={"archetype":{"id":case["archetype"]},"actual_roof":"flat"},
            architecture=dict(facades=fs,profile=asdict(layout.profile),floor_levels=layout.floor_levels),parts=parts),
            keys=sorted((p["module"],p["role"],-1) for p in parts))
        src=Path(__file__).with_name("stage36_semantic_reference.py.txt").read_bytes()
        ns={"__name__":"a04_pinned_reference","__file__":"stage36_semantic_reference.py.txt"}
        exec(compile(src,"stage36_semantic_reference.py.txt","exec"),ns)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"semantic.bin";ns["compile_case"](recipe["plan"],recipe,path);original=path.read_bytes()
            tagged,report=tag_wall(original,original,recipe,case)
            a=np.frombuffer(original,dtype="<f4",offset=20).reshape(-1,4)
            b=np.frombuffer(tagged,dtype="<f4",offset=20).reshape(-1,4)
            excluded=eligible=0
            for i,(mid,role,_) in enumerate(recipe["keys"]):
                if role!="wall":continue
                f=bywall[mid];base=int(a[4*i+3,0])
                if f["party"] or f["courtyard"]:
                    excluded+=1;self.assertTrue(np.array_equal(a[base:base+5],b[base:base+5]))
                else:
                    eligible+=1;self.assertTrue(np.all(b[base:base+5,2]==30))
            self.assertEqual(excluded,5);self.assertEqual(eligible,3)
            # Forged pointer alias must fail even if bytes are incorrectly supplied twice.
            corrupt=a.copy();wall_indices=[i for i,k in enumerate(recipe["keys"]) if k[1]=="wall"]
            corrupt[4*wall_indices[1]+3,0]=corrupt[4*wall_indices[0]+3,0]
            bad=original[:20]+corrupt.tobytes()
            with self.assertRaises(ValueError):tag_wall(bad,bad,recipe,case)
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
        for case,ref in fixture_module.OccupiedBridge().cases():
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
