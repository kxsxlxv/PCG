"""A03 retail-only planning prototype; no shared dispatch or mesh mutations."""
from dataclasses import replace
import math
from shapely.geometry import Polygon
from pcg import adler
from pcg.architecture import Profile, plan_facades
from pcg.archetypes import stable

N, M, G, C = ("neighbourhood_retail", "mall_service_box",
              "glass_shopping_centre", "covered_shopping_gallery")
IDS = (N, M, G, C)

def select(footprint, tags, seed, floors, year=None, roof=None):
    """Geometry/tag-aware prior; inferred subtype, not an OSM observation."""
    area = footprint.polygon().area
    tag = tags.get("shop") or tags.get("building")
    if tag == "supermarket":
        weights = (20, 72, 4, 4) if area >= 500 else (70, 24, 3, 3)
    elif tag in ("mall", "department_store") or area >= 1800:
        weights = (3, 45, 37, 15)
    elif area < 350:
        weights = (82, 9, 3, 6)
    else:
        weights = (35, 29, 19, 17)
    if year is not None and year < 1995:
        weights = (weights[0]*2, weights[1]*2, max(1, weights[2]//5), weights[3])
    if roof and roof != "flat":
        weights = (weights[0]*3, weights[1], max(1, weights[2]//4), weights[3])
    candidates = [(adler.BY_ID[key], w) for key,w in zip(IDS,weights)
                  if adler.BY_ID[key].levels[0] <= floors <= adler.BY_ID[key].levels[1]]
    if not candidates:
        return None
    ticket = stable(footprint.building_id, seed, "retail-v1") % sum(w for _,w in candidates)
    for a,w in candidates:
        if ticket < w:
            return a
        ticket -= w

def plan(footprint, archetype, floors, eave, party, seed, direction=None):
    """Public frontage/entry composition, blind service facades and clerestories."""
    key = archetype.id
    if key not in IDS or archetype.use != "retail":
        raise ValueError("A03 accepts retail only")
    if not archetype.levels[0] <= floors <= archetype.levels[1] or eave/floors < 1.8:
        raise ValueError("incompatible retail dimensions")
    front = adler._front_edge(footprint, party, direction)
    pitch = eave/floors
    # Ground glazing and signage band are legible at aviation distance.
    width, spacing, sill, head, door = {
        N:(2.65,3.3,.22,.75,1.8),
        M:(3.8,4.7,.18,.95,2.4),
        G:(2.8,3.1,.15,.46,2.6),
        C:(3.15,3.7,.18,.64,2.2),
    }[key]
    default = Profile(key,width,max(.45,pitch-sill-head),sill,spacing,.38,
                      door,min(2.85,pitch-.22),.16)
    public = set()
    ring = footprint.exterior
    if front is not None:
        i = front[1]
        a,b = ring[i],ring[(i+1)%len(ring)]
        dx,dy = (b[0]-a[0])/math.dist(a,b),(b[1]-a[1])/math.dist(a,b)
        public.add(front)
        # Curved GIS frontages remain a sequence of real facets; never
        # replace them by a rectangular facade.
        for j in range(len(ring)):
            u,v = ring[j],ring[(j+1)%len(ring)]
            le = math.dist(u,v)
            dot = ((v[0]-u[0])*dx+(v[1]-u[1])*dy)/le
            if (0,j) not in party and dot >= .70:
                public.add((0,j))
        if key == G:
            neighbors = [(math.dist(ring[j],ring[(j+1)%len(ring)]),j)
                         for j in ((i-1)%len(ring),(i+1)%len(ring)) if (0,j) not in party]
            if neighbors:
                le,j=max(neighbors)
                if le>=5:
                    public.add((0,j))
    overrides={}
    for ri,r in enumerate((ring,*footprint.holes)):
        for ei,(a,b) in enumerate(zip(r,r[1:]+r[:1])):
            le=math.dist(a,b)
            if (ri,ei) in public and 1.25<=le<width+2*default.margin:
                w=le-.44
                overrides[(ri,ei)]=replace(default,window_width=w,spacing=w+.18,margin=.21,
                                           door_width=min(default.door_width,max(.6,le-.5)))
            elif (ri,ei) not in public:
                overrides[(ri,ei)]=replace(default,window_width=1.35,spacing=4.8,margin=.55,
                                           sill=max(.25,pitch*.68),window_height=max(.25,pitch*.18))
    def slot(r,e,f,bay,count,length):
        if r or (r,e) in party:
            return "blank"
        if (r,e) not in public:
            return "window" if key==C and f==floors-1 and bay%3==0 else "blank"
        if f==0:
            # Big-box glazing concentrated around the entrance, not a row of office windows.
            if key==M and abs(bay-(count-1)/2)>max(1,count*.19):
                return "blank"
            return "window"
        if key==M:
            return "blank"
        if key==N:
            return "window" if bay%3!=2 else "blank"
        if key==C:
            return "window" if bay%4!=3 else "blank"
        # Glass atrium dominates the public facade; solid bookends on long edges.
        return "window" if count<5 or 0<bay<count-1 else "blank"
    layout=plan_facades(footprint,eave,floors,default,party_edges=party,
                        entrance_edge=front,slot_policy=slot,facade_profiles=overrides)
    return layout,front,{f"{footprint.building_id}:facade:{r}:{i}":p
                         for (r,i),p in overrides.items()}

def attachments(footprint, layout, front, archetype, seed, roof, eave,
                observed_height, obstacles=()):
    """Atomic facade bands and roof plant. No collision/party-wall exceptions."""
    key=archetype.id
    poly=footprint.polygon()
    pitch=eave/(len(layout.floor_levels)-1)
    modules=[]
    occupied=[]
    front_id=None if front is None else f"{footprint.building_id}:facade:{front[0]}:{front[1]}"
    def free(shape,z,Z,external):
        return (shape.is_valid and shape.area>1e-8
                and (not external or (shape.intersection(poly).area<=1e-6
                    and not any(shape.intersection(g).area>1e-6 for g in obstacles)))
                and not any(z<hi-1e-6 and Z>lo+1e-6 and shape.intersection(q).area>1e-6
                            for q,lo,hi in occupied))
    for fc in layout.facades:
        if fc.party or fc.courtyard or fc.length<2:
            continue
        L=fc.length
        front_wall=fc.id==front_id
        door=next((o for o in fc.openings if o.role=="door"),None)
        def box(kind,u,U,z,Z,d,material="concrete",secondary=False):
            if not (.04<=u<U<=L-.04 and 0<=z<Z<=eave+1e-8 and d>.02):
                return
            if U-u<.09 or Z-z<.035:
                return
            if any(u<o.u+o.width+.025 and U>o.u-.025 and
                   z<o.z+o.height+.025 and Z>o.z-.025 for o in fc.openings):
                return
            shape=Polygon([fc.point(x,0,-v)[:2] for x,v in ((u,0),(U,0),(U,d),(u,d))])
            if not free(shape,z,Z,True):
                return
            occupied.append((shape,z,Z))
            modules.append(dict(id=f"{fc.id}:retail:{kind}:{len(modules)}",
                kind=kind,facade=fc.id,u=u,U=U,z=z,Z=Z,d0=-.015,d1=d,
                material=material,secondary=secondary))
        if door and front_wall:
            # Cantilever canopy, no fabricated supports extending into the street.
            u,U=max(.08,door.u-.55),min(L-.08,door.u+door.width+.55)
            z=max(o.z+o.height for o in fc.openings if o.floor==0 and
                  u<o.u+o.width+.025 and U>o.u-.025)+.055
            depth={N:.9,M:1.55,G:1.8,C:1.35}[key]
            box("retail_canopy",u,U,z,min(z+.15,pitch-.20,eave-.02),depth)
        # Below the cap, preserving even observed building height.
        if roof=="flat":
            box("retail_coping",.08,L-.08,eave-.17,eave-.015,.105)
        if key in (N,M,C) and front_wall:
            z=pitch-.30
            box("retail_fascia",.13,L-.13,z,z+.22,.12,"guard")
        if key==G and fc.openings:
            # Horizontal opaque spandrel stripes between the actual apertures.
            for f in range(1,len(layout.floor_levels)-1):
                z=f*pitch-.19
                box("retail_spandrel",.12,L-.12,z,z+.13,.10,"guard",f%2==0)
            for u in (.16,L-.50):
                box("retail_portal_pier",u,u+.32,.1,eave-.23,.22,"concrete")
        if key==M and not fc.openings:
            # Long wall panel rhythm, no artificial windows or fake loading doors.
            n=min(12,int(L/6.))
            for i in range(1,n):
                u=L*i/n
                box("retail_panel_joint",u-.065,u+.065,.18,eave-.23,.06,
                    "guard",True)
    # An observed top is a hard envelope: no guessed roof furniture above it.
    if roof!="flat" or observed_height:
        return modules
    ring=footprint.exterior
    a,b=max(zip(ring,ring[1:]+ring[:1]),key=lambda edge:math.dist(*edge))
    L=math.dist(a,b)
    tx,ty=(b[0]-a[0])/L,(b[1]-a[1])/L
    p=poly.representative_point()
    area=poly.area
    def roofbox(kind,x,y,w,d,h,mat,secondary):
        corners=[(x+tx*u-ty*v,y+ty*u+tx*v) for u,v in
                 ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
        q=Polygon(corners)
        if not poly.buffer(-.35).covers(q) or not free(q,eave-.025,eave+h,False):
            return
        occupied.append((q,eave-.025,eave+h))
        modules.append(dict(id=f"{footprint.building_id}:retail:{kind}:{len(modules)}",
            kind=kind,corners=corners,z=eave-.025,Z=eave+h,material=mat,secondary=secondary))
    if key in (C,M,G) and area>=180:
        n=min(3,max(1,int(area/450)))
        w=min(8.,max(2.8,L*.16))
        for i in range(n):
            off=(i-(n-1)/2)*(w+1.4)
            roofbox("retail_skylight",p.x+tx*off,p.y+ty*off,w,1.6,.38,"glass_proxy",False)
    n=min(5,max(1,int(area/220)))
    for i in range(n):
        off=(i-(n-1)/2)*2.8
        roofbox("retail_hvac",p.x+tx*off-ty*2.7,p.y+ty*off+tx*2.7,
                2.0,1.25,.78,"concrete",True)
    return modules
