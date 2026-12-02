"""A07 registration smoke tests; these do not test industrial geometry."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("a07_ownership", ROOT / "automation/archetypes/check_ownership.py")
ownership = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ownership)


def test_industrial_power_registered_and_isolated():
    assert "industrial-power" in ownership.LANES
    prefixes, exact = ownership.allowed("PCG", "industrial-power")
    assert set(prefixes) == {
        "src/pcg/archetype_lanes/industrial_power/",
        "lab/stage35/archetype_lanes/industrial_power/",
        "tests/unit/archetype_lanes/industrial_power/",
        "reports/archetypes/industrial-power/",
    }
    assert exact == ()
    for foreign in ("src/pcg/geometry.py", "src/pcg/archetype_lanes/hotels/model.py", ".github/workflows/archetype-cpu.yml"):
        assert not any(foreign.startswith(p) for p in prefixes)


def test_native_owned_paths_are_isolated():
    prefixes, exact = ownership.allowed("RealCityPCG_Unigine", "industrial-power")
    assert set(prefixes) == {
        "automation/archetypes/industrial-power/",
        "materials/archetypes/industrial-power/",
        "docs/archetypes/results/industrial-power/",
    }
    assert exact == ("ci/archetypes/industrial-power/request.json",)
    for foreign in ("source/AppWorldLogic.cpp", "materials/stage36/weather.basemat", ".github/workflows/archetype-native.yml"):
        assert not any(foreign.startswith(p) for p in prefixes) and foreign not in exact
