"""CPU-only common material-transport design, no shader ABI or activation.

Map existing canonical A01 style intent to the existing common metric
floor/bay lattice. No extra geometry, no new aperture roles. A renderer may
only apply the resulting styles to opaque wall pixels after approval of the
shared ABI, relocation, SDK and A06 protected-raster tests.
"""
from collections import Counter
import math
from pcg import material_grammar as mg
from pcg._grammar_bays import window_offsets

def compile_lattice(recipe,intent):
    p=recipe["plan"];arch=p["architecture"];levels=arch["floor_levels"]
    if p["id"]!=intent["building_id"] or p["use"]!="apartments" or intent["schema"]!=mg.SCHEMA:
        raise ValueError("material identity")
    if len(levels)<2 or any(a>=b for a,b in zip(levels,levels[1:])):
        raise ValueError("floor interval")
    faces={f["id"]:f for f in arch["facades"]}
    if set(faces)!=set(intent["facades"]) or len(faces)!=len(arch["facades"]):
        raise ValueError("facade identity")
    styles=sorted(intent["styles"]);ids={s:i for i,s in enumerate(styles)}
    # Local style IDs only; not a new binary semantic header.
    palette=[dict(id=s,style=intent["styles"][s]) for s in styles]
    rows={};used=Counter();uniform=0;variable=0;packed=0;cells=0
    for fid,f in sorted(faces.items()):
        L=float(f["length"]);pr=f.get("profile",arch["profile"])
        cc=[] if f["party"] else list(window_offsets(L,pr["window_width"],pr["spacing"],pr["margin"]))
        # Same shader bay partition; first/last cells cover edge piers.
        edges=[0.]+[(a+b)*.5 for a,b in zip(cc,cc[1:])]+[L]
        if not cc:cc=[L*.5]
        if len(edges)!=len(cc)+1 or any(a>=b for a,b in zip(edges,edges[1:])):
            raise ValueError("invalid bay lattice")
        lo,hi=f.get("floor_interval",(0,len(levels)-1))
        if not 0<=lo<hi<len(levels):raise ValueError("facade vertical span")
        byfloor=[]
        for j,(z,Z) in enumerate(zip(levels,levels[1:])):
            # Use canonical midpoint assignment; no interpolation across
            # architectural boundaries. Vertical edges snap to actual piers.
            vals=[ids[mg.assignment_at(intent,fid,(a+b)*.5,(z+Z)*.5)["finish"]] for a,b in zip(edges,edges[1:])]
            if f["party"] or not lo<=j<hi:
                vals=[ids[intent["facades"][fid]["default"]["finish"]]]*len(cc)
            for o in f["openings"]:
                if o["floor"]!=j:continue
                u,U=o["u"],o["u"]+o["width"]
                # Any style transition must lie on an opaque pier; an
                # ordinary window or a door that straddles a boundary is
                # not a reason to alter its rect or its optical material.
                for k,edge in enumerate(edges[1:-1],1):
                    if u+1e-6<edge<U-1e-6 and vals[k-1]!=vals[k]:
                        # Propagate the left style across this aperture;
                        # deterministic and bounded to the current floor.
                        vals[k]=vals[k-1]
            used.update(vals);cells+=len(vals)
            if len(set(vals))==1:
                byfloor.append(dict(mode="uniform",style=vals[0]));uniform+=1
            else:
                blocks=[vals[i:i+4] for i in range(0,len(vals),4)]
                blocks=[v+[v[-1]]*(4-len(v)) for v in blocks]
                byfloor.append(dict(mode="packed4",count=len(vals),values=blocks))
                variable+=1;packed+=len(blocks)
        rows[fid]=dict(bay_edges=edges,floor_span=[lo,hi],floors=byfloor)
    return dict(schema="a01.material-lattice.intent.v1",building_id=p["id"],intent_sha256=mg.digest(intent),
                palette=palette,facades=rows,usage=dict(cells=cells,uniform_rows=uniform,variable_rows=variable,packed_rows=packed,
                style_cells={styles[k]:v for k,v in sorted(used.items())},
                # Planning estimate: two RGBA32F texels per style and one
                # per packed group. Existing floor headers excluded.
                payload_estimate_bytes=(2*len(styles)+packed)*16),
                renderer_active=False)

def sample(lattice,fid,floor,bay):
    row=lattice["facades"][fid]["floors"][floor]
    if row["mode"]=="uniform":return row["style"]
    if not 0<=bay<row["count"]:raise ValueError("bay outside lattice")
    return row["values"][bay//4][bay%4]
