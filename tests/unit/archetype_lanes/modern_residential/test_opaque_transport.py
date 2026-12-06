"""Synthetic exact legacy rows: codec tests, not native evidence."""
import copy
import unittest
from types import SimpleNamespace as NS
from pcg.archetype_lanes.modern_residential import opaque_transport as t


def fixture():
    fs=(NS(id="a",length=12.,party=False),NS(id="b",length=9.,party=True))
    layout=NS(building_id="x",footprint_digest="digest",floor_levels=(0.,3.,6.),facades=fs)
    styles={n:dict(family="ceramic",linear_rgb=c,roughness=.5,metallic=0.,condition=.1,
                   provenance=dict(kind="reference_prior",reference="test"))
            for n,c in (("body",[.7,.6,.5]),("base",[.2,.3,.4]))}
    def assignment(finish,party=False):
        return dict(finish=finish,window_system="none" if party else "domestic",guard="none")
    intent=dict(schema="pcg.material-grammar.v2",building_id="x",footprint_digest="digest",
        use="apartments",seed=42,styles=styles,roof_finish="body",
        facades={"a":dict(default=assignment("body"),zones=[dict(id="base",role="base",rect=[0,0,12,3],assignment=assignment("base"))]),
                 "b":dict(default=assignment("body",True),zones=[])})
    rows=[(1.125,0,2,4),(1,2,8,0),(12,42,-2,3),(12,0,42,6),
          (1.125,0,0,3),(0,2,14,0),(9,42,-2,3),(14,0,42,6),
          (1,1,3,2),(1,8,9,10),(1,4,3,5),(1,11,12,13),
          (0,3,0,0),(3,6,0,0),(0,3,0,0),(3,6,0,0),
          (-1,-1,-1,0),(0,0,0,0),(550055,1,1,0)]
    def pack(rows):
        return t.HEADER.pack(b"PCS1",256,1,len(rows),2)+b"".join(t.ROW.pack(*r) for r in rows)+bytes((256-len(rows))*16)
    return layout,intent,rows,pack


class OpaqueTransportTest(unittest.TestCase):
    def test_exact_diff_and_party_skip(self):
        layout,intent,rows,pack=fixture()
        blob=pack(rows)
        tagged,a=t.append_opaque(blob,layout,intent,{0:"a",1:"b"})
        decoded,k=t.read(tagged)
        self.assertEqual(k,2)
        self.assertEqual(a["changed_floor_rows"],[12,13])
        self.assertEqual(decoded[12],(0.,3.,t.MARKER,16.))
        self.assertEqual(decoded[16],(t.MAGIC,1.,6.,12.))
        self.assertEqual(decoded[19],(0.,0.,12.,3.))
        self.assertEqual(decoded[14:16],rows[14:16])
        self.assertEqual(decoded[-3:],rows[-3:])
        self.assertEqual(tagged,t.append_opaque(blob,layout,intent,{0:"a",1:"b"})[0])
        self.assertEqual(a["party_skipped"],1)

    def test_reject_legacy_conflicts(self):
        layout,intent,rows,pack=fixture()
        for i,replacement in ((12,(0,3,1,0)),(7,(12,0,42,6)),
                              (2,(12,42,-3,3)),(3,(12.5,0,42,6)),
                              (5,(1,2,8,0)),(18,(550055,0,1,0))):
            with self.subTest(i=i):
                bad=rows.copy();bad[i]=replacement
                with self.assertRaises(ValueError):
                    t.append_opaque(pack(bad),layout,intent,{0:"a",1:"b"})
        with self.assertRaises(ValueError):
            t.append_opaque(pack(rows),layout,intent,{0:"a",1:"a"})
        with self.assertRaises(ValueError):
            t.append_opaque(pack(rows),layout,intent,{0:"a"})
        with self.assertRaises(ValueError):
            t.append_opaque(pack(rows)[:-1],layout,intent,{0:"a",1:"b"})

    def test_reject_unsupported_styles_and_overlap(self):
        layout,intent,rows,pack=fixture()
        bad=copy.deepcopy(intent);bad["styles"]["body"]["family"]="clay_tile"
        with self.assertRaises(ValueError):
            t.append_opaque(pack(rows),layout,bad,{0:"a",1:"b"})
        bad=copy.deepcopy(intent);z=copy.deepcopy(bad["facades"]["a"]["zones"][0]);z["id"]="overlap"
        bad["facades"]["a"]["zones"].append(z)
        with self.assertRaises(ValueError):
            t.append_opaque(pack(rows),layout,bad,{0:"a",1:"b"})


if __name__=="__main__":
    unittest.main()
