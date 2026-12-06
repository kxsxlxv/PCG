"""PCG36 semantic texture compiler: frozen PCG2 layout IDs, exact opening rectangles.
No geometry changes. Float32 RGBA texels, nearest/Load; prototype per-building LUT.
Walls: bounded regular bay lookup + explicit floor levels and ground-door exception.
Glazing: explicit slab/envelope intervals with a stable room and style per floor.
"""
import json,sys,struct,hashlib,math
from pathlib import Path
from collections import defaultdict
import numpy as np
W=256
HSTRIDE=4
GUARD=.025
ROLE={"window":1,"balcony_door":2,"door":3}
STYLES=("painted_metal_red","painted_metal_brown","white_siding","timber_frame","white_pvc")
def seed(s):return int.from_bytes(hashlib.sha256(s.encode()).digest()[:3],"little")
def condition_record(value,reference_year=2026):
    """Normalized deterioration (0=low, 1=high), not chronological age.
    Explicit observed condition wins. Dates are heuristic fallback, separate
    facade/roof repairs; missing channels preserve procedural age (-1).
    """
    if value is None:return [-1.,-1.,-1.,0.]
    def year(key):
        v=value.get(key)
        if v is None:return None
        if isinstance(v,bool) or not isinstance(v,int) or not 1000<=v<=reference_year:
            raise ValueError("Invalid "+key)
        return v
    built=year("construction_year");general=year("last_renovation_year")
    facade=year("facade_renovation_year");roof=year("roof_renovation_year")
    if built is not None and any(v is not None and v<built for v in (general,facade,roof)):
        raise ValueError("Renovation precedes construction")
    def latest(*years):
        return max((y for y in years if y is not None),default=None)
    def score(y,period):
        return -1. if y is None else min(.95,.12+.83*(reference_year-y)/period)
    def explicit(key,fallback):
        v=value.get(key)
        if v is None:return fallback
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1:
            raise ValueError("Invalid "+key)
        return float(v)
    common=explicit("weathering",None)
    a=explicit("facade_weathering",common if common is not None else score(latest(built,general,facade),55.))
    b=explicit("roof_weathering",common if common is not None else score(latest(built,general,roof),35.))
    d=explicit("detail_weathering",common if common is not None else score(latest(built,general,facade),50.))
    confidence=explicit("confidence",1. if common is not None or any(k in value for k in ("facade_weathering","roof_weathering","detail_weathering")) else .65)
    return [a,b,d,confidence]
def roof_color_record(value):
    """External contract: normalized sRGB estimate, optional confidence 0..1.
    Input must already exclude shadows and be radiometrically corrected.
    No observation => alpha zero, not a black roof.
    """
    if value is None:return [0.,0.,0.,0.]
    rgb=np.asarray(value["srgb"],dtype=float)
    a=float(value.get("confidence",1.))
    if rgb.shape!=(3,) or not np.isfinite(rgb).all() or np.any((rgb<0)|(rgb>1)) or not math.isfinite(a) or not 0<=a<=1:
        raise ValueError("Invalid roof_color_srgb record")
    linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    return [*linear.tolist(),a]

# Compact backwards-compatible opening metadata: bit 0 stairwell, bits
# 1..4 topology, bits 5..6 material, bit 7 mirrored. All exact in float32.
WINDOW_NAMES={1:"T01",2:"T02",3:"T03",4:"P01",5:"P02",6:"P03",7:"P04",8:"B01",9:"B02",10:"B03",11:"single"}
def window_code(plan,f,o,stair=False):
    if o["role"]!="window":return int(stair)
    w,h=float(o["width"]),float(o["height"])
    archetype=plan["decision"]["archetype"]["id"]
    # One stable repair group per adjacent pair of bays on the same floor.
    bay=round((o["u"]+w*.5)/max(.1,plan["architecture"]["profile"]["spacing"]))
    group=seed(f'{plan["id"]}|{f["id"]}|{o["floor"]}|{bay//2}|repair')
    section=seed(f'{plan["id"]}|{f["id"]}|section')
    legacy=(group%100)<(46 if archetype in ("walkup","walkup_sections","pitched_residential","masonry_walkup") or "walkup" in plan["id"] or "pitched" in plan["id"] else 24)
    if "office" in plan["id"] or "industrial" in plan["id"] or stair:legacy=False
    glazed=((plan.get("annex_mass") or {}).get("glazed_veranda") or {})
    veranda=o["id"] in glazed.get("openings",[])
    modern=archetype in {"cantilever_villa","terrace_house"} or veranda
    history=plan.get("evolution") or {}
    if history and not modern and not stair:
        phase=history["phase"]
        axis=int(np.argmax(np.abs(f["outward"])))
        side=axis*2+int(f["outward"][axis]<0)
        renewed=phase=="facade_renewal" or (phase=="partial_renewal" and (side==history["renewal_side"] or (o["floor"]==0 and group%100<45)))
        legacy=not renewed and (group%100<68 if phase in ("original","roof_renewal") else group%100<55)
    if modern:legacy=False
    if w<.88 or h<.85:top=11 # compact service/attic opening cannot fit a transom
    elif veranda:
        top=6 if w>=1.62 else 4 # wide enclosed veranda panes
    elif modern and w>=2.4 and h>=2.2:
        # Broad fixed central pane with two narrow side lights; no legacy transom.
        top=6
    elif legacy:
        pool=[2]
        if w>=1.05 and h>=1.10:pool+=[3]
        if w>=1.15 and h>=1.25 and ("walkup" in plan["id"] or "pitched" in plan["id"]):pool+=[1]
        top=pool[(group//100+section)%len(pool)]
    else:
        pool=[4,5]
        if w>=1.62:pool+=[6]
        if h>=1.15:pool+=[7]
        top=pool[(group//100+section)%len(pool)]
    material=1 if modern else (2 if group%5 else 3) if legacy else (1 if group%13==0 else 0)
    return int(stair)+2*top+32*material+128*((group//10000)%2)

def balcony_code(plan,row):
    g=seed(plan["id"]+"|"+str(row["room_id"])+"|balcony")
    style=row["style"]
    old=style=="timber_frame" or g%100<18
    top=8 if old else (10 if g%3==0 else 9)
    material=3 if old else 0
    return STYLES.index(style)+1+8*top+128*material+512*int(top==10 and g%4==0)

def window_cells(top,w,h,mirror=False):
    """CPU partition oracle: exact, nonoverlapping pane rectangles before profiles."""
    if top==11:return [(0,0,w,h)]
    split=(.66 if top in (2,5) else .5)
    if mirror:split=1-split
    xs=[0,w*split,w] if top!=6 else [0,w*.30,w*.70,w]
    rows=[]
    for i,(a,b) in enumerate(zip(xs,xs[1:])):
        ys=[0,h]
        if top==1:ys=[0,h/3,h*2/3,h]
        elif top in (3,7):ys=[0,h*.76,h]
        elif top==2 and (i==0 if mirror else i==1):ys=[0,h*.73,h]
        rows.extend((a,c,b,d) for c,d in zip(ys,ys[1:]))
    return rows

def night_occupied(value,communal=False):
    return int(value)%100 >= (25 if communal else 64)

def skey(p):return (p.get("stack_id",p["module"]),p["role"],p.get("face",-1))
def centers(length,width,spacing,margin):
    usable=length-2*margin
    if usable<width:return []
    n=max(1,int((usable+spacing-width)//spacing))
    start=(length-((n-1)*spacing+width))/2+width/2
    return [start+i*spacing for i in range(n)]
def inside(points,rect):
    x,y=points.T
    return (x>=rect[0])&(x<rect[2])&(y>=rect[1])&(y<rect[3])
def building_roof_axis(plan):
    """Deterministic longitudinal axis from the longest exterior facade."""
    facades=plan.get("architecture",{}).get("facades",[])
    candidates=[]
    for f in facades:
        if f.get("courtyard",False):continue
        d=np.asarray(f["end"],float)[:2]-np.asarray(f["start"],float)[:2]
        length=float(np.linalg.norm(d))
        if length<1e-8:continue
        d/=length
        if d[0]<-1e-8 or (abs(d[0])<=1e-8 and d[1]<0):d=-d
        candidates.append((length,float(d[0]),float(d[1])))
    if not candidates:return np.array([1.,0.,0.])
    _,x,y=max(candidates)
    return np.array([x,y,0.])

def roof_frame(parts,building_seed,anchor=None,flat_axis=None):
    # Recover a metric tangent plane from the actual source geometry and its UV0,
    # including the common XY-projected sloping roof. Never change mesh UV0.
    p=np.concatenate([np.asarray(v["triangles"],float).reshape(-1,3) for v in parts])
    uv=np.concatenate([np.asarray(v["uv"],float).reshape(-1,2) for v in parts])
    t=p.reshape(-1,3,3)
    ns=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    ns/=np.linalg.norm(ns,axis=1)[:,None]
    n=ns[0]
    if n[2]<=.05 or np.max(np.linalg.norm(ns-n,axis=1))>1e-4:return None
    if np.max(np.abs((p-p[0])@n))>1e-4:return None
    # For sloping planes y ascends the actual slope; x follows eaves.
    # Horizontal planes share the longitudinal building axis and phase.
    y=np.array([0.,0.,1.])-n*n[2]
    if np.linalg.norm(y)<1e-5:
        x=np.array([1.,0.,0.]) if flat_axis is None else np.asarray(flat_axis,float)
        x=x-n*np.dot(x,n);x/=np.linalg.norm(x)
        y=np.cross(n,x);y/=np.linalg.norm(y)
    else:
        y/=np.linalg.norm(y)
        x=np.cross(y,n);x/=np.linalg.norm(x)
    origin=p.mean(axis=0) if anchor is None else np.asarray(anchor,float)
    # Anchor in local building space; a plane-relative phase is deterministic.
    target=(p-origin)@np.column_stack((x,y))
    design=np.c_[uv,np.ones(len(uv))]
    m,_,rank,_=np.linalg.lstsq(design,target,rcond=None)
    if rank!=3 or np.max(np.abs(design@m-target))>1e-4:return None
    P,_,rank,_=np.linalg.lstsq(design,p-origin,rcond=None)
    if rank!=3:return None
    tangent=P[0]/np.linalg.norm(P[0])
    binormal=P[1]-tangent*np.dot(P[1],tangent)
    binormal/=np.linalg.norm(binormal)
    # Metric-space detail normal to the existing tangent/binormal basis.
    B=np.array([[x@tangent,y@tangent],[x@binormal,y@binormal]])
    assert np.max(np.abs(B@B.T-np.eye(2)))<1e-4
    return [[3,m[0,0],m[1,0],m[2,0]],[m[0,1],m[1,1],m[2,1],n[2]],
            [B[0,0],B[0,1],B[1,0],B[1,1]],[building_seed,0,0,0]]

def accessory_roof_frames(parts,building_seed,flat_axis=None):
    """UV0 is XY on these upward-facing detail triangles. Keep the original
    mesh and semantic keys; select the metric plane by UV triangle membership.
    Record stride: UV A/B, UV C, affine U, affine V, tangent basis."""
    triangles=[];rows=[]
    def cross(a,b):return float(a[0]*b[1]-a[1]*b[0])
    for part in parts:
        for tri,uv in zip(part["triangles"],part["uv"],strict=True):
            p=np.asarray(tri,float);q=np.asarray(uv,float)
            n=np.cross(p[1]-p[0],p[2]-p[0]);n/=np.linalg.norm(n)
            assert n[2]>.5 and np.max(np.abs(q-p[:,:2]))<1e-5
            frame=roof_frame([dict(triangles=[tri],uv=[uv])],building_seed,anchor=[0.,0.,0.],flat_axis=flat_axis)
            assert frame is not None
            q=np.asarray(q,np.float32)
            assert abs(cross(q[1]-q[0],q[2]-q[0]))>1e-7
            triangles.append(q)
            rows.extend([q[:2].reshape(-1).tolist(),[float(q[2,0]),float(q[2,1]),0.,0.],*frame[:3]])
    assert 0<len(triangles)<=64,("accessory roof triangle lookup budget",len(triangles))
    # Independent centroid membership oracle. UV overlap cannot select an
    # arbitrary slope; fail rather than claiming a correct metric frame.
    for i,tri in enumerate(triangles):
        p=tri.mean(axis=0)
        hits=[]
        for j,q in enumerate(triangles):
            a,b,c=q
            den=cross(b-a,c-a)
            u=cross(p-a,c-a)/den
            v=cross(b-a,p-a)/den
            if min(u,v,1-u-v)>=-1e-5:hits.append(j)
        assert hits==[i],("ambiguous accessory UV centroid",i,hits)
    return rows,len(triangles)

def roof_junctions(keys,parts,data):
    """Extract paired non-coplanar shell edges. Ignore triangulation diagonals.
    Per plane lists are shared by all coplanar semantic keys. 2 texels per edge:
    endpoints in metric coordinates; type (+1 convex, -1 concave).
    Exact edge matching only; unmatched/T-junction edges are not fabricated."""
    planes=defaultdict(list);edges=defaultdict(list)
    for i,k in enumerate(keys):
        if data[4*i][0]!=3:continue
        for part in parts[k]:
            for tri in part["triangles"]:
                p=np.asarray(tri,float)
                n=np.cross(p[1]-p[0],p[2]-p[0]);n/=np.linalg.norm(n)
                if n[2]>.99999:continue
                plane=tuple(np.round(np.r_[n,p[0]@n],5))
                planes[plane].append(i)
                for j in range(3):
                    a,b,c=p[j],p[(j+1)%3],p[(j+2)%3]
                    ek=tuple(sorted((tuple(np.round(a,6)),tuple(np.round(b,6)))))
                    edges[ek].append((plane,n,a,b,c))
    segments=defaultdict(list);convex=concave=coplanar=unmatched=0
    for ek,rows in sorted(edges.items()):
        if len(rows)!=2:
            unmatched+=1;continue
        a,b=rows
        if a[0]==b[0]:
            coplanar+=1;continue
        if abs(a[1]@b[1]-1)<1e-6:continue
        h=float((b[4]-a[2])@a[1])
        if abs(h)<1e-7:continue
        typ=-1 if h>0 else 1
        assert typ*(float((a[4]-b[2])@b[1]))<1e-6
        convex+=typ==1;concave+=typ==-1
        for plane,n,p,q,_ in rows:
            y=np.array([0.,0.,1.])-n*n[2];y/=np.linalg.norm(y)
            x=np.cross(y,n);x/=np.linalg.norm(x)
            uv=np.asarray([p,q])@np.column_stack((x,y))
            assert np.linalg.norm(uv[1]-uv[0])>1e-6
            segments[plane].extend([uv.reshape(-1).tolist(),[typ,0,0,0]])
    max_edges=0
    for plane,ids in planes.items():
        rows=segments[plane];count=len(rows)//2
        if not count:continue
        assert count<=32,("roof junction budget",count)
        ptr=len(data);data.extend(rows);max_edges=max(max_edges,count)
        for i in set(ids):
            data[4*i+3][1:3]=[ptr,count]
    return dict(convex=convex,concave=concave,coplanar_ignored=coplanar,unmatched=unmatched,max_edges_per_plane=max_edges)


def composition_anchors(plan):
    """Real footprint boundary and elevated roof penetrations, in building XY.
    Keep the shader budget bounded; never fabricate drainage pipes."""
    rows=[]
    for f in plan["architecture"]["facades"]:
        if f.get("party"):continue
        a,b=np.asarray(f["start"],float),np.asarray(f["end"],float)
        if np.linalg.norm(b-a)>.1:
            rows.append((1,np.r_[a,b].tolist(),float(np.linalg.norm(b-a))))
    # Each authored part may contain more than one disconnected penetration.
    # Split by exact shared 3D vertices rather than one giant AABB.
    boxes=[]
    for part in plan["parts"]:
        role=skey(part)[1]
        if role not in ("access_body","access_front","chimney","dormer_body","dormer_front","ref_core_access","ref_core_plain","ref_core_louver","vent_metal"):
            continue
        tris=np.asarray(part["triangles"],float).reshape(-1,3,3)
        if not len(tris):continue
        parent=list(range(len(tris)));seen={}
        def root(i):
            while parent[i]!=i:
                parent[i]=parent[parent[i]];i=parent[i]
            return i
        for i,tri in enumerate(tris):
            for v in tri:
                k=tuple(np.round(v,5))
                if k in seen:parent[root(i)]=root(seen[k])
                else:seen[k]=i
        groups=defaultdict(list)
        for i,tri in enumerate(tris):groups[root(i)].extend(tri)
        for group in groups.values():
            p=np.asarray(group);lo=p.min(axis=0);hi=p.max(axis=0)
            if hi[2]<float(plan["architecture"]["floor_levels"][-1])-.7:continue
            if np.max(hi[:2]-lo[:2])>12 or np.max(hi[:2]-lo[:2])<.15:continue
            # Thin walls are real sources too; small outward buffer for their base.
            a=np.r_[lo[:2]-.10,hi[:2]+.10]
            boxes.append(tuple(np.round(a,3)))
    for a in sorted(set(boxes)):
        rows.append((2,list(a),float(np.prod(np.asarray(a[2:])-a[:2]))))
    # Prefer real penetrations then long boundary segments, deterministically.
    rows=sorted(rows,key=lambda x:(-x[0],-x[2],x[1]))[:32]
    return rows

def roof_renewal_record(plan,parts):
    """Per-surface renewal parameters; no new material or LUT pointer.
    Same normal sector applies to the host plane and its eaves. Real
    observed roof color/material suppresses invented recoloring.
    """
    h=plan.get("evolution") or {}
    if not h.get("allow_roof_renewal"):return [0.,0.,0.]
    phase=h["phase"]
    if phase not in ("partial_renewal","roof_renewal"):return [0.,0.,0.]
    if plan.get("roof_color_srgb") is not None:return [0.,0.,0.]
    p=np.asarray([tri for part in parts for tri in part["triangles"]],float)
    normal=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]).sum(axis=0)
    if np.linalg.norm(normal[:2])<1e-8:return [0.,0.,0.]
    axis=int(np.argmax(np.abs(normal[:2])));side=axis*2+int(normal[axis]<0)
    if phase=="partial_renewal" and side!=h["renewal_side"]:return [0.,0.,0.]
    # No roof tint shift for fully renewed roofs; mixed renewal on partial
    # repairs uses a restrained, coherent luma change across that roof sector.
    return [.32 if phase=="roof_renewal" else .48,1.0 if phase=="roof_renewal" else 1.18,1.]

def roof_composition_record(parts,anchors,identity=False,renewal=None,house=False):
    if identity:
        mx=[1.,0.,0.,0.];my=[0.,1.,0.,0.]
    else:
        p=np.concatenate([np.asarray(v["triangles"],float).reshape(-1,3) for v in parts])
        uv=np.concatenate([np.asarray(v["uv"],float).reshape(-1,2) for v in parts])
        design=np.c_[uv,np.ones(len(uv))]
        m,_,rank,_=np.linalg.lstsq(design,p[:,:2],rcond=None)
        assert rank==3 and np.max(np.abs(design@m-p[:,:2]))<1e-4
        mx=[*m[:,0],0.];my=[*m[:,1],0.]
    mx[3]=float(house) # reserved composition header component
    rows=[mx,my,[len(anchors),*(renewal or [0.,0.,0.])]]
    for kind,coords,_ in anchors:rows.extend([coords,[kind,0.,0.,0.]])
    return rows

def compile_case(plan,semantics,out):
    arch=plan["architecture"]; fs=arch["facades"];profile=arch["profile"]
    building_seed=seed(plan["id"])
    composition=composition_anchors(plan)
    flat_axis=building_roof_axis(plan)
    levels=np.asarray(arch["floor_levels"],dtype=np.float64)
    assert len(levels)>=2 and len(levels)<=257 and np.all(np.diff(levels)>0)
    nf=len(levels)-1
    pitch=float(np.diff(levels)[0]) if np.allclose(np.diff(levels),np.diff(levels)[0],rtol=0,atol=1e-7) else 0.
    keys=[tuple(k) for k in semantics["keys"]]
    parts=defaultdict(list)
    for part in plan["parts"]:parts[skey(part)].append(part)
    assert sorted(parts)==keys,"PCG2 semantic key mismatch"
    stacks=defaultdict(list)
    for row in (plan.get("balcony_stacks") or {}).get("rows",[]):stacks[row["stack_id"]].append(row)
    pairs=plan.get("pairs") or {}
    def room(o):return str((pairs.get(o["id"]) or {}).get("room_id",o["id"]))
    # Stage33 section entries and projection fronts are independent grammar
    # intents. Keep the canonical plan immutable and attach the render semantics.
    grammar=plan.get("reference_grammar") or {}
    entries=defaultdict(list)
    section_records=[]
    residential=(grammar.get("rule") or {}).get("use")=="apartments"
    for e in grammar.get("entries",[]):
        u,z,U,Z=map(float,e["rect"])
        entries[e["facade"]].append(dict(id=e["id"],role="door",floor=0,u=u,z=z,width=U-u,height=Z-z,
                                         secondary_entry=True,bay=int(e["bay"])))
    entry_count=sum(map(len,entries.values()))
    staircase_ids=set()
    for f in fs:
        for e in entries[f["id"]]:
            c=e["u"]+e["width"]*.5
            above=[o for o in f["openings"] if o["floor"]>0 and o["role"]=="window" and abs(o["u"]+o["width"]*.5-c)<1e-5]
            if residential:staircase_ids.update(o["id"] for o in above)
            ps=[p for p in grammar.get("projections",[]) if p["facade"]==f["id"] and p["u"]<c<p["U"]]
            cores=[p for p in grammar.get("roof_cores",[]) if p["facade"]==f["id"] and abs(p["u"]-c)<1e-5]
            section_records.append(dict(id=e["id"],facade=f["id"],axis=c,bay=e["bay"],
                 use="stairwell_candidate" if residential else "entrance",
                 windows=[o["id"] for o in above],projected_intents=[p["id"] for p in ps],
                 roof_core_intents=[p["id"] for p in cores]))
    room_names=sorted({room(o) for f in fs for o in [*f["openings"],*entries[f["id"]]]}|{str(row["room_id"]) for rows in stacks.values() for row in rows})
    room_ids={r:i+1 for i,r in enumerate(room_names)}
    seeds={};used=set();seed_collisions=0
    for name in room_names:
        value=seed(name);salt=0
        while value in used:
            salt+=1;value=seed(f"{name}|collision:{salt}")
        seed_collisions+=int(salt>0)
        seeds[name]=value;used.add(value)
    assert len(used)==len(room_names)
    data=[[0.,0.,0.,0.] for _ in range(HSTRIDE*len(keys))]
    def add(rows):
        idx=len(data);data.extend(rows);return idx
    codes={};window_examples={};balcony_examples={}
    for wall in fs:
        for o in wall['openings']:
            code=window_code(plan,wall,o,o['id'] in staircase_ids);codes[o['id']]=code
            top=(code//2)%16
            if top:
                w,h=o['width'],o['height']; cells=window_cells(top,w,h,bool(code//128))
                assert abs(sum((c-a)*(d-b) for a,b,c,d in cells)-w*h)<1e-8
                assert all(c-a>=.24 and d-b>=.20 for a,b,c,d in cells),(plan['id'],o['id'],top,cells)
                # Validate actual clear-glass rectangles with the final metric
                # profile widths (conservative: all cells are openable).
                mat=(code//32)%4; outer=.037 if mat>=2 else .045; half=.022 if mat>=2 else .029
                end=(.021 if mat>=2 else .024)+.009+.0035
                for a,b,c,d in cells:
                    left=outer if a<1e-6 else half
                    right=outer if c>w-1e-6 else half
                    bottom=outer+end if b<1e-6 else (.017 if top==1 else half+end)
                    upper=outer+end if d>h-1e-6 else (.017 if top==1 else half+end)
                    assert c-a-left-right-2*end>.07 and d-b-bottom-upper>.035,(plan['id'],o['id'],top,"glass aperture collapsed")
                window_examples.setdefault(WINDOW_NAMES[top],[]).append(dict(facade=wall['id'],opening=o['id'],code=code,rect=[o['u'],o['z'],o['u']+w,o['z']+h],cells=cells))
    def openrows(o):
        if o is None:return [[0.,0.,0.,0.],[0.,0.,0.,0.]]
        r=room(o);return [[o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"]],
                         [ROLE[o["role"]],room_ids[r],seeds[r],codes.get(o['id'],int(o['id'] in staircase_ids))]]
    floor_rows=[[float(a),float(b),0.,0.] for a,b in zip(levels,levels[1:])]
    weather_sources=defaultdict(list)
    opening_wall={o["id"]:f["id"] for f in fs for o in f["openings"]}
    def weather_source(fid,kind,u,z,U,Z,depth,identity):
        assert U>u and Z>=z and depth>0
        weather_sources[fid].append(([float(u),float(z),float(U),float(Z)],
            [float(kind),float(depth),float(seed(identity)),0.]))
    for rows in stacks.values():
        for row in rows:
            weather_source(opening_wall[row["anchor"]],1,row["u0"],row["slab_bottom"],row["u1"],row["slab_top"],row["depth"],row["anchor"])
    for e in (plan.get("final_accessories") or {}).get("added",[]):
        if e["kind"] not in ("facade_ac","facade_dish"):continue
        lo,hi=e["local_bounds"]
        weather_source(e["facade"],2 if e["kind"]=="facade_ac" else 3,lo[0],lo[2],hi[0],hi[2],hi[1],e["id"])
    # Use actual canopy geometry, not an assumed rectangular door offset.
    canopies=defaultdict(list)
    for part in plan["parts"]:
        if part["role"]=="canopy":canopies[part["module"]].append(part)
    for mid,parts0 in canopies.items():
        v=np.concatenate([np.asarray(part["triangles"],float).reshape(-1,3) for part in parts0])
        candidates=[]
        for f in fs:
            a=np.asarray(f["start"]);T=(np.asarray(f["end"])-a)/f["length"];N=np.asarray(f["outward"])
            u=(v[:,:2]-a)@T;depth=(v[:,:2]-a)@N
            lo,hi=max(0.,float(u.min())),min(float(f["length"]),float(u.max()))
            if abs(depth.min())<.18 and depth.max()>.12 and u.min()>=-.20 and u.max()<=f["length"]+.20 and hi-lo>.15:
                candidates.append((abs(depth.min()),f["id"],lo,hi,float(depth.max())))
        if candidates:
            _,fid,lo,hi,dep=min(candidates)
            weather_source(fid,4,lo,float(v[:,2].min()),hi,float(v[:,2].max()),dep,mid)
    weather_counts=defaultdict(int)
    facade_headers={};opening_total=0;samples=0;panel_opening_checks=0
    renewed_floor_count=0;renewed_roof_keys=0
    is_panel=plan["decision"]["archetype"]["id"] in {"panel_slab","section_slab","panel_block"}
    for f in fs:
        local_profile=f.get("profile",profile)
        fid=f["id"];L=float(f["length"]);spacing=float(local_profile["spacing"]);width=float(local_profile["window_width"])
        cc=[] if f["party"] else centers(L,width,spacing,float(local_profile["margin"]))
        bays=len(cc);first=cc[0] if cc else 0.
        assert bays<=4096 and spacing>0
        cells=[[None for _ in range(bays)] for _ in range(nf)]
        door=None;opening_total+=len(f["openings"]);ops=[*f["openings"],*entries[fid]]
        for o in ops:
            z=float(o["z"]);u=float(o["u"]);wh=float(o["width"]);h=float(o["height"])
            floor=int(o["floor"])
            assert 0<=floor<nf and u>=0 and u+wh<=L+1e-6 and levels[floor]-1e-6<=z and z+h<=levels[floor+1]+1e-6
            if o["role"]=="door" and not o.get("secondary_entry"):
                assert door is None;door=o;continue
            bay=round((u+.5*wh-first)/spacing)
            assert 0<=bay<bays and cells[floor][bay] is None
            assert abs(u+.5*wh-cc[bay])<1e-6,(fid,o["id"],"bay alignment")
            assert wh+2*GUARD<spacing+1e-6,(fid,o["id"],"opening exceeds guarded bay")
            cells[floor][bay]=o
        base=add([v for row in cells for o in row for v in openrows(o)])
        di=add(openrows(door)) if door else 0
        a=np.asarray(f["start"],float);t=(np.asarray(f["end"],float)-a)/L
        origin=float(a@t)
        sources=weather_sources[fid]
        bins=[[] for _ in range(max(1,bays)*nf)]
        for idx,(rect,meta) in enumerate(sources):
            u,z,U,Z=rect
            for fl in range(nf):
                if levels[fl]>Z+.30 or levels[fl+1]<z-2.40:continue
                for by in range(max(1,bays)):
                    center=first+spacing*by if bays else L*.5
                    half=spacing*.5 if bays else L
                    if by==0: left=0.
                    else:left=center-half
                    if by==max(1,bays)-1:right=L
                    else:right=center+half
                    if right<u-.55 or left>U+.55:continue
                    bins[fl*max(1,bays)+by].append(idx)
            weather_counts[str(int(meta[0]))]+=1
        extension=[[float(len(sources)),float(max(1,bays)),float(nf),0.]]
        extension += [[0.,0.,0.,0.] for _ in bins]
        for j,ids in enumerate(bins):
            extension[j+1]=[float(len(extension)),float(len(ids)),0.,0.]
            extension.extend([v for idx in ids for v in sources[idx]])
        assert max(map(len,bins),default=0)<=48,(fid,"weather bin budget")
        extension[0][3]=float(len(extension))
        local_floor_rows=[list(row) for row in floor_rows]
        # House-only architectural finish zones; z/w in floor metadata were
        # previously reserved. Stable per-building palette, not random facade noise.
        if plan.get("use")=="house" and nf>=2 and not f["party"]:
            aid=plan["decision"]["archetype"]["id"]
            style=0
            if aid in {"villa_loggia","private_guesthouse","courtyard_house"}:style=1
            elif aid in {"plastered_hip","deep_eave_house","exterior_stair_house"}:style=2
            elif aid in {"cantilever_villa","terrace_house"}:style=3
            if style:
                for j,row in enumerate(local_floor_rows):
                    if style==3:
                        row[2:]=[3.,.60] if j==0 else [0.,0.]
                    elif j==0:
                        row[2:]=[float(style),.76 if style==1 else .58]
        identity=plan.get("regional_identity") or {}
        if identity and plan.get("use")=="house" and not f["party"]:
            style=identity["style"]
            upper=":upper:facade:" in fid
            annex=plan.get("annex_mass")
            # Whole-storey material assignments are intentionally correlated
            # within the same building, not independently randomized walls.
            if style=="lime_render":
                if not upper:local_floor_rows[0][2:]=[0.,0.]
            elif style=="stone_base":
                if not upper:local_floor_rows[0][2:]=[2.,.80]
            elif style=="warm_masonry":
                if not upper:local_floor_rows[0][2:]=[1.,.82]
            elif style=="rendered_base":
                if not upper:local_floor_rows[0][2:]=[6.,.84]
            elif style=="renewed_render":
                if not upper:local_floor_rows[0][2:]=[7.,.70]
            elif style=="modern_timber" and upper:
                local_floor_rows[-1][2:]=[5.,.66]
            elif style=="modern_plaster":
                if not upper:local_floor_rows[0][2:]=[6.,.66]
            if annex and upper:
                local_floor_rows[1][2:]=[6.,.75] if style=="warm_masonry" else [0.,0.]
        history=plan.get("evolution") or {}
        if history and not f["party"] and plan.get("use")=="house":
            axis=int(np.argmax(np.abs(f["outward"])))
            side=axis*2+int(f["outward"][axis]<0)
            phase=history["phase"]
            if phase=="facade_renewal" or (phase=="partial_renewal" and side==history["renewal_side"]):
                for j,row in enumerate(local_floor_rows):
                    if row[2] in (0.,6.,7.) and (phase=="facade_renewal" or j==0):
                        row[2:]=[8.,.78]
                        renewed_floor_count+=1
        bay=((plan.get("annex_mass") or {}).get("occupied_bay") or {})
        if fid in bay.get("facades",[]):
            local_floor_rows[1][2:]=[7.,.82]
        house_composition=plan.get("house_composition") or {}
        if house_composition.get("facade")==fid:
            # Roof-space floor interval on the actual transverse gable.
            local_floor_rows[-1][2:]=[4.,.88]
        if plan.get("use")=="house" and not f["party"] and ":upper:facade:" in fid:
            # A restrained vertical accent on selected actual upper wall planes.
            if plan["decision"]["archetype"]["id"]=="terrace_house" and 2.5<=L<=4.2:
                local_floor_rows[-1][2:]=[5.,.85]
        floor_base=add(local_floor_rows+extension)
        # A negative code preserves all existing panel boolean checks. Adler
        # uses it to vary night occupancy by use without a separate uniform.
        night_use={"house":-1,"apartments":-2,"hotel":-3,"garage":-4,"retail":-5}.get(plan.get("use"),0)
        panel_or_use=int(is_panel and not f["party"]) or night_use
        facade_headers[fid]=[[1.125,origin,first,spacing],[bays,nf,base,di],[L,seed(fid),panel_or_use,pitch],[floor_base,float(levels[0]),building_seed,float(levels[-1])]]
        # Independent exact membership oracle including opening and guard edges.
        rng=np.random.default_rng(seed(fid))
        pts=[rng.random((2048,2))*[L,float(levels[-1])]]
        for o in ops:
            x,y,w,h=[float(o[k]) for k in ("u","z","width","height")]
            eps=.002
            pts.append(np.array([[x+w/2,y+h/2],[x+eps,y+h/2],[x+w-eps,y+h/2],
                [x+w/2,y+eps],[x+w/2,y+h-eps],[x-eps,y+h/2],[x+w+eps,y+h/2],
                [x+w/2,y-eps],[x+w/2,y+h+eps]]))
        pts=np.concatenate(pts);expected=np.zeros(len(pts),np.int32)
        for o in ops:
            exact = np.asarray(openrows(o)[0],dtype=np.float64)
            rect = exact.astype(np.float32)
            assert np.all(np.abs(rect.astype(np.float64)-exact)<=np.spacing(rect).astype(np.float64)*.5)
            # The shader compares against float32 texture boundaries. A point
            # within half an ULP of a source edge belongs to the encoded rect.
            mask=inside(pts,rect);assert not np.any(expected[mask]),"overlapping encoded openings"
            expected[mask]=room_ids[room(o)]
        actual=np.zeros(len(pts),np.int32);guarded=np.zeros(len(pts),bool)
        x,y=pts.T;floors=np.searchsorted(levels,y,side="right")-1
        bb=np.floor((x-first)/spacing+.5).astype(int)
        for k in range(len(pts)):
            candidates=[]
            if 0<=floors[k]<nf and 0<=bb[k]<bays and cells[floors[k]][bb[k]]:candidates.append(cells[floors[k]][bb[k]])
            if door:candidates.append(door)
            for o in candidates:
                rec,meta=openrows(o);rec=np.array(rec,dtype=np.float32)
                if rec[0]<=x[k]<rec[2] and rec[1]<=y[k]<rec[3]:actual[k]=int(meta[1])
                if rec[0]-GUARD<=x[k]<rec[2]+GUARD and rec[1]-GUARD<=y[k]<rec[3]+GUARD:guarded[k]=True
        assert np.array_equal(expected,actual),(fid,"opening lookup mismatch",int(np.sum(expected!=actual)))
        assert np.all(guarded[expected>0]),(fid,"panel seam guard")
        samples+=len(pts);panel_opening_checks+=int(np.sum(expected>0))
    mapped=set();wall_keys=glass_keys=intervals=roof_keys=roof_skipped=0
    projection_aliases=[];roof_vertices=defaultdict(list)
    roof_shared=0;roof_error=0.
    accessory_keys=accessory_triangles=0
    detail_classes=defaultdict(int)
    detail_roles=defaultdict(int)
    projections={p["id"]:p for p in grammar.get("projections",[])}
    byfacade={f["id"]:f for f in fs}
    for i,k in enumerate(keys):
        if k[1]=="wall" and any(part["kind"]=="shell" for part in parts[k]):
            pp=[part for part in parts[k] if part["kind"]=="shell"]
            v=np.concatenate([np.asarray(part["triangles"]).reshape(-1,3) for part in pp])
            uv=np.concatenate([np.asarray(part["uv"]).reshape(-1,2) for part in pp])
            candidates=[]
            for f in fs:
                st=np.asarray(f["start"]);n=np.asarray(f["outward"]);t=np.array([-n[1],n[0]])
                u=(v[:,:2]-st)@t
                if np.max(np.abs((v[:,:2]-st)@n))<1e-5 and u.min()>=-1e-5 and u.max()<=f["length"]+1e-5 and np.max(np.abs(uv[:,0]-v[:,:2]@t))<1e-5 and np.max(np.abs(uv[:,1]-v[:,2]))<1e-5:
                    candidates.append(f)
            # Podium and recessed occupied wall may be collinear. Their
            # canonical shell IDs disambiguate, while retaining geometric validation.
            if len(candidates)>1 and ":wall:" in k[0]:
                prefix,suffix=k[0].rsplit(":wall:",1)
                exact=prefix+":facade:"+(suffix if ":" in suffix else "0:"+suffix)
                candidates=[f for f in candidates if f["id"]==exact]
            assert len(candidates)==1,(plan["id"],k,"wall-to-facade UV mapping",len(candidates))
            fid=candidates[0]["id"];data[i*HSTRIDE:(i+1)*HSTRIDE]=facade_headers[fid];mapped.add(fid);wall_keys+=1
        elif k[1]=="ref_projection_front":
            # The front plane is offset outward but UV0 remains in the host
            # metric U/Z frame. Reuse its exact opening records, not a copy.
            assert k[0] in projections,(plan["id"],"unknown projection",k)
            q=projections[k[0]];f=byfacade[q["facade"]]
            st=np.asarray(f["start"],float);n=np.asarray(f["outward"],float);t=np.array([-n[1],n[0]])
            v=np.concatenate([np.asarray(p["triangles"],float).reshape(-1,3) for p in parts[k]])
            uv=np.concatenate([np.asarray(p["uv"],float).reshape(-1,2) for p in parts[k]])
            u=(v[:,:2]-st)@t
            assert np.max(np.abs((v[:,:2]-st)@n-q["depth"]))<1e-5,(plan["id"],k,"front plane")
            assert np.max(np.abs(uv[:,0]-v[:,:2]@t))<1e-5 and np.max(np.abs(uv[:,1]-v[:,2]))<1e-5
            assert u.min()>=q["u"]-1e-5 and u.max()<=q["U"]+1e-5
            covered=[o for o in f["openings"] if min(q["U"],o["u"]+o["width"])>max(q["u"],o["u"]) and min(q["Z"],o["z"]+o["height"])>max(q["z"],o["z"])]
            assert covered and all(o["role"]=="window" and q["u"]<o["u"] and o["u"]+o["width"]<q["U"] and q["z"]<o["z"] and o["z"]+o["height"]<q["Z"] for o in covered),(plan["id"],k,"partial or missing projected opening")
            data[i*HSTRIDE:(i+1)*HSTRIDE]=facade_headers[f["id"]]
            projection_aliases.append(dict(key=i,module=k[0],facade=f["id"],openings=[o["id"] for o in covered],
                 staircase_openings=sum(o["id"] in staircase_ids for o in covered)))
        elif k[1]=="roof" and all(part["family"]=="terrace_paving" for part in parts[k]):
            # A walkable terrace is still part of the GIS roof union. Only
            # its material semantic changes, not shell geometry or coverage.
            data[i*4]=[5,11,seed(plan["id"]+"|"+str(k)),building_seed]
            data[i*4+1]=[1,0,0,0]
            detail_classes["11"]+=1;detail_roles["terrace_paving"]+=1
        elif k[1]=="roof" and all(part["kind"]=="shell" for part in parts[k]):
            # One building-local origin for every coplanar roof patch. A
            # triangulation cannot restart the texture or seam phase.
            frame=roof_frame(parts[k],building_seed,anchor=[0.,0.,0.],flat_axis=flat_axis)
            if frame is None:roof_skipped+=1
            else:
                renewal=roof_renewal_record(plan,parts[k]);renewed_roof_keys+=int(renewal[2]>0)
                frame[3][3]=add(roof_composition_record(parts[k],composition,renewal=renewal,house=plan.get("use")=="house"))
                data[i*HSTRIDE:(i+1)*HSTRIDE]=frame;roof_keys+=1
                h0,h1=np.asarray(frame[:2],dtype=np.float32)
                for part in parts[k]:
                    for tri,uv in zip(part["triangles"],part["uv"],strict=True):
                        p=np.asarray(tri,float);uv=np.asarray(uv,np.float32)
                        n=np.cross(p[1]-p[0],p[2]-p[0]);n/=np.linalg.norm(n)
                        coords=np.column_stack((uv@h0[1:3]+h0[3],uv@h1[:2]+h1[2]))
                        for vertex,coord in zip(p,coords):
                            key=tuple(np.round(vertex,6))
                            for m,prev in roof_vertices[key]:
                                if np.linalg.norm(n-m)<1e-5:
                                    err=float(np.linalg.norm(coord-prev));roof_error=max(roof_error,err);roof_shared+=1
                                    assert err<.001,(plan["id"],"roof shared vertex phase",err)
                            roof_vertices[key].append((n,coord))
        elif k[1] in ("eave_cover","dormer_roof"):
            # Multi-plane semantic keys (overhang rings, dormer gables) cannot
            # use one affine transform. Keep the shell's building-local phase.
            rows,n=accessory_roof_frames(parts[k],building_seed,flat_axis=flat_axis)
            ptr=add(rows)
            renewal=roof_renewal_record(plan,parts[k]);renewed_roof_keys+=int(renewal[2]>0)
            composition_ptr=add(roof_composition_record(parts[k],composition,identity=True,renewal=renewal,house=plan.get("use")=="house"))
            data[i*4:i*4+4]=[[4,n,ptr,building_seed],[composition_ptr,0,0,0],[0,0,0,0],[0,0,0,0]]
            accessory_keys+=1;accessory_triangles+=n
        elif k[1]=="stage21_glazed" and k[0] in stacks and k[2] in (0,1,2):
            rows=sorted((r for r in stacks[k[0]] if r["glazed"]),key=lambda r:r["slab_bottom"])
            assert 0<len(rows)<=256
            rr=[];last=-math.inf
            for row in rows:
                lo,slab,top=[float(row[x]) for x in ("slab_bottom","slab_top","envelope_top")]
                assert lo>=last-1e-5 and lo<slab<top,(k,row)
                last=top;roomname=str(row["room_id"]);d=float(row["depth"]);ww=float(row["u1"])-float(row["u0"])
                u0,uw=((0.,d),(d,ww),(d+ww,d))[k[2]]
                assert uw>0
                bc=balcony_code(plan,row)
                rr.extend([[lo,slab,top,seeds[roomname]],[bc,room_ids[roomname],u0,uw]])
                if k[2]==1:balcony_examples.setdefault(WINDOW_NAMES[(bc//8)%16],[]).append(dict(row=row,code=bc))
            bi=add(rr)
            data[i*HSTRIDE:(i+1)*HSTRIDE]=[[2,0,0,0],[len(rows),bi,0,0],[k[2]+1,0,0,0],[0,0,0,0]]
            # Independent floor-midpoint and room identity audit on encoded intervals.
            table=np.asarray(rr,np.float32)
            for n,row in enumerate(rows):
                z=(row["slab_top"]+row["envelope_top"])/2
                hits=[j for j in range(len(rows)) if table[2*j,0]<=z<table[2*j,2]]
                assert hits==[n] and int(table[2*n+1,1])==room_ids[str(row["room_id"])]
            intervals+=len(rows);glass_keys+=1
        elif k[1] not in ("wall","roof","ref_projection_front","stage21_glazed","stage21_cap","eave_cover","access_cover","equipment_cap") and "roof" not in k[1] and not k[1].startswith("cutout_"):
            # Exact same role routing as reference_blender.key. Distinguish
            # original material families without adding surfaces or vertices.
            families={p["family"] for p in parts[k]}
            assert len(families)==1,(plan["id"],k,families)
            family=next(iter(families));role=k[1]
            if plan.get("use")=="house" and role=="flashing":kind=9
            elif plan.get("use")=="house" and role in ("gutter_side","gutter_floor","downpipe","gutter_connector"):kind=10
            elif role=="ac_front":kind=7
            elif role=="ac_case":kind=8
            elif "ac" in role.split("_") or "louver" in role:kind=6
            elif "brick" in family:kind=4
            elif "plaster" in family:kind=5
            elif family=="painted_rail":kind=3
            elif family=="painted_trim":kind=2
            else:kind=1
            if role in ("slab","parapet","landing"):kind=1
            data[i*4]=[5,kind,seed(plan["id"]+"|"+str(k)),building_seed]
            data[i*4+1]=[int(role in ("slab","parapet","landing","coping","flashing","chimney","flue","access_body","access_front","ref_core_access","ref_core_plain","ref_core_louver","dormer_body","dormer_front","gutter_floor","gutter_side","canopy","stage28_entry_cap")),0,0,0]
            detail_classes[str(kind)]+=1;detail_roles[role]+=1
    assert len(projection_aliases)==sum(k[1]=="ref_projection_front" for k in keys)
    assert mapped=={f["id"] for f in fs},(plan["id"],"unmapped facades",set(f["id"] for f in fs)-mapped)
    junctions=roof_junctions(keys,parts,data)
    # Authored regional appearance prior is distinct from observed satellite RGB.
    # The common shader LUT consumes either as a target colour, with actual observations preferred.
    appearance=plan.get("roof_appearance")
    if appearance is not None:
        assert appearance["source"] in ("OSM","regional_design_prior")
    color=roof_color_record(plan.get("roof_color_srgb") or appearance)
    condition=condition_record(plan.get("building_condition"),plan.get("reference_year",2026))
    data.extend([condition,color,[550055.,1.,1.,0.]])
    count=len(data);height=(count+W-1)//W
    assert 0<height<=4096
    pixels=np.zeros((W*height,4),dtype="<f4");pixels[:count]=np.asarray(data,dtype="<f4")
    assert np.isfinite(pixels).all()
    blob=struct.pack("<4sIIII",b"PCS1",W,height,count,len(keys))+pixels.tobytes()
    out.write_bytes(blob)
    return dict(id=plan["id"],file=out.name,sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob),texels=count,
        width=W,height=height,semantic_keys=len(keys),wall_keys=wall_keys,glass_keys=glass_keys,facades=len(fs),
        opening_count=opening_total,rooms=len(room_names),seed_collisions=seed_collisions,balcony_anchors=sum(len(rows) for rows in stacks.values()),
        glass_intervals=intervals,oracle_samples=samples,opening_guard_samples=panel_opening_checks,uniform_floor_pitch=pitch,
        merged_runs=(plan.get("balcony_stacks") or {}).get("merged_runs",0),panel=is_panel,
        roof_color_linear=color,building_condition=condition,
        evolution=plan.get("evolution"),renewed_floor_count=renewed_floor_count,renewed_roof_keys=renewed_roof_keys,
        roof_composition_anchors=dict(boundary=sum(a[0]==1 for a in composition),penetrations=sum(a[0]==2 for a in composition)),
        roof=plan["decision"]["actual_roof"],roof_metric_keys=roof_keys,roof_metric_skipped=roof_skipped,
        section_entry_count=entry_count,stair_window_count=len(staircase_ids),section_records=section_records,
        projection_alias_count=len(projection_aliases),projection_aliases=projection_aliases,
        roof_shared_vertex_checks=roof_shared,roof_max_shared_phase_error_m=roof_error,roof_junctions=junctions,
        accessory_roof_keys=accessory_keys,accessory_roof_triangles=accessory_triangles,
        weather_sources=dict(weather_counts),weather_source_total=sum(weather_counts.values()),detail_classes=dict(detail_classes),detail_roles=dict(detail_roles),window_grammar={k:len(v) for k,v in window_examples.items()},balcony_grammar={k:len(v) for k,v in balcony_examples.items()},window_examples={k:v for k,v in window_examples.items()},balcony_examples={k:v for k,v in balcony_examples.items()})
def quality_targets(plan,case=None):
    """Select actual canonical openings / joined balcony rows; no mesh mutation."""
    fs=plan["architecture"]["facades"]
    def target(f,u0,u1,z0,z1,d0,d1,view):
        a=np.asarray(f["start"],float)
        n=np.asarray(f["outward"],float)
        t=(np.asarray(f["end"],float)-a)/f["length"]
        points=np.asarray([list(a+t*u+n*d)+[z] for u in (u0,u1) for d in (d0,d1) for z in (z0,z1)])
        lo=points.min(axis=0);hi=points.max(axis=0)
        assert np.all(hi>lo)
        return dict(fixture=plan["id"],direction=n.tolist(),bounds=np.r_[lo,hi].tolist(),view=view)
    f=max((f for f in fs if f["openings"]),key=lambda f:len(f["openings"]),default=None)
    if f is None:return []
    windows=[o for o in f["openings"] if o["role"]=="window"] or f["openings"]
    h=plan["architecture"]["floor_levels"][-1]
    o=min(windows,key=lambda o:abs(o["u"]+o["width"]/2-f["length"]/2)+abs(o["z"]+o["height"]/2-h/2))
    ans=[target(f,max(0,o["u"]-.55),min(f["length"],o["u"]+o["width"]+.55),max(0,o["z"]-.5),min(h,o["z"]+o["height"]+.5),-.12,.15,"window")]
    # Metric material views: broad wall, close reveal and foundation.
    u,z,U,Z=o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"]
    ans.append(target(f,max(0,(u+U)*.5-3.1),min(f["length"],(u+U)*.5+3.1),max(0,(z+Z)*.5-2.25),min(h,(z+Z)*.5+2.25),-.08,.10,"pbr_surface"))
    detail_u=min(max(U+.20,.45),f["length"]-.45)
    detail_z=min(max(z-.10,.40),h-.40)
    ans.append(target(f,max(0,detail_u-.48),min(f["length"],detail_u+.48),max(0,detail_z-.42),min(h,detail_z+.42),-.04,.04,"pbr_detail"))
    base_u=min(max((u+U)*.5,2.0),max(2.0,f["length"]-2.0))
    ans.append(target(f,max(0,base_u-2.0),min(f["length"],base_u+2.0),0,min(h,2.7),-.06,.22,"pbr_base"))
    by_stack=defaultdict(list)
    for row in (plan.get("balcony_stacks") or {}).get("rows",[]):
        if row["glazed"]:by_stack[row["stack_id"]].append(row)
    for _,rows in sorted(by_stack.items(),key=lambda kv:(-len(kv[1]),kv[0])):
        rows.sort(key=lambda r:r["slab_bottom"])
        pair=next(((x,y) for x,y in zip(rows,rows[1:]) if x["joined_to_next"]),None)
        if pair:
            x,y=pair
            wall=next(f for f in fs if any(o["id"]==x["anchor"] for o in f["openings"]))
            ans.append(target(wall,max(0,x["u0"]-.25),min(wall["length"],x["u1"]+.25),
                max(0,x["slab_bottom"]-.1),y["envelope_top"]+.15,-.12,max(x["depth"],y["depth"])+.1,"balcony"))
            break
    grammar=plan.get("reference_grammar") or {}
    byfacade={f["id"]:f for f in fs}
    ac=next((e for e in (plan.get("final_accessories") or {}).get("added",[]) if e["kind"]=="facade_ac"),None)
    if ac:
        lo,hi=ac["local_bounds"];wall=byfacade[ac["facade"]]
        ans.append(target(wall,max(0,lo[0]-.55),min(wall["length"],hi[0]+.55),max(0,lo[2]-1.25),min(h,hi[2]+.35),-.10,hi[1]+.10,"weather_ac"))
    for e in grammar.get("entries",[])[:1]:
        wall=byfacade[e["facade"]];u,z,U,Z=e["rect"]
        ans.append(target(wall,max(0,u-.65),min(wall["length"],U+.65),0,min(h,Z+.85),-.15,.9,"section_entry"))
    live={p["module"] for p in plan["parts"] if p["role"]=="ref_projection_front"}
    projections=[p for p in grammar.get("projections",[]) if p["id"] in live]
    if projections:
        q=next((p for p in projections if p["facade"]==f["id"]),projections[0])
        wall=byfacade[q["facade"]]
        zmid=(q["z"]+q["Z"])*.5
        ans.append(target(wall,max(0,q["u"]-.7),min(wall["length"],q["U"]+.7),
            max(q["z"],zmid-3),min(q["Z"],zmid+3),-.1,q["depth"]+.15,"section_projection"))
    # Actual source opening targets, never a camera-dependent style override.
    if case:
        for tag,examples in case.get('window_examples',{}).items():
            # Mid-facade clear opening, excluding balcony pairs and near-corner targets.
            pool=[x for x in examples if x['opening'] not in (plan.get('pairs') or {}) and x['rect'][1]>.8] or examples
            ex=min(pool,key=lambda x:(abs((x['rect'][0]+x['rect'][2])*.5/byfacade[x['facade']]['length']-.5)+.6*abs((x['rect'][1]+x['rect'][3])*.5/h-.5),x['opening']))
            wall=byfacade[ex['facade']];u,z,U,Z=ex['rect']
            t=target(wall,u-.13,U+.13,z-.13,Z+.13,-.04,.04,'grammar_'+tag)
            t.update(code=ex['code'],opening_id=ex['opening']);ans.append(t)
        for tag,examples in case.get('balcony_examples',{}).items():
            ex=examples[0];row=ex['row'];wall=next(f for f in fs if any(o['id']==row['anchor'] for o in f['openings']))
            t=target(wall,row['u0']-.08,row['u1']+.08,row['slab_bottom']-.08,row['envelope_top']+.08,-.03,row['depth']+.08,'grammar_'+tag)
            t.update(code=ex['code'],opening_id=row['anchor']);ans.append(t)
    # Independent occupied/unoccupied ordinary windows. No camera-specific
    # state override; the actual semantic seed decides the room occupancy.
    if plan["id"]=="long_slab_0":
        assert case is not None
        stairs={oid for rec in case["section_records"] for oid in rec["windows"]}
        entries=[e["id"] for e in grammar.get("entries",[])]
        pairs=plan.get("pairs") or {}
        def room(o):return str((pairs.get(o["id"]) or {}).get("room_id",o["id"]))
        names=sorted({room(o) for wall in fs for o in wall["openings"]}|set(entries)|
                     {str(row["room_id"]) for row in (plan.get("balcony_stacks") or {}).get("rows",[])})
        seeds={};used=set()
        for name in names:
            value=seed(name);salt=0
            while value in used:
                salt+=1;value=seed(f"{name}|collision:{salt}")
            seeds[name]=value;used.add(value)
        assert len(names)==case["rooms"]
        a=np.asarray(f["start"],float);n=np.asarray(f["outward"],float);t=(np.asarray(f["end"],float)-a)/f["length"]
        obstacles=[]
        for p in plan["parts"]:
            if p["kind"]=="shell":continue
            v=np.asarray(p["triangles"],float).reshape(-1,3)
            rel=v[:,:2]-a;d=rel@n;u=rel@t;z=v[:,2]
            if d.max()<=.02 or d.min()>3.:continue
            x=u-.22*d;y=z-.12*d
            obstacles.append((float(x.min()),float(y.min()),float(x.max()),float(y.max())))
        candidates=[]
        for o in windows:
            if o["role"]!="window" or o["id"] in stairs or o["id"] in pairs or o["floor"]<1:continue
            u,z=o["u"],o["z"];U=u+o["width"];Z=z+o["height"]
            if any(min(U+.18,b[2])>max(u-.18,b[0]) and min(Z+.18,b[3])>max(z-.18,b[1]) for b in obstacles):continue
            candidates.append(o)
        # Same uint24 modulo contract as the shader. All six source maps
        # are represented by real, unobstructed openings, not debug overrides.
        for index in range(6):
            pool=[o for o in candidates if seeds[room(o)]%6==index]
            assert pool,(plan["id"],"missing room source probe",index)
            o=min(pool,key=lambda o:(abs(o["u"]+o["width"]/2-f["length"]/2)+abs(o["z"]+o["height"]/2-h/2),o["id"]))
            u,z=o["u"],o["z"];U=u+o["width"];Z=z+o["height"]
            probe=target(f,u-.12,U+.12,z-.12,Z+.12,-.06,.06,"room_source_"+str(index))
            probe.update(opening_id=o["id"],room_seed=seeds[room(o)],source_index=index)
            ans.append(probe)
        for lit in (True,False):
            pool=[o for o in candidates if night_occupied(seeds[room(o)])==lit]
            assert pool,(plan["id"],"missing unobstructed night occupancy probe",lit)
            o=min(pool,key=lambda o:(abs(o["u"]+o["width"]/2-f["length"]/2)+abs(o["z"]+o["height"]/2-h/2),o["id"]))
            u,z=o["u"],o["z"];U=u+o["width"];Z=z+o["height"]
            probe=target(f,u-.12,U+.12,z-.12,Z+.12,-.06,.06,"window_lit" if lit else "window_dark")
            probe.update(opening_id=o["id"],room_seed=seeds[room(o)],expected_occupied=lit,
                         occupancy_rule="uint24 seed modulo 100 >= 64")
            ans.append(probe)
    return ans

def compile_roof_probe(plan,semantics,out):
    # Independent shell-only probes. Anchor coplanar triangles to one metric origin.
    keys=[tuple(k) for k in semantics["keys"]]
    parts=defaultdict(list)
    for part in plan["parts"]:parts[skey(part)].append(part)
    assert sorted(parts)==keys
    data=np.zeros((len(keys)*4,4),dtype="<f4")
    frames=[];roof_count=0
    for i,k in enumerate(keys):
        if k[1]!="roof":continue
        frame=roof_frame(parts[k],seed(plan["id"]),anchor=[0.,0.,0.],flat_axis=building_roof_axis(plan))
        assert frame is not None,(plan["id"],k)
        data[i*4:i*4+4]=frame
        roof_count+=1
        for part in parts[k]:
            p=np.asarray(part["triangles"],float).reshape(-1,3)
            uv=np.asarray(part["uv"],float).reshape(-1,2)
            h0,h1=map(np.asarray,frame[:2])
            t=np.column_stack((uv@h0[1:3]+h0[3],uv@h1[:2]+h1[2]))
            n=np.cross(p[1]-p[0],p[2]-p[0]);n/=np.linalg.norm(n)
            frames.append((n,p,t))
    assert roof_count>0
    shared=0
    for i,(n,p,t) in enumerate(frames):
        for m,q,u in frames[i+1:]:
            if np.linalg.norm(n-m)>1e-5 or abs((q[0]-p[0])@n)>1e-5:continue
            for j,v in enumerate(p):
                for k,w in enumerate(q):
                    if np.linalg.norm(v-w)<1e-6:
                        assert np.linalg.norm(t[j]-u[k])<1e-5,(plan["id"],"coplanar phase")
                        shared+=1
    data=data.tolist();junctions=roof_junctions(keys,parts,data)
    count=len(data);height=(count+W-1)//W
    pixels=np.zeros((W*height,4),dtype="<f4");pixels[:count]=data
    assert np.isfinite(pixels).all()
    blob=struct.pack("<4sIIII",b"PCS1",W,height,count,len(keys))+pixels.tobytes()
    out.write_bytes(blob)
    return dict(id=plan["id"],file=out.name,sha256=hashlib.sha256(blob).hexdigest(),
                bytes=len(blob),roof="hip",panel=False,semantic_keys=len(keys),roof_metric_keys=roof_count,
                shared_coplanar_vertex_checks=shared,roof_junctions=junctions)

def main():
    plans,fixtures,dst=map(Path,sys.argv[1:4])
    dst.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((plans/"manifest.json").read_text())
    cases=[];targets=[]
    for f in manifest["cases"][:16]:
        name=f["id"];plan=json.loads((plans/(name+".json")).read_text())
        sem=json.loads((fixtures/(name+"_semantics.json")).read_text())
        cases.append(compile_case(plan,sem,dst/(name+".pcs")))
        targets.extend(quality_targets(plan,cases[-1]))
        cases[-1].pop('window_examples');cases[-1].pop('balcony_examples')
    assert len(cases)==16
    probes=[]
    for name in ("concave_hip","courtyard_hip"):
        plan=json.loads((plans/(name+".json")).read_text())
        sem=json.loads((fixtures/(name+"_semantics.json")).read_text())
        probes.append(compile_roof_probe(plan,sem,dst/(name+".pcs")))
    (dst/"roof_probe_lut_audit.json").write_text(json.dumps(probes,indent=2),encoding="utf-8")
    report={"schema":"pcg.semantic-texture.v1","header_texels_per_key":4,"width":W,"layout":"RGBA32F, no mips, direct texel fetch",
            "cases":cases,"totals":{k:sum(c[k] for c in cases) for k in ("bytes","opening_count","rooms","seed_collisions","balcony_anchors","glass_intervals","oracle_samples","opening_guard_samples","merged_runs","roof_metric_keys","roof_metric_skipped")}}
    report["stage361"]={k:sum(c[k] for c in cases) for k in ("section_entry_count","stair_window_count","projection_alias_count","roof_shared_vertex_checks")}
    report["stage361"]["roof_max_shared_phase_error_m"]=max(c["roof_max_shared_phase_error_m"] for c in cases)
    report["stage361"]["accessory_roof_keys"]=sum(c["accessory_roof_keys"] for c in cases)
    report["stage361"]["accessory_roof_triangles"]=sum(c["accessory_roof_triangles"] for c in cases)
    assert report["stage361"]["accessory_roof_keys"]>0
    detail_totals=defaultdict(int)
    for case in cases:
        for cls,n in case["detail_classes"].items():detail_totals[cls]+=n
    report["stage361"]["detail_classes"]=dict(detail_totals)
    recovery=bool(manifest.get("editor_recovery",False))
    report["editor_recovery"]=recovery
    assert len(detail_totals)>=4 and all(int(k) in range(1,9 if recovery else 7) for k in detail_totals)
    assert report["stage361"]["section_entry_count"]>0
    if recovery:
        assert report["stage361"]["projection_alias_count"]==0 and detail_totals["7"]>0 and detail_totals["8"]>0
    else:assert report["stage361"]["projection_alias_count"]>0
    (dst/"semantic_lut_audit.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (dst/"quality_targets.json").write_text(json.dumps(targets,indent=2),encoding="utf-8")
    print(json.dumps(report["totals"],sort_keys=True))
if __name__=="__main__":main()
