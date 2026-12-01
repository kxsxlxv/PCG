"""Adapter metadata identity, explicit rejection, non-hardcoded synthetic cases."""
from copy import deepcopy
import json,unittest
from pathlib import Path
from pcg.archetype_lanes.modern_residential.release_adapter import prepare_release,APPEARANCE,MODERN_CONTROLS
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.final_release import build,eligibility,try_recipes
from pcg.archetype_lanes.modern_residential.occupied_export import tier_recipe,TIERS,encode

class ReleaseAdapter(unittest.TestCase):
    def cases(self):
        return json.loads(Path(__file__).with_name("occupied_real_cases.json").read_text())
    def test_metadata_and_fallback(self):
        s=self.cases()[0];out,c=build(s)
        original={t:tier_recipe(s,c,t) for t in TIERS}
        for t in TIERS:
            original[t]["plan"]["roof_appearance"]=dict(source="regional_design_prior",srgb=[.32,.34,.33],confidence=.4)
            original[t]["plan"]["building_condition"]=dict(construction_year=2017,confidence=.65)
            original[t]["plan"]["reference_year"]=2026
        before=deepcopy(original)
        a=prepare_release(s,original)
        self.assertIsNone(a["fallback_reason"])
        self.assertEqual(original,before)
        for t in TIERS:
            r=a["tiers"][t]["recipe"]
            for k in APPEARANCE:self.assertEqual(r["plan"].get(k),original[t]["plan"].get(k))
            self.assertEqual(a["tiers"][t]["blob"],compact_guard_cards(out[t])["blob"])
        self.assertEqual(a["material_controls"],MODERN_CONTROLS)
        s2=deepcopy(s);s2["geo"]["construction_year"]=1988
        self.assertEqual(prepare_release(s2,original)["fallback_reason"],"unverified_modern_year")
        s3=deepcopy(s);s3["geo"]["construction_year"]=2000
        self.assertEqual(prepare_release(s3,original)["fallback_reason"],"profile_age_or_levels")
        self.assertEqual(original,before)
    def test_synthetic_eligible_or_explicit_fallback(self):
        # Not new real OSM IDs. Geometry probes vary dimensions and section count.
        s=self.cases()[1]
        for i,(w,d,f) in enumerate(((30.,20.,12),(42.,24.,16),(55.,28.,20))):
            a=deepcopy(s);a.update(building_id=f"synthetic:release:{i}",floors=f,eave_m=f*3.,top_m=f*3.,obstacles=[])
            a["footprint"]=dict(exterior=[[0,0],[w,0],[w,d],[0,d]],holes=[])
            out,reason=try_recipes(a)
            if out is None:self.assertTrue(reason.startswith("geometry_or_budget:"))
            else:
                tiers,c=out
                self.assertEqual(c["sections"][0]["exterior"],a["footprint"]["exterior"])
                self.assertEqual(c["sections"][-1]["z1"],a["top_m"])
                self.assertEqual(len(c["sections"]),2)
                self.assertEqual(tiers["Far"]["blob"],encode(tier_recipe(a,c,"Far"))[0])
