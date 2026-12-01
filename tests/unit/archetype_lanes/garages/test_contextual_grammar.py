"""G1 row grammar contracts. Real row metadata from R2; baseline finish
inputs in these tests are explicit synthetic fixtures, not archived meshes."""
import json
from pathlib import Path
from dataclasses import replace
import pytest
from pcg.archetype_lanes.garages.contextual_grammar import BaselineFinish,plan_row,signature,WALL,ROOF

DATA=json.loads((Path(__file__).with_name("r2-observed-row-fixture.json")).read_text())
GROUPS=DATA["groups"]
def fixtures(group):
    return {u["id"]:BaselineFinish(u["id"],u["observed_levels"],"flat",
                "brick" if i%3 else "concrete",WALL["brick"][0] if i%3 else WALL["concrete"][0],
                ROOF["flat"][0],.58,.58,False,True,"fixture:"+u["id"])
            for i,u in enumerate(group["units"])}

@pytest.mark.parametrize("group",GROUPS)
def test_real_membership_and_deterministic_plan(group):
    f=fixtures(group)
    a=plan_row(group,f);b=plan_row(group,dict(reversed(list(f.items()))))
    assert a==b
    rev=dict(group,ids=list(reversed(group["ids"])),units=list(reversed(group["units"])))
    assert plan_row(rev,f,variant="local_repair")==plan_row(group,f,variant="local_repair")
    assert a["row_signature"]==signature(group["ids"])
    assert a["geometry_delta_requested"]==a["semantic_key_delta_requested"]==a["extra_draw_groups_requested"]==0
    assert not a["runtime_binding_verified"] and not a["artistic_accepted"]
    assert {v["wall_kind"] for v in a["units"].values()}=={a["wall_family"]}
    for u in group["units"]:
        x=a["units"][u["id"]];y=f[u["id"]]
        assert x["identity"]==y.identity and x["resolved_levels"]==y.resolved_levels and x["roof_shape"]==y.roof_shape
        assert x["facade_age"]==y.facade_age and x["roof_age"]==y.roof_age
        assert x["upper_zone_transport"]==("BLOCKED_PENDING_CONTRACT" if y.resolved_levels>1 else "NOT_NEEDED")
@pytest.mark.parametrize("group",GROUPS)
def test_repair_is_local_and_changes_no_wall_or_identity(group):
    f=fixtures(group);a=plan_row(group,f);b=plan_row(group,f,variant="local_repair")
    ids=[k for k in group["ids"] if b["units"][k]["repair_intent"]]
    assert len(ids)==(2 if len(f)>=9 else 1)
    idx=[group["ids"].index(k) for k in ids];assert max(idx)-min(idx)==len(idx)-1
    for k in group["ids"]:
        x,y=a["units"][k],b["units"][k]
        assert x["wall405"]==y["wall405"]
        assert x["identity"]==y["identity"] and x["roof_shape"]==y["roof_shape"]
        if k not in ids:assert x==y
        else:assert x["roof405"]!=y["roof405"]
def test_observed_roof_color_preserved():
    g=GROUPS[0];f=fixtures(g);k=g["ids"][0]
    f[k]=replace(f[k],observed_roof_color=True,roof_srgb=(.2,.3,.4))
    for variant in ("cohesive","local_repair"):
        assert plan_row(g,f,variant=variant)["units"][k]["roof_srgb"]==(.2,.3,.4)
def test_conflicting_material_and_geometry():
    g=GROUPS[0];f=fixtures(g)
    f={k:replace(v,wall_family_compatible=False) for k,v in f.items()}
    with pytest.raises(ValueError,match="compatibility"):plan_row(g,f)
    f=fixtures(g);k=g["ids"][0];f[k]=replace(f[k],resolved_levels=2)
    with pytest.raises(ValueError,match="observed levels"):plan_row(g,f)
def test_scope_and_signature():
    g=GROUPS[0];f=fixtures(g)
    with pytest.raises(ValueError,match="signature"):plan_row(dict(g,signature="0"*64),f)
    with pytest.raises(ValueError,match="unresolved"):plan_row(dict(g,category="uncertain_levels"),f)
    with pytest.raises(ValueError,match="membership"):plan_row(g,dict(list(f.items())[1:]))
