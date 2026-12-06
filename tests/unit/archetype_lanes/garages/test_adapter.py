"""Actual frozen OSM outlines, through the coordinator's public adapter path."""
import copy
import json
import math
from pathlib import Path
import unittest
from shapely.geometry import Polygon
from stage35.adler_plan import export_adler
from stage35.plan_export import skeleton_roof_shell


def export_plan(spec):
    # adler_generate.py normally places lab/stage35 on sys.path; use the
    # identical shared export function directly under PYTHONPATH=src:lab.
    return export_adler(spec, skeleton_roof_shell)
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages import integration, design


CASES=Path(__file__).resolve().parents[4]/"lab/stage35/archetype_lanes/garages/pilot-cases.json"


class AdapterTests(unittest.TestCase):
    def test_real_cases_through_export(self):
        rows=json.loads(CASES.read_text(encoding="utf-8"))
        self.assertEqual(len(rows),6)
        self.assertEqual(len({r["building_id"] for r in rows}),6)
        for spec in rows:
            with self.subTest(id=spec["building_id"]):
                legacy=dict(spec)
                del legacy["archetype_lane"]
                a=export_plan(legacy)
                b=export_plan(spec)
                self.assertEqual(b,export_plan(spec))
                for k in ("geo","footprint","seed","floors","top_m","eave_m","roof","roof_actual","shell"):
                    self.assertEqual(a[k],b[k],k)
                self.assertEqual(b["archetype_lane"],"garages")
                self.assertEqual(b["budget"],600)
                self.assertEqual(b["lite_budget"],200)
                self.assertTrue(math.isclose(b["floor_levels"][-1],spec["eave_m"]))
                for facades in ("facades","lite_facades","far_facades"):
                    for fc in b[facades]:
                        self.assertFalse(fc["party"] and fc["openings"])
                        self.assertTrue(all(o["role"]!="door" and o["floor"]>0 for o in fc["openings"]))
                near={m["id"] for m in b["modules"] if m["kind"]=="garage_row"}
                lite={m["id"] for m in b["lite_modules"] if m["kind"]=="garage_row"}
                self.assertTrue(near)
                self.assertTrue(all(m["material"]=="concrete" for m in b["modules"] if m["kind"]=="garage_row"))
                self.assertEqual(near,lite)
                self.assertFalse(any(m["kind"]=="stair" for m in b["modules"]))
                f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"]["holes"])
                d=integration._design(spec,f)
                layout,front,_=integration.plan(spec,f,integration.resolve(spec,f),tuple(map(tuple,spec["party_edges"])))
                gs=design.gates(f,layout,front,d,spec["seed"],spec["geo"]["construction_year"])
                self.assertEqual(len(near),len(gs))
                faces={fc.id:fc for fc in layout.facades}
                occupied=[]
                for m in b["modules"]:
                    fc=faces[m["facade"]]
                    self.assertFalse(fc.party)
                    q=Polygon([fc.point(u,0,-v)[:2] for u,v in ((m["u"],m["d0"]),(m["U"],m["d0"]),(m["U"],m["d1"]),(m["u"],m["d1"]))])
                    self.assertLess(q.intersection(f.polygon()).area,1e-6)
                    for obstacle in spec["obstacles"]:
                        self.assertLess(q.intersection(Polygon(obstacle["exterior"],obstacle["holes"])).area,1e-6)
                    for other,z,Z in occupied:
                        if min(Z,m["Z"])-max(z,m["z"])>1e-7:
                            self.assertLess(q.intersection(other).area,1e-6,(m["id"],"module overlap"))
                    occupied.append((q,m["z"],m["Z"]))
                shell_cost=sum(len(s["verts"])-2 for s in b["shell"]["surfaces"])
                self.assertLessEqual(shell_cost+sum(m["tris"] for m in b["modules"]),600)
                self.assertLessEqual(shell_cost+sum(m["tris"] for m in b["lite_modules"]),200)

    def test_paired_front_no_default_and_wrong_scope(self):
        spec=json.loads(CASES.read_text(encoding="utf-8"))[0]
        fp=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"]["holes"])
        self.assertIsNone(integration._paired_front(spec,fp))
        original=export_plan(spec)
        self.assertEqual(original,export_plan(spec))
        spec["a05_paired_front_v1"]={"audit":46839178896,"edge":[0,1]}
        with self.assertRaisesRegex(ValueError,"outside approved scope"):
            export_plan(spec)
        spec["building_id"]="osm:way:1264980545"
        with self.assertRaisesRegex(ValueError,"exact audited input mismatch"):
            export_plan(spec)

    def test_parking_cannot_use_solid_shell(self):
        spec=json.loads(CASES.read_text(encoding="utf-8"))[0]
        for tags in ({"building":"parking","parking":"multi-storey"},{"building":"garage","parking":"surface"},{"building":"garage","building:part":"yes"}):
            s=copy.deepcopy(spec)
            s["geo"]["observations_osm"]=tags
            with self.assertRaises(ValueError):
                export_plan(s)


if __name__=="__main__":
    unittest.main()
