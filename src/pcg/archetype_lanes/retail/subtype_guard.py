"""G5d research-only subtype guard. No default dispatch or GIS edits.

The immutable census provides dimensions and provenance, not surveyed typology.
A proposed alternative is not an accepted building or an observed subtype.
"""
from math import isfinite

N = "neighbourhood_retail"
LARGE = frozenset(("mall_service_box", "glass_shopping_centre",
                   "covered_shopping_gallery"))
EXPLICIT_LARGE = frozenset(("mall", "department_store", "supermarket"))


def propose(row):
    """Return a separate disposition; do not mutate the frozen row.

    Small inferred large-family cases are eligible for a neighbourhood
    A/B only if ordinary, level-compatible and without explicit larger-use
    tags. Narrow-only strips may be real galleries and need review.
    """
    old = row["inferred_subtype"]
    area, short = row["area_m2"], row["short_m"]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and isfinite(v) and v > 0 for v in (area, short)):
        raise ValueError("invalid dimensions")
    flags = tuple(k for k, condition in (("area_lt_100", area < 100),
                                         ("short_lt_5", short < 5)) if condition)
    if old not in LARGE or not flags:
        return old, "unchanged", ()
    status = row["status"]
    if status != "ordinary_candidate_plan_only":
        return old, "protected_or_fallback", flags
    if row["subtype_source"] != "retail_design_prior_not_observed":
        return old, "observed_or_unknown_provenance", flags
    tags = row["observed_osm"]
    if any(tags.get(k) in EXPLICIT_LARGE for k in ("shop", "building")):
        return old, "explicit_use_review", flags
    if area >= 100:
        return old, "narrow_strip_review", flags
    floors = row["floors"]
    if type(floors) is not int or not 1 <= floors <= 4 or short < 2.2:
        return old, "incompatible_neighbourhood_review", flags
    return N, "local_ab_only", flags
