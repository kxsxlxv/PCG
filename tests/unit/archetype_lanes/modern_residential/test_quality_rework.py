"""Stage24 hosted CPU: actual shared compiler snapshot, two real occupied cases.
Additional synthetic safety checks do not claim new GIS observations."""
import hashlib,importlib.util,json,tempfile,unittest,warnings
from pathlib import Path
from copy import deepcopy
import numpy as np
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes,contact_review,TIERS
from shapely.geometry import Polygon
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
                    self.assertTrue(set(report["new_window_ids"])<=ids|{e["id"] for e in report["entries"]})
                warnings.warn(f"STAGE24_REAL {s['building_id']} new_aperture_ids={len(report['new_window_ids'])} entry_axes={len(report['entries'])}",UserWarning)
    def test_missing_context_rejected(self):
        with self.assertRaises(ValueError):repair_recipes({"use":"apartments"},{t:{} for t in TIERS})

    def test_partial_party_contact_never_becomes_permission(self):
        f=dict(start=[0.,0.],end=[20.,0.],length=20.)
        a=Polygon([(0.,-.5),(10.,-.5),(10.,0.),(0.,0.)])
        b=Polygon([(14.,-.5),(16.,-.5),(16.,0.),(14.,0.)])
        r=contact_review(f,[a,b])
        self.assertAlmostEqual(r["max_xy_contact_fraction"],.505,places=3)
        self.assertAlmostEqual(r["union_xy_contact_fraction"],.615,places=3)
        self.assertFalse(r["source_height_verified"])
        self.assertGreater(len(r["uncovered_intervals_m"]),0)

    def test_synthetic_narrow_bay_and_protected_entry(self):
        # Simplified synthetic wall records; not new GIS evidence.
        source=dict(building_id="synthetic",use="apartments",floors=3,eave_m=9.,
                    footprint=dict(exterior=[[0,0],[32,0],[32,8],[0,8]],holes=[]),obstacles=[])
        profile=dict(id="apartments",window_width=1.5,window_height=1.6,sill=.7,spacing=3.,margin=.4,door_width=1.35,door_height=2.2,recess=.15)
        def face(i,a,b,n,party=False,ops=()):
            return dict(id=f"synthetic:facade:0:{i}",start=a,end=b,outward=n,length=float(np.linalg.norm(np.asarray(b)-a)),party=party,courtyard=False,openings=list(ops))
        def win(floor,bay,c):
            return dict(id=f"synthetic:facade:0:0:window:{floor}:{bay}",role="window",floor=floor,u=c-.75,z=floor*3+.7,width=1.5,height=1.6,recess=.15)
        from pcg._grammar_bays import window_offsets
        centers=window_offsets(32,1.5,3.,.4)
        ops=[win(fl,i,c) for fl in range(3) for i,c in enumerate(centers)]
        # Keep a canonical centre door; discard any overlapping ground cell.
        door=dict(id="synthetic:facade:0:0:door",role="door",floor=0,u=15.3,z=.05,width=1.4,height=2.2,recess=.15)
        ops=[o for o in ops if o["floor"]!=0 or o["u"]+o["width"]<=15.2 or o["u"]>=16.8]+[door]
        fs=[face(0,[0.,0.],[32.,0.],[0.,-1.],ops=ops),
            face(1,[32.,0.],[32.,.96],[1.,0.]),
            face(2,[32.,.96],[32.,8.],[1.,0.],party=True)]
        plan=dict(id="synthetic",use="apartments",architecture=dict(profile=profile,floor_levels=[0.,3.,6.,9.],facades=fs),parts=[])
        old={t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}
        # Upper balcony access on one candidate bay in Near only. The new
        # entry must never use that bay as a staircase across LOD.
        blocked=old["Near"]["plan"]["architecture"]["facades"][0]["openings"]
        for o in blocked:
            if o["floor"]==1 and o["id"].endswith(":1"):o["role"]="balcony_door"
        fixed,r=repair_recipes(source,old)
        self.assertEqual(len(r["new_window_ids"]),3)
        self.assertGreater(len(r["entries"]),0)
        self.assertFalse(any(e["bay"]==1 for e in r["entries"]))
        for t in TIERS:
            fs=fixed[t]["plan"]["architecture"]["facades"]
            self.assertEqual(len(fs[1]["openings"]),3)
            self.assertEqual(fs[2]["openings"],[])
            self.assertTrue(fs[2]["party"])
            self.assertEqual(fixed[t]["plan"]["parts"],[])
