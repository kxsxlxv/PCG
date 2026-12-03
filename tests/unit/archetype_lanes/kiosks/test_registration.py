"""A08 registration smoke tests; these do not test kiosk geometry."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("a08_ownership", ROOT / "automation/archetypes/check_ownership.py")
ownership = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ownership)


def test_kiosks_registered_and_isolated():
    assert "kiosks" in ownership.LANES
    prefixes, exact = ownership.allowed("PCG", "kiosks")
    assert set(prefixes) == {
        "src/pcg/archetype_lanes/kiosks/",
        "lab/stage35/archetype_lanes/kiosks/",
        "tests/unit/archetype_lanes/kiosks/",
        "reports/archetypes/kiosks/",
    }
    assert exact == ()
    for foreign in ("src/pcg/geometry.py", "src/pcg/archetype_lanes/hotels/model.py", ".github/workflows/archetype-cpu.yml"):
        assert not any(foreign.startswith(p) for p in prefixes)


def test_native_owned_paths_are_isolated():
    prefixes, exact = ownership.allowed("RealCityPCG_Unigine", "kiosks")
    assert set(prefixes) == {
        "automation/archetypes/kiosks/",
        "materials/archetypes/kiosks/",
        "docs/archetypes/results/kiosks/",
    }
    assert exact == ("ci/archetypes/kiosks/request.json",)
    for foreign in ("source/AppWorldLogic.cpp", "materials/stage36/weather.basemat", ".github/workflows/archetype-native.yml"):
        assert not any(foreign.startswith(p) for p in prefixes) and foreign not in exact
