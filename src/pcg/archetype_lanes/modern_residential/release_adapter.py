"""Production-integration-facing entry, conservative fallback. No dispatch edits."""
from copy import deepcopy
from .final_release import try_recipes
from .occupied_export import TIERS,require
from .guard_compact import compact_guard_cards

# Existing compiler metadata, not a lane-local semantic extension.
APPEARANCE=("roof_appearance","roof_color_srgb","building_condition","reference_year")
# Existing Mode57 controls, no new shader/semantic transport. Apply only to
# validated modern occupied materials; preserve common defaults on fallback.
MODERN_CONTROLS=dict(weathering_strength=.38,satellite_color_strength=1.,building_condition_strength=1.)

def prepare_release(spec, common_recipes):
    """Validated existing recipes per tier, including exact observed metadata.

    Returns {tiers, canonical, fallback_reason}; on unsupported/rejected input
    retains the original common recipes unchanged. The caller must compile
    accepted plan+keys using the actual current shared PCS1 compiler, and
    retain fallback on any shared compiler/renderer contract failure.
    This function does not mutate supplied recipes or switch renderer state.
    """
    if set(common_recipes)!=set(TIERS):
        raise ValueError("common generator must provide all three tiers")
    for tier in TIERS:
        p=common_recipes[tier]["plan"]
        require(p["id"]==spec["building_id"],"common recipe identity")
    result,reason=try_recipes(spec,common_recipes["Near"]["plan"])
    if reason:
        return dict(tiers=None,canonical=None,fallback_reason=reason)
    out,c=result
    for tier in TIERS:
        r=out[tier]["recipe"]["plan"]
        old=common_recipes[tier]["plan"]
        for k in APPEARANCE:
            if k in old:r[k]=deepcopy(old[k])
            else:r.pop(k,None)
    out={tier:compact_guard_cards(out[tier]) for tier in TIERS}
    return dict(tiers=out,canonical=c,fallback_reason=None,material_controls=deepcopy(MODERN_CONTROLS))
