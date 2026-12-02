"""Run the actual shared export path on the OSM-only public subset.

No Blender or native runtime is invoked by these CPU tests.
"""
import json
from pathlib import Path
import math
import sys
import pytest
from stage35.archetype_dispatch import load_lane
from pcg.archetype_lanes.hotels import integration
from pcg._grammar_bays import window_offsets

ROOT = Path(__file__).resolve().parents[4]
# Match the real CLI entrypoint, whose script directory is on sys.path.
sys.path.insert(0, str(ROOT / "lab/stage35"))
from plan_export import export_plan
CASES = json.loads((ROOT / "lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("spec", CASES, ids=[x["building_id"] for x in CASES])
def test_real_adapter_export(spec):
    if spec["roof"] == "hip":
        # The shared hosted requirements omit the optional straight skeleton
        # solver required by this concave observed hip roof. Native pilot MUST
        # run it (no fallback or case exclusion). See coordination issue #1.
        pytest.importorskip("py_straight_skeleton", reason="shared optional roof solver missing from hosted CI")
    base = dict(spec)
    base.pop("archetype_lane")
    assert load_lane(base) is None
    assert load_lane(spec) is integration
    a, b = export_plan(base), export_plan(spec)
    assert export_plan(spec) == b
    assert a["shell"] == b["shell"]
    for k in ("footprint","geo","floors","top_m","eave_m","roof_actual","party_edges"):
        assert a[k] == b[k] == (spec[k] if k in spec else a[k])
    shell = sum(len(s["verts"])-2 for s in b["shell"]["surfaces"])
    assert shell <= 300
    for tier, modules, faces, cap in (
        ("Near",b["modules"],b["facades"],2200),
        ("Lite",b["lite_modules"],b["lite_facades"],733),
        ("Far",[],b["far_facades"],300)):
        assert shell + sum(m["tris"] for m in modules) <= cap
        assert all(not f["openings"] for f in faces if f["party"])
        for f in faces:
            p=f.get("profile",b["profile"])
            centers=window_offsets(f["length"],p["window_width"],p["spacing"],p["margin"])
            used=set()
            for o in f["openings"]:
                assert b["floor_levels"][o["floor"]]-1e-8 <= o["z"]
                assert o["z"]+o["height"] <= b["floor_levels"][o["floor"]+1]+1e-8
                if o["role"]=="door": continue
                assert centers
                i=min(range(len(centers)),key=lambda i:abs(centers[i]-o["u"]-o["width"]*.5))
                assert math.isclose(centers[i],o["u"]+o["width"]*.5,abs_tol=1e-6)
                assert (o["floor"],i) not in used
                used.add((o["floor"],i))
                if o["role"]=="balcony_door":
                    assert any(m.get("guard") and m["facade"]==f["id"] and
                               m["u"]<=o["u"] and m["U"]>=o["u"]+o["width"] and
                               abs(m["Z"]-o["z"])<.04 for m in modules)
    assert b["facades"] != a["facades"]
    assert {m["id"] for m in b["lite_modules"]} <= {m["id"] for m in b["modules"]}

def test_reject_wrong_lane():
    with pytest.raises(ValueError):
        load_lane(dict(CASES[0],use="house"))
