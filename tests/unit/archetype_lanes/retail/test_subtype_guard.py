"""G5d explicit research guard; no shared routing activation."""
import copy
import unittest

from pcg.archetype_lanes.retail.subtype_guard import N, propose


def sample(**overrides):
    row = dict(inferred_subtype="covered_shopping_gallery", area_m2=66,
               short_m=4, status="ordinary_candidate_plan_only",
               subtype_source="retail_design_prior_not_observed",
               observed_osm={"building": "retail", "shop": None}, floors=2)
    row.update(overrides)
    return row


class TestSubtypeGuard(unittest.TestCase):
    def test_small_inferred(self):
        for family in ("covered_shopping_gallery", "mall_service_box",
                       "glass_shopping_centre"):
            row = sample(inferred_subtype=family)
            before = copy.deepcopy(row)
            self.assertEqual(propose(row), (N, "local_ab_only",
                                            ("area_lt_100", "short_lt_5")))
            self.assertEqual(row, before)
            self.assertEqual(propose(row), propose(copy.deepcopy(row)))

    def test_explicit_tag_and_convenience(self):
        for key in ("building", "shop"):
            for tag in ("mall", "department_store", "supermarket"):
                self.assertEqual(propose(sample(observed_osm={key: tag}))[1],
                                 "explicit_use_review")
        self.assertEqual(propose(sample(observed_osm={"shop": "convenience"}))[0], N)

    def test_preserve_pins_and_fallbacks(self):
        for status in ("retained_native", "fallback_required", "unknown"):
            row = sample(status=status)
            self.assertEqual(propose(row)[:2],
                             (row["inferred_subtype"], "protected_or_fallback"))

    def test_strip_and_limits(self):
        self.assertEqual(propose(sample(area_m2=100))[1], "narrow_strip_review")
        self.assertEqual(propose(sample(short_m=2.19))[1],
                         "incompatible_neighbourhood_review")
        self.assertEqual(propose(sample(floors=5))[1], "incompatible_neighbourhood_review")
        self.assertEqual(propose(sample(area_m2=100, short_m=5))[1], "unchanged")
        self.assertEqual(propose(sample(inferred_subtype=N))[1], "unchanged")
        self.assertEqual(propose(sample(subtype_source="observed"))[1],
                         "observed_or_unknown_provenance")
        with self.assertRaises(ValueError):
            propose(sample(area_m2=float("nan")))


if __name__ == "__main__":
    unittest.main()
