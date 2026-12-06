import unittest
from pcg.archetype_lanes.modern_residential.material_lattice import compile_lattice,sample
from pcg import material_grammar as mg

class LatticeTest(unittest.TestCase):
    def fixture(self):
        p=dict(id="b",use="apartments",architecture=dict(floor_levels=[0.,3.,6.],profile=dict(window_width=1.,spacing=2.,margin=.5),
          facades=[dict(id="f",length=10.,party=False,openings=[])]))
        style=dict(family="ceramic",linear_rgb=[.6,.6,.6],roughness=.5,metallic=0.,condition=.1,provenance=dict(kind="reference_prior",reference="ref"))
        def a(f):return dict(finish=f,window_system="domestic",guard="none")
        i=dict(schema=mg.SCHEMA,building_id="b",footprint_digest="fixture",use="apartments",seed=1,styles={"base":style,"body":style},roof_finish="body",
               facades={"f":dict(default=a("body"),zones=[dict(id="base",role="base",rect=[0.,0.,10.,3.],assignment=a("base")),
               dict(id="block",role="vertical_block",rect=[0.,3.,5.,6.],assignment=a("base"))])})
        return dict(plan=p),i
    def test_uniform_and_packed(self):
        r,i=self.fixture();a=compile_lattice(r,i)
        self.assertEqual(a,compile_lattice(r,i))
        self.assertEqual(a["facades"]["f"]["floors"][0]["mode"],"uniform")
        self.assertEqual(a["facades"]["f"]["floors"][1]["mode"],"packed4")
        self.assertNotEqual(sample(a,"f",1,0),sample(a,"f",1,len(a["facades"]["f"]["bay_edges"])-2))
        self.assertFalse(a["renderer_active"])
    def test_identity(self):
        r,i=self.fixture();i["building_id"]="other"
        with self.assertRaises(ValueError):compile_lattice(r,i)
