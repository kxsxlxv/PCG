"""Reference lane for native lab: canonical Stage33 geometry plus refinements.
The caller supplies the measured calibration and accepted module oracle.
No old GLB import or EGL renderer; native materials remain diagnostic.
"""
from pathlib import Path
import argparse, json, hashlib, sys
from dataclasses import asdict
from collections import Counter
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"src"))
from pcg.reference_grammar import build, baseline, RULES, MeasuredProfile
import unified_detail as detail
from native_refinement import refine
from native_balcony_stacks import optimize
from native_final_accessories import extend
from native_geometry_helpers import fixtures,swept_pipe,strip,quad,PERIOD

def dump(path,obj):
    path.write_text(json.dumps(obj,sort_keys=True,allow_nan=False,indent=1),encoding="utf-8")

def ac_surface_semantics(parts,walls):
    """Split only semantic keys, not topology; UV0 of the AC front is unit square."""
    result=[]
    for p in parts:
        if p["kind"] not in ("ac","facade_ac") or p["role"] not in ("ac","ac_ac_body","facade_ac_ac_body"):
            result.append(p);continue
        tri=np.asarray(p["triangles"],float)
        assert len(tri)==12,(p["module"],p["role"],len(tri))
        center=tri.reshape(-1,3).mean(0)
        def host_score(w):
            T=(np.asarray(w.end)-w.start)/w.length;N=np.asarray(w.outward)
            q=center[:2]-w.start;u=q@T
            return abs(q@N)+max(0.,-u,u-w.length)*10
        w=min(walls,key=lambda w:(host_score(w),w.id))
        N=np.r_[w.outward,0.]
        normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        normal/=np.linalg.norm(normal,axis=1)[:,None]
        front=normal@N>.9999
        assert front.sum()==2,(p["module"],"AC front must be one quad")
        distance=(tri[...,:2]-w.start)@np.asarray(w.outward)
        assert abs(distance.min())<3e-4 and distance.max()>.05,(p["module"],"AC is not flush")
        uv=np.asarray(p["uv"],float)
        q=uv[front];lo=q.min((0,1));hi=q.max((0,1))
        assert np.all(hi-lo>.05)
        # Keep same orientation as source UV0 for tangent-space normal map.
        q=(q-lo)/(hi-lo)
        assert np.allclose(q.min((0,1)),0.) and np.allclose(q.max((0,1)),1.)
        result.append(dict(p,role="ac_front",family="painted_trim",triangles=tri[front].tolist(),uv=q.tolist()))
        result.append(dict(p,role="ac_case",family="painted_trim",triangles=tri[~front].tolist(),uv=uv[~front].tolist()))
    return result

def run(out, calibration=None, stacked=False, full=False, editor_recovery=False):
    if full and not stacked:raise ValueError('full lane requires stacked balconies')
    out.mkdir(parents=True,exist_ok=False)
    profiles={}; oracle={}
    if calibration:
        source=json.loads(calibration.read_text(encoding="utf-8-sig"))
        profiles={x["building"]:MeasuredProfile(**x["profile"]) for x in source["calibration"]}
        oracle=source.get("oracle",{})
        if len(profiles)!=10: raise ValueError("Expected 10 calibrated profiles")
    cases=[]
    for variant in (0,1):
        for s in fixtures(variant):
            f=s["footprint"]; bid=f.building_id
            # Isolated review fixtures have no actual adjoining buildings.
            # Production callers must still pass real GIS party edges explicitly.
            kw=dict(roof=s["roof"],eave=s["eave"],party_edges=() if editor_recovery else s["party"])
            v,ref=build(f,s["rule"],s["floors"],s["top"],volume=True,measured=profiles.get(bid),flush_facades=editor_recovery,**kw)
            base=baseline(f,RULES[s["rule"]],s["floors"],s["top"],**kw)
            assert v.mass.shell==base.mass.shell and v.plan.footprint_digest==f.digest()
            assert v.mass.actual_roof==s["roof"] and v.eave_m==s["eave"] and v.top_m==s["top"]
            record=dict(id=s["id"],footprint=asdict(f),decision=v.decision(),architecture=asdict(v.plan),
                        offset=s["offset"],source_constraints=kw,reference_grammar=ref.canonical())
            if editor_recovery:record["editor_recovery"]=True
            q=detail.plan(record,swept_pipe,(f,v),ref,efficient=True)
            parts=[]
            def emit(module,kind,role,family,tri,primary,uv=None):
                tri=np.asarray(tri,dtype=np.float64).reshape(-1,3,3)
                assert np.isfinite(tri).all()
                n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
                assert np.all(np.linalg.norm(n,axis=1)>1e-9)
                if uv is None:
                    # Metric local face U/Z; horizontal surfaces use XY.
                    rows=[]
                    for t,z in zip(tri,n):
                        if abs(z[2])/np.linalg.norm(z)>.5: rows.append(t[:,:2])
                        else:
                            tangent=np.array([-z[1],z[0],0.])
                            tangent/=np.linalg.norm(tangent)
                            rows.append(np.c_[t@tangent,t[:,2]])
                    uv=np.array(rows)
                parts.append(dict(module=module,kind=kind,role=role,family=family,
                                  primary=primary,triangles=tri.tolist(),uv=np.asarray(uv).reshape(-1,3,2).tolist()))
            shell=v.mass.shell
            sv=np.array(shell.vertices)
            roles={x.id:x.role for x in shell.surfaces}
            for sid,ids in shell.triangles():
                role=roles[sid]
                emit(sid,"shell",role,v.archetype.wall if role=="wall" else "roof",sv[list(ids)],True)
            modules=[]
            for m in q["modules"]:
                before=len(parts)
                for role,family,t in m.geometry: emit(m.id,m.kind,role,family,t,m.primary)
                for kind,path,h,closed in m.cuts:
                    verts,uv,faces,_=strip(path,h,PERIOD[kind],closed)
                    emit(m.id,m.kind,"cutout_"+kind,"painted_rail",verts[faces],m.primary,uv[faces])
                if m.antenna:
                    anchor,direction,k=m.antenna;verts,uv,faces=quad(anchor,direction,k)
                    emit(m.id,m.kind,"cutout_antenna","painted_rail",verts[faces],m.primary,uv[faces])
                assert sum(len(p["triangles"]) for p in parts[before:])==m.triangles
                modules.append(dict(id=m.id,kind=m.kind,primary=m.primary,anchor=m.anchor,triangles=m.triangles))
            near=sum(len(p["triangles"]) for p in parts);lite=sum(len(p["triangles"]) for p in parts if p["primary"])
            assert (near,lite)==(q["near"],q["lite"]) and 0<lite<=near<=1800
            near,lite,refinement=refine(record,q,ref,parts,modules,emit)
            opening_count=sum(len(w.openings) for w in v.plan.facades)
            module_rows=sorted((m["id"],m["kind"],m["triangles"],m.get("lite_triangles",m["triangles"] if m["primary"] else 0)) for m in modules)
            module_sha=hashlib.sha256(json.dumps(module_rows,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
            if oracle and not editor_recovery:
                expected=oracle[s["id"]]
                assert [near,lite,opening_count,len(modules),module_sha]==expected,(s["id"],[near,lite,opening_count,len(modules),module_sha],expected)
            # Facade-relative camera: choose the facade with most semantic openings,
            # then longest length, excluding party/courtyard faces.
            facade=max((w for w in v.plan.facades if not w.party and not w.courtyard),
                       key=lambda w:(len(w.openings),w.length,w.id))
            direction=list(facade.outward)
            anchors={o.id for w in v.plan.facades for o in w.openings if o.role=="balcony_door"}
            assert {m["anchor"] for m in modules if m["anchor"]}==anchors
            record["pairs"]=q["pairs"]
            stack_report=None
            if stacked:
                near,lite,stack_report=optimize(record,v,parts,modules,"retrofit" if v.archetype.id=="panel_slab" else "uniform")
            accessory_report=None
            if full:
                near,lite,accessory_report=extend(record,v,ref,parts,modules,emit)
            if editor_recovery:
                parts=ac_surface_semantics(parts,v.plan.facades)
                assert near==sum(len(p["triangles"]) for p in parts if p.get("near",True))
                assert lite==sum(len(p["triangles"]) for p in parts if p["primary"])
                assert not ref.projections
                assert not any(p["role"].startswith("ref_projection") or "ac_support" in p["role"] or p["role"] in ("belt","plinth") for p in parts)
                for w in v.plan.facades:
                    if not w.party and not w.courtyard and w.length>=max(8.,.4*max(f.length for f in v.plan.facades if not f.courtyard)):
                        assert w.openings,(s["id"],w.id,"unexpected blind long facade")
            candidate_rows=sorted((m["id"],m["kind"],m["triangles"],m.get("lite_triangles",m["triangles"] if m["primary"] else 0)) for m in modules)
            candidate_sha=hashlib.sha256(json.dumps(candidate_rows,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
            record.update(parts=parts,modules=modules,pairs=q["pairs"],rejected=q["rejected"],near=near,lite=lite,
                          calibrated=bid in profiles,placement_checks=q["checks"],refinement=refinement,camera_outward=direction,baseline_module_sha256=module_sha,module_sha256=candidate_sha,balcony_stacks=stack_report,final_accessories=accessory_report)
            dump(out/(s["id"]+".json"),record)
            cases.append(dict(id=s["id"],building=bid,near=near,lite=lite,calibrated=bid in profiles,
                              module_counts=dict(Counter(m["kind"] for m in modules)),
                              balcony_anchors=len(anchors),opening_count=sum(len(w.openings) for w in v.plan.facades),
                              placement_checks=q["checks"],refinement=refinement,camera_outward=direction,baseline_module_sha256=module_sha,module_sha256=candidate_sha,balcony_stacks={k:v for k,v in stack_report.items() if k!='rows'} if stack_report else None,final_accessories=accessory_report))
    assert len(cases)==16
    if calibration: assert sum(x["calibrated"] for x in cases)==10
    dump(out/"manifest.json",dict(schema="pcg.native-reference.v1",cases=cases,calibrated=bool(calibration),
         calibration_sha256=hashlib.sha256(calibration.read_bytes()).hexdigest() if calibration else None,
         stage33_oracle_match=bool(oracle) and not editor_recovery,editor_recovery=editor_recovery,stacked_balconies=stacked,full_accessories=full,
         limitations=["Stage28 efficient planner and Stage29 geometry recipes; native facade ABI not transferred",
                      "cutout UV preserved; native alpha material not yet validated",
                      "diagnostic material mapping only; no native facade shader"]))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--calibration",type=Path)
    p.add_argument("--stacked-balconies",action="store_true")
    p.add_argument("--full-accessories",action="store_true")
    p.add_argument("--editor-recovery",action="store_true",help="opt-in flush facade candidate; does not change frozen oracle")
    a=p.parse_args();run(a.out,a.calibration,a.stacked_balconies,a.full_accessories,a.editor_recovery)
