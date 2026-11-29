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
    print("EDITOR_RECOVERY_GEOMETRY_PASS",sum(c["near"] for c in data["cases"]), "near triangles")
