import copy
import unittest
from pcg.architecture import plan_facades, PROFILES
from pcg.footprint import Footprint
from pcg.material_grammar import SCHEMA, canonicalize, digest, assignment_at


class MaterialGrammarTests(unittest.TestCase):
    def setUp(self):
        f = Footprint("real-contract-test-synthetic", ((0,0),(12,0),(12,8),(0,8)))
        self.layout = plan_facades(f, 9, 3, PROFILES["office"], party_edges=((0,1),))
        self.fid = next(f.id for f in self.layout.facades if not f.party)
        self.party = next(f.id for f in self.layout.facades if f.party)
        def style(family, rgb):
            return dict(family=family, linear_rgb=rgb, roughness=.5, metallic=0,
                        condition=.2, provenance=dict(kind="inferred", reference="synthetic test"))
        def assignment(finish, window="none"):
            return dict(finish=finish, window_system=window, guard="none")
        self.base = dict(schema=SCHEMA, building_id=self.layout.building_id,
                         footprint_digest=self.layout.footprint_digest, use="office", seed=17,
                         styles={"body": style("stone", [.6,.5,.4]),
                                 "accent": style("composite", [.2,.3,.4]),
                                 "roof": style("membrane", [.3,.3,.3])},
                         facades={f.id: dict(default=assignment("body", "none" if f.party else "office_punched"),
                                             zones=[]) for f in self.layout.facades},
                         roof_finish="roof")
        self.base["facades"][self.fid]["zones"] = [
            dict(id="crown", role="crown", rect=[0,6,2,9],
                 assignment=assignment("accent", "curtain_wall")),
            dict(id="base", role="base", rect=[0,0,2,3],
                 assignment=assignment("accent", "storefront"))]

    def norm(self, v=None):
        return canonicalize(self.base if v is None else v, self.layout, "office")

    def test_order_and_lod_identity(self):
        a = self.norm()
        b = copy.deepcopy(self.base)
        b["styles"] = dict(reversed(list(b["styles"].items())))
        b["facades"] = dict(reversed(list(b["facades"].items())))
        b["facades"][self.fid]["zones"].reverse()
        self.assertEqual(a, self.norm(b))
        self.assertEqual(digest(a), digest(self.norm(b)))
        # Identical intent, no tier input. Different mesh tessellation cannot
        # affect the sample at a fixed metric point.
        self.assertEqual([assignment_at(a,self.fid,1,7) for _ in ("Near","Lite","Far")],
                         [dict(finish="accent",window_system="curtain_wall",guard="none")]*3)

    def test_metric_boundary_and_default(self):
        a = self.norm()
        self.assertEqual(assignment_at(a,self.fid,1,2)["finish"],"accent")
        self.assertEqual(assignment_at(a,self.fid,2,2)["finish"],"body")
        self.assertEqual(assignment_at(a,self.fid,1,3)["finish"],"body")
        self.assertEqual(assignment_at(a,self.fid,1,6)["finish"],"accent")

    def test_no_alias_mutation(self):
        a = self.norm()
        old = digest(a)
        self.base["styles"]["body"]["linear_rgb"][0] = .1
        assignment_at(a,self.fid,1,2)["finish"] = "other"
        self.assertEqual(digest(a),old)

    def test_invalid_identity_and_fields(self):
        for key,value in (("schema","v1"),("building_id","other"),("footprint_digest","wrong"),
                          ("seed",True),("seed",2**64),("use","retail"),("roof_finish","unknown")):
            with self.subTest(key=key):
                b=copy.deepcopy(self.base); b[key]=value
                with self.assertRaises(ValueError): self.norm(b)
        b=copy.deepcopy(self.base); b["tier"]="Far"
        with self.assertRaises(ValueError): self.norm(b)

    def test_bad_material_values(self):
        for key,value in (("linear_rgb",[0,float("nan"),1]),("roughness",1.01),
                          ("condition",-1),("metallic",True),("family","magic"),
                          ("provenance",{"kind":"measured","reference":"test"})):
            with self.subTest(key=key):
                b=copy.deepcopy(self.base); b["styles"]["body"][key]=value
                with self.assertRaises(ValueError): self.norm(b)

    def test_party_and_commercial_windows(self):
        for fid,window in ((self.party,"curtain_wall"),(self.fid,"domestic"),(self.fid,"opaque_gate")):
            b=copy.deepcopy(self.base); b["facades"][fid]["default"]["window_system"]=window
            with self.assertRaises(ValueError): self.norm(b)
        b=copy.deepcopy(self.base); b["facades"][self.party]["default"]["guard"]="glass"
        with self.assertRaises(ValueError): self.norm(b)

    def test_invalid_zone_geometry(self):
        for rect in ([0,0,3,7],[-1,0,2,3],[0,0,100,3],[0,0,2,10],[2,0,2,3],[0,0,2,float("inf")]):
            with self.subTest(rect=rect):
                b=copy.deepcopy(self.base); b["facades"][self.fid]["zones"][1]["rect"]=rect
                with self.assertRaises(ValueError): self.norm(b)
        b=copy.deepcopy(self.base); b["facades"][self.fid]["zones"][1]["id"]="crown"
        with self.assertRaises(ValueError): self.norm(b)
        b=copy.deepcopy(self.base); del b["facades"][self.fid]
        with self.assertRaises(ValueError): self.norm(b)

    def test_adjacent_zones_allowed(self):
        b=copy.deepcopy(self.base)
        b["facades"][self.fid]["zones"][1]["rect"]=[0,0,2,6]
        self.assertEqual(len(self.norm(b)["facades"][self.fid]["zones"]),2)

    def test_all_lane_window_systems_and_gate_role(self):
        for use,window in (("apartments","domestic"),("hotel","hotel_guest"),
                           ("retail","storefront"),("office","office_punched"),
                           ("garage","opaque_gate")):
            b=copy.deepcopy(self.base); b["use"]=use
            for fid,row in b["facades"].items():
                row["zones"]=[]
                row["default"]["window_system"]="none" if fid==self.party else window
            if use=="garage":
                b["facades"][self.fid]["zones"]=[dict(id="gate",role="gate",rect=[0,0,2,3],
                    assignment=dict(finish="accent",window_system="opaque_gate",guard="none"))]
            self.assertEqual(canonicalize(b,self.layout,use)["use"],use)

if __name__ == "__main__":
    unittest.main()
