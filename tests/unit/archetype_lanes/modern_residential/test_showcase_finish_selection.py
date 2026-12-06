"""A01 independent opaque finish selection: no geometry or optics mutation."""
from copy import deepcopy
import unittest
from pcg.adler import BY_ID
from pcg.archetypes import stable
from pcg.footprint import Footprint
from pcg.archetype_lanes.modern_residential import grammar, finish_design, material_lattice
from dataclasses import asdict


class ShowcaseFinishSelection(unittest.TestCase):
    def test_all_palettes_independent_of_architecture(self):
        count=0
        for profile, palettes in finish_design.PALETTES.items():
            a=BY_ID[profile]; floors=max(a.levels[0],8); seed=27
            fp=Footprint('synthetic:showcase:'+profile, [(-15,-10),(15,-10),(15,10),(-15,10)])
            layout,_,overrides=grammar.plan(fp,a,floors,3*floors,(),seed)
            before=deepcopy(layout)
            default=finish_design.author(layout,profile,seed,2026)
            explicit=finish_design.author(layout,profile,seed,2026,palette_index=stable(fp.building_id,seed,'a01-opaque-palette')%len(palettes),macro_phase=stable(fp.building_id,seed,'a01-macro-field')%2)
            self.assertEqual(default,explicit)
            faces=[dict(asdict(f),profile=asdict(overrides.get(f.id,layout.profile))) for f in layout.facades]
            recipe={'plan':{'id':fp.building_id,'use':'apartments','architecture':{'facades':faces,'floor_levels':list(layout.floor_levels),'profile':asdict(layout.profile)}}}
            old_windows=[(o.id,o.role,o.u,o.z,o.width,o.height) for f in layout.facades for o in f.openings]
            for i,palette in enumerate(palettes):
                for phase in (0,1):
                    result=finish_design.author(layout,profile,seed,2026,palette_index=i,macro_phase=phase)
                    self.assertEqual(result,finish_design.author(layout,profile,seed,2026,palette_index=i,macro_phase=phase))
                    self.assertEqual(result['seed'],seed)
                    for key,(family,rgb) in zip(('body','accent','base','crown'),palette):
                        self.assertEqual(result['styles'][key]['family'],family)
                        self.assertEqual(result['styles'][key]['linear_rgb'],finish_design._linear(rgb))
                    lattice=material_lattice.compile_lattice(recipe,result)
                    self.assertFalse(lattice['renderer_active'])
                    self.assertEqual(layout,before)
                    self.assertEqual(old_windows,[(o.id,o.role,o.u,o.z,o.width,o.height) for f in layout.facades for o in f.openings])
                    count+=1
            for invalid in (-1,len(palettes),True,1.0):
                with self.assertRaises(ValueError):
                    finish_design.author(layout,profile,seed,2026,palette_index=invalid)
            for invalid in (-1,2,True,0.5):
                with self.assertRaises(ValueError):
                    finish_design.author(layout,profile,seed,2026,macro_phase=invalid)
        self.assertEqual(count,42)


if __name__=='__main__':
    unittest.main()
