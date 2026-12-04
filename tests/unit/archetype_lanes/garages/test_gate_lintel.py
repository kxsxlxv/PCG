"""Pinned real A05 receipt regression; module coordinates, not cooked meshes."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from pcg.archetype_lanes.garages import gate_lintel as l1
from pcg.archetype_lanes.garages.design import Gate

FIXTURE = Path(__file__).with_name("l1-attachment-fixture.json")


def case(u):
    gate = Gate(**u["gate"])
    front = tuple(map(int, gate.facade.rsplit(":",2)[1:]))
    f = SimpleNamespace(id=gate.facade, party=False, courtyard=False,
                        length=gate.u+gate.U, openings=())
    layout = SimpleNamespace(facades=(f,),floor_levels=(0.,u["eave"]))
    fp = SimpleNamespace(building_id=u["id"],digest=lambda:u["footprint_digest"])
    spec = dict(building_id=u["id"],use="garage",floors=u["floors"],roof=u["roof"],
                eave_m=u["eave"],top_m=u["top"],party_edges=u["party_edges"],
                geo={"observations_osm":u["source_tags"]})
    spec[l1.FLAG] = dict(l1.TOKEN)
    return spec,fp,layout,front,SimpleNamespace(shell=u["shell"]),u["roof"],(gate,),copy.deepcopy(u["modules"])


class LintelTests(unittest.TestCase):
    def setUp(self):
        self.units=json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_exact_pinned_cohort(self):
        self.assertEqual(len(self.units),22)
        changed=protected=0
        for u in self.units:
            with self.subTest(id=u["id"]):
                args=case(u)
                if u["shell"]=="metal":
                    with self.assertRaisesRegex(ValueError,"outside pinned scope"):
                        l1.apply(*args)
                    protected+=1
                    continue
                old=args[-1]
                before=copy.deepcopy(old)
                gates,mods=l1.apply(*args)
                self.assertEqual((gates,mods),l1.apply(*args))
                self.assertEqual(old,before)
                self.assertEqual(len(mods),12)
                self.assertEqual(sum(m!=o for m,o in zip(mods,old)),7)
                delta={"brick":.15,"concrete":.10}[u["shell"]]
                self.assertAlmostEqual(gates[0].Z, args[-2][0].Z-delta)
                self.assertAlmostEqual(mods[10]["Z"]-mods[10]["z"],.075+delta)
                for m,o in zip(mods,old):
                    self.assertEqual({k:v for k,v in m.items() if k not in ("z","Z")},
                                     {k:v for k,v in o.items() if k not in ("z","Z")})
                for i in (4,5,6,8,11):
                    self.assertEqual(mods[i],old[i])
                changed+=1
        self.assertEqual((changed,protected),(16,6))

    def test_reject_invalid_contracts(self):
        u=next(u for u in self.units if u["shell"]=="brick")
        mutations=[
            lambda a:a[0].pop(l1.FLAG),
            lambda a:a[0].update(top_m=2.8),
            lambda a:a[0].update(party_edges=[list(a[3])]),
            lambda a:setattr(a[1],"digest",lambda:"0"*64),
            lambda a:setattr(a[2].facades[0],"party",True),
            lambda a:setattr(a[2].facades[0],"length",.5),
            lambda a:a[-1].pop(),
            lambda a:a[-1][7].update(z=0.1),
            lambda a:a[-1][10].update(d1=.5),
        ]
        for mutate in mutations:
            args=case(u)
            mutate(args)
            with self.assertRaises(ValueError):
                l1.apply(*args)


if __name__=="__main__":
    unittest.main()
