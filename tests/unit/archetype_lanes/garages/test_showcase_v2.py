"""Actual A05 authored parking CPU exports, reachability and binary contracts."""
import json
from pathlib import Path
import tempfile
import unittest
from pcg.archetype_lanes.garages import showcase_v2 as s


class ShowcaseTests(unittest.TestCase):
    def test_domain_reachable(self):
        gates=s.gate_witnesses()
        self.assertEqual(len(gates),330)
        self.assertEqual(len(s.material_witnesses()),70)
        for g in gates:
            self.assertGreaterEqual(g["gate_width"],2.1)
            self.assertGreaterEqual(g["gate_height"],1.745)
            self.assertTrue(g["synthetic_id"].startswith("showcase:A05:"))

    def test_portable_parking(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"fresh"
            r=s.export(root)
            self.assertEqual(len(r["parking"]),15)
            ready=[x for x in r["parking"] if x["status"]=="research"]
            self.assertEqual(len(ready),15)
            self.assertEqual({(x["envelope"],x["roof"]) for x in ready},{("open","covered"),("open","open_top"),("closed","covered")})
            by_id={x["variant_id"]:x for x in ready}
            for size in ("low","typical","high"):
                a=by_id[f"parking-observed_open-open_top-v1-{size}"]
                b=by_id[f"parking-observed_open-open_top-v2-{size}"]
                self.assertEqual(a["actual_far"],1)
                self.assertEqual(b["actual_far"],1)
                for tier in s.TIERS:
                    for k in ("mesh","semantic"):
                        self.assertEqual(a["tiers"][tier][k]["sha256"],b["tiers"][tier][k]["sha256"])
            for x in ready:
                self.assertEqual(set(x["tiers"]),set(s.TIERS))
                for t in s.TIERS:
                    q=x["tiers"][t]
                    self.assertLessEqual(q["triangles"],300 if t=="Far" else 6000)
                    for k in ("mesh","semantic"):
                        raw=(root/q[k]["path"]).read_bytes()
                        self.assertEqual(s.sha(raw),q[k]["sha256"])
                        self.assertEqual(len(raw),q[k]["bytes"])
            self.assertEqual(len(json.loads((root/"report.json").read_text())["parking"]),15)
            with self.assertRaises(FileExistsError):s.export(root)

    def test_barrier_roundoff_not_relaxed_range(self):
        from pcg.archetype_lanes.garages.parking import structure
        fp=s.rect("showcase:barrier-boundary",14.4,14.4)
        for h in (.8,1.5):
            self.assertTrue(structure(fp,(0.,2.65,5.3,5.3+h),envelope="open",roof="open_top",tier="Lite",access=True))
        for h in (.8-1e-6,1.5+1e-6):
            with self.assertRaisesRegex(ValueError,"barrier height"):
                structure(fp,(0.,2.65,5.3,5.3+h),envelope="open",roof="open_top",tier="Lite",access=True)
