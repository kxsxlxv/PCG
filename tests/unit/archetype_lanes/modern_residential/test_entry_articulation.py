"""Stage24 entry geometry: synthetic safety + actual common PCS1 compile."""
import unittest,json,tempfile,hashlib,importlib.util
from pathlib import Path
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.entry_articulation import add_canopies,box,TIERS
from pcg.archetype_lanes.modern_residential.occupied_export import manifold
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes

class EntryArticulation(unittest.TestCase):
    def fixture(self):
        src=dict(building_id="synthetic",use="apartments",floors=3,eave_m=9.,footprint=dict(exterior=[[0,0],[20,0],[20,8],[0,8]],holes=[]),obstacles=[])
        f=dict(id="synthetic:facade:0:0",start=[0.,0.],end=[20.,0.],length=20.,outward=[0.,-1.],party=False,courtyard=False,
               openings=[dict(id="entry",role="door",floor=0,u=9.3,z=.05,width=1.4,height=2.2,recess=.15)])
        plan=dict(id="synthetic",architecture=dict(floor_levels=[0.,3.,6.,9.],facades=[f]),parts=[])
        return src,{t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}
    def test_complete_geometry_and_no_far(self):
        s,r=self.fixture();base=deepcopy(r)
        a,report=add_canopies(s,r)
        self.assertEqual(r,base);self.assertEqual(report["triangles"],dict(Near=12,Lite=12,Far=0))
        self.assertEqual(a["Far"],r["Far"])
        self.assertEqual(a["Near"],a["Lite"])
        p=a["Near"]["plan"]["parts"][0]
        self.assertGreater(manifold(p["triangles"]),0.)
        self.assertEqual(len(p["triangles"]),12)
        self.assertEqual(a,add_canopies(s,r)[0])
        b,rep=add_canopies(s,r,dict(Near=11,Lite=11,Far=0))
        self.assertEqual(b,r)
        s["obstacles"]=[dict(exterior=[[9,-2],[11,-2],[11,0],[9,0]],holes=[])]
        self.assertEqual(add_canopies(s,r)[0],r)
    def test_actual_compiler(self):
        here=Path(__file__).parent;src=here/"pcs1_reference.py";raw=src.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("entry_ref",src)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        s=json.loads((here/"occupied_real_cases.json").read_text())[0]
        built,_=build(s)
        old={t:deepcopy(built["Far"]["recipe"]) for t in TIERS}
        # Synthetic reduced-detail tier set on actual archived outline;
        # ensures available headroom and no pre-existing entrance modules.
        fixed,rr=add_canopies(s,old)
        self.assertEqual(fixed["Far"],old["Far"])
        self.assertTrue(any(x["decision"]=="added" for x in rr["entries"]))
        with tempfile.TemporaryDirectory() as d:
            for t in TIERS:
                r=fixed[t];dst=Path(d)/f"{t}.pcs"
                compiler.compile_case(r["plan"],r,dst)
                first=dst.read_bytes();compiler.compile_case(r["plan"],r,dst)
                self.assertEqual(first,dst.read_bytes())
