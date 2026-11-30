"""Adler private-house grammar, revision 2.

Keep GIS shell, facade ABI and actual heights. Detail modules express construction
rather than decorating every edge with the same slab. All dimensions in metres.
No unique raster resources. The old non-house grammar stays untouched.
"""
from dataclasses import replace
import math
from shapely.geometry import Polygon, Point, LineString
from .architecture import Profile, plan_facades
from .archetypes import stable

# Width, height, sill, pitch, margin; front and service-side profiles.
# These are design priors, not a reconstruction of a specific photographed address.
FRONT={
    "plastered_hip":(1.38,1.48,.78,2.38,.67),
    "gable_cottage":(1.22,1.42,.78,2.28,.62),
    "brick_veranda":(1.40,1.40,.77,2.25,.62),
    "block_garage_house":(1.32,1.35,.84,2.60,.60),
    "mansard_cottage":(1.22,1.30,.65,2.25,.62),
    "villa_loggia":(1.72,1.85,.45,2.56,.60),
    "exterior_stair_house":(1.38,1.52,.68,2.60,.63),
    "terrace_house":(1.75,1.75,.48,2.55,.60),
    "cantilever_villa":(2.48,2.32,.22,2.95,.40),
    "deep_eave_house":(1.34,1.48,.75,2.50,.65),
    "courtyard_house":(1.38,1.52,.72,2.45,.63),
    "private_guesthouse":(1.54,1.65,.55,2.38,.54),
}
MODERN={"cantilever_villa","terrace_house"}
GALLERIES={"villa_loggia","private_guesthouse","courtyard_house","exterior_stair_house","terrace_house"}

def stair_edge(footprint,front,party,pitch):
    ring=footprint.exterior
    run=math.ceil((pitch+.16)/.20)*.20
    candidates=[(math.dist(a,b),-i) for i,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1]))
                if (0,i)!=front and (0,i) not in party and math.dist(a,b)>=run+2.0]
    return (0,-max(candidates)[1]) if candidates else None

def garage_interval(face):
    door=next((o for o in face.openings if o.role=="door"),None)
    ranges=[(.23,face.length-.23)] if door is None else [
        (.23,door.u-.28),(door.u+door.width+.28,face.length-.23)]
    a,b=max(ranges,key=lambda ab:ab[1]-ab[0])
    width=min(3.10,b-a)
    return (a+(b-a-width)*.5,a+(b-a+width)*.5) if width>=2.15 else None

# A coherent per-building vocabulary: window proportions, grouped room
# apertures, finish palette and degree of renewal. Weights are design priors,
# not measured Adler frequencies. Geometry remains constrained by GIS.
def regional_identity(building_id, archetype, seed):
    aid=archetype.id
    if aid in MODERN:
        pool=("modern_mineral","modern_mineral","modern_timber","modern_plaster")
    elif aid=="brick_veranda":
        pool=("warm_masonry","warm_masonry","warm_masonry","rendered_base")
    else:
        pool=("lime_render","lime_render","stone_base","warm_masonry","rendered_base","renewed_render")
    style=pool[stable(building_id,seed,"regional-vocabulary")%len(pool)]
    rhythm=("regular","paired_rooms","living_room_accent","compact_service")[stable(building_id,seed,"regional-rhythm")%4]
    return dict(style=style,rhythm=rhythm,source="regional_design_prior")

def evolution(building_id,archetype,seed,identity,observations=None):
    """Design history, not dates or inferred facts about a real address.
    Preserve any measured condition supplied to the downstream compiler.
    One coherent event type, shared by openings, walls and roof surfaces.
    """
    observations=observations or {}
    ticket=stable(building_id,seed,"evolution-history")%100
    modern=archetype.id in MODERN
    if modern:phase="maintained"
    elif ticket<30:phase="original"
    elif ticket<62:phase="partial_renewal"
    elif ticket<82:phase="roof_renewal"
    else:phase="facade_renewal"
    rhythm=identity["rhythm"]
    roof_form={"regular":"plain","paired_rooms":"cross","living_room_accent":"offset_cross","compact_service":"dormer"}[rhythm] if archetype.id=="gable_cottage" else "default"
    return dict(source="inferred_design_history",phase=phase,roof_form=roof_form,
                renewal_side=stable(building_id,seed,"renewed-side")%4,
                # No per-slope recoloring if a real roof color/material is supplied.
                allow_roof_renewal=not any(observations.get(k) for k in ("roof:colour","roof:color","roof:material")))

def plan(footprint,archetype,floors,eave,party,seed,front):
    pitch=eave/floors
    identity=regional_identity(footprint.building_id.split(":upper")[0].split(":lower")[0],archetype,seed)
    rhythm=identity["rhythm"]
    stairs=stair_edge(footprint,front,party,pitch) if archetype.id=="exterior_stair_house" else None
    def profile_for(key,length):
        w,h,sill,spacing,margin=FRONT[archetype.id]
        is_front=key==front
        if not is_front and archetype.id not in MODERN:
            w*=.84 if archetype.id!="private_guesthouse" else .95
            h*=.93;spacing*=1.08
        if archetype.id not in MODERN and archetype.id not in GALLERIES and archetype.id!="block_garage_house":
            if rhythm=="paired_rooms":
                w*=.88;spacing*=.90;h*=1.04
            elif rhythm=="living_room_accent":
                w*=1.12;spacing*=1.12;h*=1.10
            elif rhythm=="compact_service" and not is_front:
                w*=.91;spacing*=1.15
        # Broad modern glazing on the public face and full-height room
        # glazing on villa sides. Preserve bay pitch and structural piers.
        if archetype.id in MODERN:
            if is_front:
                w=3.10 if archetype.id=="cantilever_villa" else 2.45
                spacing=w+.38
                sill=.18;h=min(2.62,pitch-.32);margin=.36
                # On short entrance elevations reserve a genuine central
                # door and one living-room opening on each side. Increasing
                # a regular bay to a single central window erases it on door
                # exclusion and creates an unintended blank public facade.
                if 4.65<=length<10.0:
                    gap=1.18
                    w=min(w,(length-2*margin-gap)*.5-.015)
                    spacing=w+gap
            elif archetype.id=="cantilever_villa":
                sill=.22;h=min(2.45,pitch-.36)
        # Narrow facade still gets a real usable aperture instead of blank wall.
        margin=min(margin,max(.20,(length-.52)*.25))
        w=min(w,max(.48,length-2*margin))
        sill=min(sill,max(.22,pitch-.62))
        h=min(h,pitch-sill-.075)
        h=max(.30,h)
        return Profile(archetype.id,w,h,sill,max(w+.24,spacing),margin,1.02,
                       min(2.12,pitch-.11),.14)
    profiles={}
    for ri,ring in enumerate((footprint.exterior,*footprint.holes)):
        for ei,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
            profiles[(ri,ei)]=profile_for((ri,ei),math.dist(a,b))
    profile=profiles.get(front,next(iter(profiles.values())))
    def slot(r,e,f,b,c,length):
        key=(r,e)
        if key==stairs and f==0:return "blank"
        if key!=front and c>=4 and archetype.id in {"gable_cottage","plastered_hip","deep_eave_house","block_garage_house"}:
            # One occasional service/storage bay; do not make an entire blank wall.
            if b==c-2 and stable(footprint.building_id,seed,r,e,"service")%3==0:return "blank"
        return "window"
    layout=plan_facades(footprint,eave,floors,profile,entrance_edge=front,
                       party_edges=party,slot_policy=slot,facade_profiles=profiles)
    # Keep bay centres fixed for the shared semantic ABI, but vary actual
    # aperture proportions according to room/use rather than random XY jitter.
    revised=[]
    for fc in layout.facades:
        key=tuple(map(int,fc.id.rsplit(":",2)[-2:]))
        ops=[]
        for o in fc.openings:
            if o.role!="window":ops.append(o);continue
            u0=o.u+o.width*.5
            w,h,z=o.width,o.height,o.z
            ticket=stable(footprint.building_id,seed,key[0],key[1],round(u0,4),"room-purpose")%100
            if key!=front and key!=stairs and archetype.id not in MODERN and ticket<24:
                # Bathroom/service window, aligned in the same vertical stack.
                w=min(w,max(.48,w*.52));h=min(h,.72)
                z=min((o.floor+1)*pitch-h-.10,o.floor*pitch+1.30)
            elif key==front and archetype.id not in MODERN and archetype.id not in GALLERIES and archetype.id!="block_garage_house":
                # Keep the canonical center (GPU bay ABI); group neighboring
                # room stacks through aperture proportions, not arbitrary jitter.
                bay=round(u0/profiles[key].spacing)
                if rhythm=="paired_rooms" and bay%3==2:
                    w*=.72;h*=.84;z+=.10
                elif rhythm=="living_room_accent" and bay%3==0:
                    w=min(w*1.17,profiles[key].spacing-.26,2*min(u0,fc.length-u0)-.14)
                    old_top=z+h;z=max(o.floor*pitch+.43,z-.22);h=old_top-z
                elif rhythm=="compact_service" and bay%3==1:
                    w*=.80
            elif archetype.id in MODERN and o.floor>0 and ticket<48:
                w=min(w*1.12,profiles[key].spacing-.22,2*min(u0,fc.length-u0)-.12)
            elif archetype.id in {"villa_loggia","private_guesthouse"} and o.floor==0 and ticket<50:
                h=min(h,pitch-.90);z=o.floor*pitch+.83
            ops.append(replace(o,u=u0-w*.5,width=w,height=h,z=z))
        revised.append(replace(fc,openings=tuple(ops)))
    layout=replace(layout,facades=tuple(revised))
    if archetype.id=="block_garage_house" and front is not None:
        fid=f"{footprint.building_id}:facade:{front[0]}:{front[1]}"
        faces=[]
        for fc in layout.facades:
            gate=garage_interval(fc) if fc.id==fid else None
            if gate:
                a,b=gate
                fc=replace(fc,openings=tuple(o for o in fc.openings if not
                    (o.floor==0 and o.role=="window" and o.u<b+.09 and o.u+o.width>a-.09)))
            faces.append(fc)
        layout=replace(layout,facades=tuple(faces))
    overrides={f"{footprint.building_id}:facade:{r}:{e}":p for (r,e),p in profiles.items()}
    return layout,front,overrides

def attachments(footprint,layout,front,archetype,seed,roof,eave,observed_height,obstacles):
    poly=footprint.polygon(); modules=[]
    pitch=eave/(len(layout.floor_levels)-1)
    aid=archetype.id
    front_id=None if front is None else f"{footprint.building_id}:facade:{front[0]}:{front[1]}"
    party=tuple(tuple(map(int,f.id.rsplit(":",2)[-2:])) for f in layout.facades if f.party)
    stairs=stair_edge(footprint,front,party,pitch) if aid=="exterior_stair_house" else None
    stair_id=None if stairs is None else f"{footprint.building_id}:facade:{stairs[0]}:{stairs[1]}"

    for fc in layout.facades:
        if fc.party or fc.length<.35:continue
        L=fc.length; is_front=fc.id==front_id
        windows=[o for o in fc.openings if o.role=="window"]
        door=next((o for o in fc.openings if o.role=="door"),None)
        def shape(u,U,d0,d1):
            return Polygon([fc.point(x,0,-d)[:2] for x,d in ((u,d0),(U,d0),(U,d1),(u,d1))])
        def fits(u,U,d0,d1):
            if not (0<=u<U<=L and d1>d0>=0):return False
            q=shape(u,U,d0,d1)
            return q.is_valid and q.intersection(poly).area<=1e-6 and not any(q.intersection(g).area>1e-6 for g in obstacles)
        def box(kind,u,U,z,Z,d0,d1,material="concrete",secondary=False,**extra):
            if U-u<.035 or Z-z<.018 or not fits(u,U,max(0,d0),d1):return None
            row=dict(id=f"{fc.id}:{kind}:{len(modules)}",kind=kind,facade=fc.id,u=u,U=U,
                     z=z,Z=Z,d0=d0,d1=d1,material=material,secondary=secondary,**extra)
            modules.append(row);return row
        def apron(kind,u,U,inner,outer,depth):
            if not fits(u,U,0,depth):return False
            corners=[fc.point(x,0,-d)[:2] for x,d in ((u,0),(U,0),(U,depth),(u,depth))]
            modules.append(dict(id=f"{fc.id}:{kind}:{len(modules)}",kind="roof_apron",label=kind,facade=fc.id,
                corners=corners,rim=[inner,inner,outer,outer],z=outer-.12,Z=outer,
                thickness=.12,material="roof",secondary=False))
            return True
        def deck(u,U,z,depth,kind="gallery"):
            if not any(o.floor>0 and abs(layout.floor_levels[o.floor]-z)<.05 and
                       u+.07<o.u and o.u+o.width<U-.07 for o in windows):return None
            return box(kind,u,U,z,z+.16,-.015,depth,"balcony_slab",guard=.96,open_guard=True)
        # A visible masonry/stone plinth, not intersecting the entrance.
        spans=[(.025,L-.025)] if door is None else [(.025,door.u-.06),(door.u+door.width+.06,L-.025)]
        if is_front and aid=="block_garage_house":
            gate=garage_interval(fc)
            if gate:
                a,b=gate
                spans=[(x,y) for u,U in spans for x,y in ((u,min(U,a-.04)),(max(u,b+.04),U)) if y>x]
        for u,U in spans:
            box("plinth",u,U,.025,min(.32,pitch*.13),-.01,.055,secondary=False)
        # Repeated close-range sills and selected lintels are shallow construction
        # details. The glass, frames, interiors remain in the shared shader.
        for o in windows:
            if o.floor>0 and aid in GALLERIES:continue # no sill across a potential balcony door
            u=max(.03,o.u-.085);U=min(L-.03,o.u+o.width+.085)
            box("sill",u,U,max(.02,o.z-.085),o.z-.012,-.012,.12,secondary=True)
            if aid in {"brick_veranda","plastered_hip","gable_cottage","mansard_cottage"}:
                z=o.z+o.height+.025
                if z+.08<eave:
                    box("lintel",u,U,z,z+.075,-.01,.07,secondary=True)
        if door:
            if aid in {"plastered_hip","gable_cottage","brick_veranda","mansard_cottage","deep_eave_house"}:
                lo,hi=door.u,door.u+door.width
                z=door.z+door.height
                if lo>.12 and hi<L-.12 and z+.11<eave:
                    box("entry_jamb",lo-.10,lo-.015,.08,z+.095,0,.075,secondary=True)
                    box("entry_jamb",hi+.015,hi+.10,.08,z+.095,0,.075,secondary=True)
                    box("entry_lintel",lo-.10,hi+.10,z+.015,z+.095,0,.075,secondary=True)
            box("entry_step",max(.03,door.u-.16),min(L-.03,door.u+door.width+.16),
                .015,.072,-.015,.40,secondary=False)
        # The garage is a reserved ground-floor aperture zone: no windows or
        # house entrance behind it. Use a frame and segmented common panel.
        if is_front and aid=="block_garage_house":
            gate=garage_interval(fc)
            if gate:
                a,b=gate; high=min(2.29,pitch-.25)
                if box("garage",a,b,.055,high,-.008,.07,"guard"):
                    box("gate_jamb",a-.055,a+.035,.035,high+.075,-.01,.11)
                    box("gate_jamb",b-.035,b+.055,.035,high+.075,-.01,.11)
                    box("gate_lintel",a-.055,b+.055,high,high+.075,-.01,.11)
                    for k in range(1,4):
                        z=.055+(high-.055)*k/4
                        box("gate_seam",a+.04,b-.04,z-.012,z+.012,.071,.085,secondary=True)
        # Roofed verandas/porches are actually sloped and supported. Do not
        # introduce a slab crossing the upper window zone.
        if is_front and door and aid not in {"plastered_hip","terrace_house"}:
            wide=aid in {"brick_veranda","courtyard_house","private_guesthouse"}
            u,U=(.22,L-.22) if wide else (max(.20,door.u-.58),min(L-.20,door.u+door.width+.58))
            depth=1.42 if wide else 1.12
            low=door.z+door.height+.13
            upper=min(pitch-.07,eave-.07)
            if upper-low>.08:
                outer=max(low,upper-.25)
                # If door is tall, use a shallow fall, never obstruct access.
                assembly_start=len(modules)
                if apron("veranda_cover" if wide else "porch_cover",u,U,upper,outer,depth):
                    if aid!="cantilever_villa":
                        n=max(1,math.ceil((U-u)/2.8))
                        for j in range(n+1):
                            c=u+.08+(U-u-.16)*j/n
                            box("porch_post",c-.055,c+.055,.025,outer-.12,depth-.15,depth-.035)
                    if wide:
                        box("veranda_floor",u,U,.01,.095,-.015,depth,secondary=False)
                    for row in modules[assembly_start:]:row["assembly"]=fc.id+":porch"
        # Separate domestic galleries, individual guest rooms and stair-house
        # balconies. All retain a real semantic access aperture.
        if aid in GALLERIES and fc.id!=stair_id and not fc.courtyard:
            if is_front or (aid=="villa_loggia" and L>9.5):
                for floor in range(1,len(layout.floor_levels)-1):
                    usable=sorted((o for o in windows if o.floor==floor),key=lambda o:o.u)
                    if not usable:continue
                    rhythm=regional_identity(footprint.building_id,archetype,seed)["rhythm"]
                    if aid=="private_guesthouse":
                        # Paired-room galleries or individual balconies:
                        # do not change the actual canonical window centers.
                        groups=[usable[i:i+2] for i in range(0,len(usable),2)] if rhythm in {"paired_rooms","living_room_accent"} else [(o,) for o in usable]
                    elif aid=="exterior_stair_house":
                        groups=[(min(usable,key=lambda o:abs(o.u+o.width*.5-L*.5)),)]
                    elif aid=="courtyard_house":
                        groups=[usable[:max(1,(len(usable)+1)//2)]]
                    elif aid=="villa_loggia" and rhythm=="paired_rooms" and len(usable)>=3:
                        groups=[usable[i:i+2] for i in range(0,len(usable),2)]
                    else:
                        groups=[usable]
                    for j,group in enumerate(groups):
                        a=max(.12,min(o.u for o in group)-.22)
                        b=min(L-.12,max(o.u+o.width for o in group)+.22)
                        if b-a<=1.05:continue
                        depth={"villa_loggia":1.65,"private_guesthouse":.92,
                               "courtyard_house":1.38,"exterior_stair_house":1.05,
                               "terrace_house":1.50}[aid]
                        # Side galleries read as shallow cantilevered balconies,
                        # not a continuous cage of posts around the entire villa.
                        # Split groups are shallow independent cantilevers.
                        # Deep supported galleries use one uninterrupted deck;
                        # duplicated posts at neighboring group ends disappear.
                        if aid=="villa_loggia" and (not is_front or len(groups)>1):depth=.92
                        elif aid=="private_guesthouse" and len(group)>1:depth=1.20
                        elif aid=="courtyard_house" and rhythm=="compact_service":depth=1.08
                        z=layout.floor_levels[floor]
                        row=deck(a,b,z,depth)
                        if row and aid=="villa_loggia" and is_front and len(groups)==1:
                            assembly=fc.id+f":villa_gallery:{floor}:{j}"
                            row["assembly"]=assembly
                            n=max(1,math.ceil((b-a)/3.8))
                            for k in range(n+1):
                                c=a+.10+(b-a-.20)*k/n
                                box("gallery_column",c-.115,c+.115,
                                    max(.025,z-pitch+.16 if floor>1 else .025),z,
                                    depth-.28,depth-.05,assembly=assembly)
        # Masonry corner piers and storey stringcourses: never cover an
        # aperture or a party wall.
        if aid in {"plastered_hip","gable_cottage","brick_veranda","mansard_cottage","deep_eave_house"} and is_front:
            for a,b in ((.035,.25),(L-.25,L-.035)):
                if not any(o.u<b+.035 and o.u+o.width>a-.035 for o in fc.openings):
                    box("corner_pier",a,b,.33,eave-.16,0,.065,secondary=False)
            if aid in {"plastered_hip","brick_veranda","deep_eave_house"}:
                for z in layout.floor_levels[1:-1]:
                    if not any(o.z<z+.07 and o.z+o.height>z-.07 for o in fc.openings):
                        box("stringcourse",.035,L-.035,z-.055,z+.055,0,.08,secondary=False)
        if fc.id==stair_id:
            # Side wall is intentionally window-free at ground level. Choose
            # one actual upper opening for a landing, with a safe run.
            n=math.ceil((pitch+.16)/.20)
            target=[]
            for o in windows:
                if o.floor!=1:continue
                a=max(.12,o.u-.18); b=min(L-.12,o.u+o.width+.18)
                if o.u<=a+.07 or o.u+o.width>=b-.07:continue
                for reverse,run_start,run_end in ((False,.12,a),(True,b,L-.12)):
                    if run_end-run_start>=n*.20 and fits(run_start,run_end,0,1.10) and fits(a,b,0,1.10):
                        target.append((run_end-run_start,o.id,reverse,run_start,run_end,a,b))
            if target:
                _,_,reverse,u,U,a,b=max(target)
                assembly_start=len(modules)
                if deck(a,b,pitch,1.10,"landing"):
                    box("stair",u,U,.02,pitch+.16,-.012,1.10,steps=n,reverse_steps=reverse)
                    # Two continuous sloped handrail cards and their end posts.
                    # Shared cutout mask supplies fine bars; no per-picket mesh.
                    z0=.10 if not reverse else pitch+.16
                    z1=pitch+.16 if not reverse else .10
                    modules.append(dict(id=f"{fc.id}:stair_guard",kind="stair_guard",facade=fc.id,
                        u=u,U=U,z=z0,Z=z1,d0=0.,d1=1.10,guard=.95,material="pcg_cutout_balcony",
                        secondary=False))
                    # Ground-supported outer landing, not a floating flight.
                    c=(a+b)*.5
                    box("stair_column",c-.10,c+.10,.025,pitch-.02,.85,1.05,secondary=False)
                    for row in modules[assembly_start:]:row["assembly"]=fc.id+":stair"
        # A real downpipe only on unobstructed non-party eave walls, clear
        # of windows and doors; use the shared coated-metal detail class.
        if roof!="flat" and fc.length>3.0 and fc.id!=stair_id:
            for c in (.25,L-.25):
                if any(o.u-.13<c+.055 and o.u+o.width+.13>c-.055 for o in fc.openings):continue
                if any(m.get("facade")==fc.id and m.get("kind") in {"gallery","landing","roof_apron","porch_post","veranda_floor"} and m.get("u",L)<c+.10 and m.get("U",0)>c-.10 for m in modules):continue
                if box("downpipe",c-.045,c+.045,.18,eave-.07,.075,.165,secondary=True):break
        # Flat-roof modern homes receive an articulated horizontal edge
        # and a separate entrance; no extra height above an observed top.
        if roof=="flat" and aid=="terrace_house" and not observed_height:
            box("parapet",.03,L-.03,eave-.07,eave+.42,-.01,.09)
    return modules

def roof_aprons(footprint,layout,shell,archetype,roof,obstacles,depth_by_facade=None):
    """Continue actual roof planes past the wall, with a shared miter at corners.

    Split gable/verge edges where roof facets meet; a hip overhang does not
    become an unrelated horizontal strip. Thickness belongs to the fascia,
    not another red tile surface. Party/obstructed edges are explicit omissions.
    """
    if roof=="flat" and archetype.id!="cantilever_villa":return [],[]
    depth=.72 if archetype.id=="deep_eave_house" else .55 if archetype.id=="cantilever_villa" else .43
    poly=footprint.polygon()
    faces=[f for f in layout.facades if not f.courtyard]
    triangles=[]
    for f in shell.surfaces:
        if f.role!="roof":continue
        pts=[shell.vertices[i] for i in f.vertices]
        region=Polygon([p[:2] for p in pts])
        a,b,c=pts[:3]
        ux,uy,uz=(v-u for u,v in zip(a,b));vx,vy,vz=(v-u for u,v in zip(a,c))
        nx,ny,nz=uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
        if abs(nz)>1e-10:triangles.append((region,a,nx/nz,ny/nz,pts))
    def plane(t,xy):
        _,a,x,y,_=t
        return a[2]-x*(xy[0]-a[0])-y*(xy[1]-a[1])
    def joint(a,b):
        q=sum(x*y for x,y in zip(a,b))
        if q<-.68:return a
        v=tuple((x+y)/(1+q) for x,y in zip(a,b))
        n=math.hypot(*v)
        return tuple(x*min(1.,2.3/n) for x in v)
    depth_by_facade=depth_by_facade or {}
    def create(active,d):
        rows=[];bad=set()
        def local_depth(i):return d*min(1.,depth_by_facade.get(faces[i].id,depth)/depth)
        def offset(i,j):
            a,b=faces[i].outward,faces[j].outward
            da,db=local_depth(i),local_depth(j)
            if abs(da-db)<1e-8:return tuple(x*da for x in joint(a,b))
            q=sum(x*y for x,y in zip(a,b));den=1-q*q
            if den<.025:return tuple((x*da+y*db)*.5 for x,y in zip(a,b))
            A=(da-q*db)/den;B=(db-q*da)/den
            v=tuple(A*x+B*y for x,y in zip(a,b));mag=math.hypot(*v)
            return tuple(x*min(1.,2.3*max(da,db)/max(mag,1e-8)) for x in v)
        for i,fc in enumerate(faces):
            if i not in active:continue
            n=fc.outward
            p,q=fc.start,fc.end
            edge=LineString([p,q])
            single=tuple(x*local_depth(i) for x in n)
            t0=offset(i,(i-1)%len(faces)) if (i-1)%len(faces) in active else single
            t1=offset(i,(i+1)%len(faces)) if (i+1)%len(faces) in active else single
            cuts=[0.,fc.length]
            for _,_,_,_,pts in triangles:
                for v in pts:
                    point=Point(v[:2])
                    if edge.distance(point)<1e-6:
                        u=edge.project(point)
                        if 1e-5<u<fc.length-1e-5:cuts.append(u)
            # Keep original facade endpoints bit-identical across adjacent
            # eaves. Rounding the length can move the terminal interpolation
            # by ~1e-7 m, enough to split a topological miter key.
            cuts=[0.,*sorted({round(x,7) for x in cuts[2:]}),fc.length]
            # A skew verge cannot simply extrude a ridge crossing along
            # its wall normal: that moves it off the intersection of the
            # two real roof planes and creates a kink in the outer crest.
            # Intersect the true crease with the offset verge line instead.
            tangent=((q[0]-p[0])/fc.length,(q[1]-p[1])/fc.length)
            def crease_offset(u):
                xy=tuple(edge.interpolate(u).coords[0])
                adjacent=[t for t in triangles if t[0].distance(Point(xy))<1e-5]
                slopes={}
                for t in adjacent:
                    slopes.setdefault((round(t[2],7),round(t[3],7)),t)
                if len(slopes)!=2:return single
                first,second=slopes.values()
                g=(first[2]-second[2],first[3]-second[3])
                along=sum(x*y for x,y in zip(g,tangent))
                if abs(along)<1e-7:return single
                shift=(plane(first,xy)-plane(second,xy)-sum(x*y for x,y in zip(g,single)))/along
                # A nearly parallel or exceptional multi-facet crossing
                # must not make an arbitrarily long or inverted apron.
                if abs(shift)>2.3*local_depth(i):return single
                return tuple(v+shift*t for v,t in zip(single,tangent))
            offsets={u:crease_offset(u) for u in cuts[1:-1]}
            for j,(u,U) in enumerate(zip(cuts,cuts[1:])):
                if U-u<1e-5:continue
                a=p if j==0 else tuple(edge.interpolate(u).coords[0])
                b=q if j==len(cuts)-2 else tuple(edge.interpolate(U).coords[0])
                m=Point(edge.interpolate((u+U)/2))
                ts=[t for t in triangles if t[0].distance(m)<1e-5]
                if not ts:bad.add(i);continue
                t=ts[0]
                na=t0 if j==0 else offsets[u]
                nb=t1 if j==len(cuts)-2 else offsets[U]
                A=tuple(x+y for x,y in zip(a,na));B=tuple(x+y for x,y in zip(b,nb))
                corners=[a,b,B,A];area=Polygon(corners)
                if not area.is_valid or area.area<1e-5 or area.intersection(poly).area>1e-5 or any(area.intersection(o).area>1e-5 for o in obstacles):
                    bad.add(i);continue
                # Match shared junction height exactly across both neighboring
                # roof planes; use the local vertex's lowest extrapolated value.
                def outer_z(inner,outer):
                    adjacent=[t for t in triangles if t[0].distance(Point(inner))<1e-5]
                    return min(plane(x,outer) for x in adjacent) if adjacent else plane(t,outer)
                h=[plane(t,a),plane(t,b),outer_z(b,B),outer_z(a,A)]
                if depth_by_facade:
                    # Mixed-depth eaves can fold at a reentrant corner.
                    # Reject any possible tessellation with a too-steep or
                    # microscopic face before it reaches the metric UV ABI.
                    pp=[(*xy,z) for xy,z in zip(corners,h)]
                    def valid_triangle(i,j,k):
                        u=[pp[j][v]-pp[i][v] for v in range(3)]
                        w=[pp[k][v]-pp[i][v] for v in range(3)]
                        N=(u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0])
                        return abs(N[2])>1e-6 and abs(N[2])>math.hypot(*N)*.56
                    if not all(valid_triangle(*ijk) for ijk in ((0,1,2),(0,2,3),(0,1,3),(1,2,3))):
                        bad.add(i);continue
                rows.append(dict(id=f"{fc.id}:roof_apron:{j}",kind="roof_apron",label="main_eave",facade=fc.id,
                    corners=corners,rim=h,z=min(h)-.12,Z=min(h),thickness=.12,
                    material="roof",secondary=False,assembly=footprint.building_id+":main_eaves"))
        # Reject overlapping offset strips instead of producing coplanar faces.
        for j,a in enumerate(rows):
            pa=Polygon(a["corners"])
            for b in rows[j+1:]:
                if pa.intersection(Polygon(b["corners"])).area>1e-5:
                    bad.update(i for i,f in enumerate(faces) if a["id"].startswith(f.id+":") or b["id"].startswith(f.id+":"))
        return rows,bad
    active={i for i,f in enumerate(faces) if not f.party and f.length>.35}
    omitted=[f.id+":roof_apron:party_or_short" for i,f in enumerate(faces) if i not in active]
    # Preserve the largest coherent ring that fits actual nearby buildings.
    for d in (depth,depth*.72,depth*.46):
        rows,bad=create(active,d)
        if not bad:return rows,omitted
    while active:
        rows,bad=create(active,depth*.46)
        if not bad:return rows,omitted
        omitted.extend(faces[i].id+":roof_apron:obstructed_or_invalid" for i in sorted(bad))
        active-=bad
    return [],omitted
