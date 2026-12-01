"""Stage24 geometric hypotheses: no real-world approval or height evidence."""
import unittest
from pcg.archetype_lanes.modern_residential.owner_volume import reconcile
from pcg.archetype_lanes.modern_residential.occupied_export import manifold
def row(i,x0,y0,x1,y1,lo,hi):
    return dict(id=i,min_level=lo,top_level=hi,footprint=dict(exterior=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],holes=[]))
class OwnerVolume(unittest.TestCase):
    def test_nested_and_touching_parts_not_duplicate_shells(self):
        parts=[row("partA",0,0,6,8,10,19),row("partB",6,0,12,8,10,11)]
        for floors in (10,18):
            r=reconcile([row("parent",0,0,12,8,0,floors),*parts])
            self.assertEqual(r,reconcile([row("parent",0,0,12,8,0,floors),*parts]))
            self.assertEqual(r["source_ids"],["parent","partA","partB"])
            self.assertAlmostEqual(r["union_volume_m3"],manifold(r["triangles"]))
            self.assertFalse(r["production_eligible"])
            self.assertEqual(r["bands"][-1]["level_interval"],[18 if floors==18 else 11,19])
            self.assertLessEqual(r["triangle_count"],300)
            if floors==18:self.assertGreater(r["naive_overlap_volume_m3"],0)
            else:self.assertAlmostEqual(r["naive_overlap_volume_m3"],0)
    def test_overhang_and_courtyard(self):
        # Actual exposed underside must be present for an overhanging part.
        r=reconcile([row("base",0,0,10,10,0,2),row("upper",2,-2,8,8,2,4)])
        self.assertAlmostEqual(r["union_volume_m3"],960.)
        self.assertIn("base",r["roles"])
        self.assertTrue(any(all(v[2]==6 for v in t) and k=="base" for t,k in zip(r["triangles"],r["roles"])))
    def test_reject_gap_and_floating(self):
        with self.assertRaises(ValueError):reconcile([row("base",0,0,10,10,0,2),row("upper",20,20,30,30,2,4)])
        with self.assertRaises(ValueError):reconcile([row("base",0,0,10,10,0,2),row("upper",0,0,10,10,3,4)])
