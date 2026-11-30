"""Initial registration checks only, not a glazing optics test."""
import importlib.util
from pathlib import Path
import unittest

from pcg.material_grammar import USES, WINDOWS


class GlazingLaneRegistration(unittest.TestCase):
    def test_not_a_new_building_use(self):
        self.assertNotIn("glazing", USES)
        self.assertEqual(set(WINDOWS), USES)

    def test_owned_prefixes_only(self):
        root = Path(__file__).resolve().parents[4]
        spec = importlib.util.spec_from_file_location(
            "ownership", root / "automation/archetypes/check_ownership.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertIn("glazing", mod.LANES)
        for repo, forbidden, allowed in (
            ("PCG", "src/pcg/material_grammar.py",
             "src/pcg/archetype_lanes/glazing/example.py"),
            ("RealCityPCG_Unigine", "materials/stage36/weather.basemat",
             "materials/archetypes/glazing/example.basemat"),
        ):
            prefixes, exact = mod.allowed(repo, "glazing")
            permits = lambda path: path in exact or any(path.startswith(p) for p in prefixes)
            self.assertTrue(permits(allowed))
            self.assertFalse(permits(forbidden))


if __name__ == "__main__":
    unittest.main()
