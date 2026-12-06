"""Stage24 partial-contact option: synthetic only, no GIS approval implied."""
import unittest,hashlib,importlib.util,json,tempfile,struct
from pathlib import Path
import numpy as np
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.partial_contact import assess,apply
from pcg.archetype_lanes.modern_residential.quality_rework import TIERS,rectangle
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.occupied_export import encode

class PartialContact(unittest.TestCase):
    def fixture(self):
        src=dict(building_id="synthetic:party",use="apartments",floors=3,eave_m=9.,
                 obstacles=[dict(exterior=[[0,-3],[18,-3],[18,0],[0,0]],holes=[])])
        f=dict(id="synthetic:party:facade:0:0",start=[0.,0.],end=[32.,0.],length=32.,outward=[0.,-1.],party=True,courtyard=False,openings=[])
        profile=dict(id="apartments",window_width=1.5,window_height=1.6,sill=.7,spacing=3.,margin=.4,door_width=1.35,door_height=2.2,recess=.15)
        plan=dict(id=src["building_id"],use="apartments",architecture=dict(profile=profile,floor_levels=[0.,3.,6.,9.],facades=[f]),parts=[])
        return src,{t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}
    def test_explicit_partial_only(self):
        s,r=self.fixture();old=deepcopy(r)
        a=assess(s,r)[0]
        self.assertGreater(a["union_xy_contact_fraction"],.45)
        self.assertEqual(a["decision"],"partial_contact_candidate")
        self.assertEqual(apply(s,r,{}),(r,[]))
        with self.assertRaises(ValueError):apply(s,r,{a["facade"]:"wrong"})
        fixed,report=apply(s,r,{a["facade"]:a["contact_fingerprint"]})
        self.assertEqual(r,old)
        self.assertGreater(report[0]["new_windows"],0)
        for t in TIERS:
            f=fixed[t]["plan"]["architecture"]["facades"][0]
            self.assertFalse(f["party"])
            self.assertTrue(f["stage24_partial_contact"]["source_party"])
            self.assertTrue(all(o["u"]>=18.75-1e-6 and o["role"]=="window" for o in f["openings"]))
            self.assertEqual(f["openings"],fixed["Near"]["plan"]["architecture"]["facades"][0]["openings"])
        self.assertEqual(fixed,apply(s,r,{a["facade"]:a["contact_fingerprint"]})[0])
    def test_complete_contact_and_unknown_context_rejected(self):
        s,r=self.fixture();s["obstacles"][0]["exterior"]=[[0,-3],[32,-3],[32,0],[0,0]]
        a=assess(s,r)[0]
        self.assertEqual(a["decision"],"retain_whole_wall")
        with self.assertRaises(ValueError):apply(s,r,{a["facade"]:a["contact_fingerprint"]})
        del s["obstacles"]
        with self.assertRaises(ValueError):assess(s,r)

    def test_actual_compiler_and_mesh_invariance(self):
        # Real archived contour, deliberately SYNTHETIC contact scenario.
        # This is not a new measured neighboring building or approval.
        here=Path(__file__).parent
        src=here/"pcs1_reference.py";raw=src.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("partial_ref",src)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        s=json.loads((here/"occupied_real_cases.json").read_text())[0]
        built,_=build(s);base=deepcopy(built["Far"]["recipe"])
        fs=base["plan"]["architecture"]["facades"]
        f=max((f for f in fs if f["floor_interval"][0]==0 and not f["party"]),key=lambda f:f["length"])
        f["party"]=True;f["openings"]=[]
        L=f["length"];ob=rectangle(f,0.,L*.52,-.01,2.)
        s["obstacles"]=[dict(exterior=list(ob.exterior.coords)[:-1],holes=[])]
        s["party_edges"]=[(0,int(f["id"].rsplit(":",1)[1]))]
        r={t:deepcopy(base) for t in TIERS}
        a=next(x for x in assess(s,r) if x["facade"]==f["id"])
        self.assertEqual(a["decision"],"partial_contact_candidate")
        fixed,report=apply(s,r,{f["id"]:a["contact_fingerprint"]})
        self.assertGreater(report[0]["new_windows"],0)
        self.assertEqual(encode(base)[0],encode(fixed["Near"])[0])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"candidate.pcs"
            for t in TIERS:
                recipe=fixed[t];compiler.compile_case(recipe["plan"],recipe,out)
                blob=out.read_bytes()
                if t=="Near":first=blob
                else:self.assertEqual(blob,first)
            magic,w,h,n,k=struct.unpack_from("<4sIIII",first)
            self.assertEqual(magic,b"PCS1")
            table=np.frombuffer(first,dtype="<f4",offset=20).reshape(-1,4)
            mid=f["id"].replace(":facade:",":wall:")
            i=[tuple(k) for k in base["keys"]].index((mid,"wall",-1))
            bays,nf,ptr,door=map(int,table[4*i+1])
            self.assertEqual(door,0)
            rows=[table[j:j+2] for j in range(ptr,ptr+2*bays*nf,2) if table[j+1,0]==1.]
            self.assertEqual(len(rows),report[0]["new_windows"])
            self.assertTrue(all(float(row[0,0])>=L*.52+.65-1e-4 for row in rows))
            self.assertEqual(len({int(row[1,2]) for row in rows}),len(rows))
        changed=deepcopy(s);changed["obstacles"].append(dict(exterior=[[100,100],[101,100],[101,101],[100,101]],holes=[]))
        with self.assertRaises(ValueError):apply(changed,r,{f["id"]:a["contact_fingerprint"]})
