"""Short candidate grammar + equipment + cutout contract (no Blender or GPU)."""
from pathlib import Path
import tempfile,json
import numpy as np
from native_reference import run
from native_cutout_masks import pattern,atlas,antenna_mips
from native_refinement import recipe
for v in (0,1):
    for lite in (False,True):
        parts=recipe("ac",v,(.76,.34,.50),lite,flush_ac=True)
        assert len(parts)==1 and parts[0][1]=="ac_body" and len(parts[0][2])==12
        assert np.min(parts[0][2][:,:,1])==0
base=pattern("roof",512);new=pattern("roof",512,True)
assert (new[:,:,3]>=128).mean()>(base[:,:,3]>=128).mean()*1.25
a0=atlas();a=atlas(True)
for k in range(4):
    y,x=divmod(k,4);s=np.s_[y*256:(y+1)*256,x*256:(x+1)*256,3]
    assert (a[s]>=128).mean()>(a0[s]>=128).mean()
rows=antenna_mips(a,True)
assert [len(x) for x in rows]==[1024,512,256,128,64,32,16,8,4,2,1]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/"candidate"
    run(root,stacked=True,full=True,editor_recovery=True)
    data=json.loads((root/"manifest.json").read_text())
    assert data["editor_recovery"] and not data["stage33_oracle_match"]
    assert len(data["cases"])==16
    for case in data["cases"]:
        assert 0<case["lite"]<=case["near"]<=1800
        assert not case["module_counts"].get("ref_projection")
        plan=json.loads((root/(case["id"]+".json")).read_text())
        for part in plan["parts"]:
            if part["role"]=="ac_front":
                uv=np.asarray(part["uv"])
                assert uv.shape==(2,3,2) and np.allclose(uv.min((0,1)),0.) and np.allclose(uv.max((0,1)),1.)
                assert len(part["triangles"])==2
        for module in plan["modules"]:
            if module["kind"] not in ("ac","facade_ac"):continue
            pp=[p for p in plan["parts"] if p["module"]==module["id"]]
            assert {p["role"] for p in pp}=={"ac_front","ac_case"},(module["id"],[p["role"] for p in pp])
            for lane in ("near","lite"):
                rows=[p for p in pp if p.get("near",True)] if lane=="near" else [p for p in pp if p["primary"]]
                assert sum(len(p["triangles"]) for p in rows)==12
    print("EDITOR_RECOVERY_GEOMETRY_PASS",sum(c["near"] for c in data["cases"]), "near triangles")
