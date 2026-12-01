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
        N:(2.65,3.12,.18,.95,2.2),
        M:(4.0,4.52,.18,1.02,3.0),
        G:(3.25,3.43,.12,.68,3.0),
        C:(3.25,3.65,.18,1.02,2.5),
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
                # No scattered secondary storefront islands on a distant
                # parallel facet of a deep concave service box.
                if key != M or j in {i,(i-1)%len(ring),(i+1)%len(ring)}:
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
            if key==M and abs(bay-(count-1)/2)>max(1.6,min(4.5,count*.24)):
                return "blank"
            return "window"
        if key==M:
            # Multi-storey commercial entry atrium on the actual main GIS
            # frontage. A central vertical stack of large bays, not an
            # opaque decorative screen or windows on service walls.
            if (r,e)==front and floors>=2 and length>=14.:
                radius=1.6 if count<=8 else 2.25 if count<=15 else 3.25
                return "window" if abs(bay-(count-1)/2)<=radius else "blank"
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

def parapet_sections(footprint, party, width=.18):
    """Continuous mitered roof-edge strips on exact exposed GIS edges.

    Inward geometry never expands the ground footprint. Each adjacent strip
    shares exactly its radial edge, no arbitrary 8 cm terminal gap. Reject
    unstable corners, self-intersecting offsets or thin fragmented roofs.
    """
    ring=footprint.exterior
    poly=footprint.polygon()
    normals=[]
    for a,b in zip(ring,ring[1:]+ring[:1]):
        length=math.dist(a,b)
        normals.append((-(b[1]-a[1])/length,(b[0]-a[0])/length))
    inner=[]
    for i,a in enumerate(ring):
        u,v=normals[i-1],normals[i]
        den=1.+u[0]*v[0]+u[1]*v[1]
        if den<.12:return []
        point=tuple(a[j]+width*(u[j]+v[j])/den for j in (0,1))
        if math.dist(a,point)>4.*width:return []
        inner.append(point)
    hole=Polygon(inner)
    outer=Polygon(ring)
    if not hole.is_valid or hole.area<=1e-7 or not outer.covers(hole):return []
    quads=[(a,ring[(i+1)%len(ring)],inner[(i+1)%len(ring)],inner[i])
           for i,a in enumerate(ring)]
    parts=[Polygon(q) for q in quads]
    if any(not q.is_valid or q.area<=1e-8 or not poly.covers(q) for q in parts):return []
    from shapely.ops import unary_union
    merged=unary_union(parts)
    if merged.symmetric_difference(outer.difference(hole)).area>1e-6:return []
    if sum(q.area for q in parts)-merged.area>1e-6:return []
    party=set(party)
    return [(i,q) for i,q in enumerate(quads) if (0,i) not in party]

def attachments(footprint, layout, front, archetype, seed, roof, eave,
                observed_height, obstacles=()):
    """Atomic facade bands and roof plant. No collision/party-wall exceptions."""
    key=archetype.id
    poly=footprint.polygon()
    pitch=eave/(len(layout.floor_levels)-1)
    modules=[]
    occupied=[]
    party=tuple(tuple(map(int,fc.id.rsplit(':',2)[-2:])) for fc in layout.facades if fc.party)
    parapets=parapet_sections(footprint,party) if roof=="flat" and not observed_height else []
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
            # Inferred-height flat roofs may receive a modest upstand; an
            # observed top remains an absolute limit for every module.
            limit=eave+.38 if kind=="retail_parapet" and roof=="flat" and not observed_height else eave
            if not (.04<=u<U<=L-.04 and 0<=z<Z<=limit+1e-8 and d>.02):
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
            return modules[-1]
        if door and front_wall:
            # One civic-scale entrance and continuous storefront shelter;
            # never run a slab through an aperture or through a neighbour.
            ground=[o for o in fc.openings if o.floor==0]
            span={N:12.,M:22.,G:8.,C:24.}[key]
            center=door.u+door.width*.5
            if key in (M,C,N):
                group=[o for o in ground if abs(o.u+o.width*.5-center)<=span*.5] or [door]
                u=max(.12,min(o.u for o in group)-.30)
                U=min(L-.12,max(o.u+o.width for o in group)+.30)
            else:
                u,U=max(.10,center-span*.5),min(L-.10,center+span*.5)
            touching=[o for o in ground if u<o.u+o.width+.025 and U>o.u-.025]
            head=max(o.z+o.height for o in touching)+.065
            cap=pitch-.06
            if roof=="flat" and len(layout.floor_levels)==2:cap=min(cap,eave-.20)
            # A wider canopy needs a readable leading edge, not a 15 cm
            # thumbnail at the centre of a 60 m long blank facade.
            dep={N:1.10,M:1.90,G:1.75,C:1.45}[key]
            thick={N:.20,M:.28,G:.24,C:.23}[key]
            canopy=box("retail_canopy",u,U,head,min(head+thick,cap-.12),dep)
            if canopy:
                fascia0=canopy["Z"]+.025
                # Main signboard is an unlettered architectural band. No
                # invented tenant/logo, no fictitious material assignment.
                box("retail_fascia",u,U,fascia0,min(cap,fascia0+.60),.23)
                # Full-height portal jambs can fit only in solid wall gaps.
                for side in (-1,1):
                    edge=door.u if side<0 else door.u+door.width
                    u0,u1=(edge-.48,edge-.065) if side<0 else (edge+.065,edge+.48)
                    box("retail_portal_pier",u0,u1,.08,head-.025,.36)
                # Repeated compact brackets in solid bays below the
                # canopy. Secondary and never replace the load-bearing shell.
                for left,right in zip(sorted(touching,key=lambda o:o.u),
                                      sorted(touching,key=lambda o:o.u)[1:]):
                    gap=right.u-left.u-left.width
                    if gap>=.32:
                        mid=left.u+left.width+gap*.5
                        box("retail_bracket",mid-.11,mid+.11,head-.34,head-.025,dep*.48,
                            secondary=True)
            else:
                # Limited clearance on irregular or adjacent GIS fronts:
                # try a compact entrance cover rather than losing all shelter.
                u0,U0=max(.08,door.u-.30),min(L-.08,door.u+door.width+.30)
                h=max(o.z+o.height for o in ground if u0<o.u+o.width+.025 and U0>o.u-.025)+.055
                box("retail_canopy",u0,U0,h,min(h+.17,cap),min(dep,.85))
            # Tall mall entrance atrium: actual multi-level aperture axis
            # and flanking opaque architectural pilasters. Preserve every
            # window rectangle and the observed shell; no phantom volume.
            if key==M and eave-pitch>1.3:
                upper=[o for o in fc.openings if o.floor>0]
                if upper:
                    left=min(o.u for o in upper);right=max(o.u+o.width for o in upper)
                    for u,U in ((left-.52,left-.065),(right+.065,right+.52)):
                        box("retail_atrium_pier",max(.04,u),min(L-.04,U),pitch+.08,eave-.20,.38)
                    z=max(o.z+o.height for o in upper)+.06
                    box("retail_atrium_crown",max(.04,left-.52),min(L-.04,right+.52),
                        z,min(z+.38,eave-.23),.24)
                else:
                    # Small/infeasible facade: retain a solid entry accent.
                    w=min(11.,max(door.width+2.,L*.20))
                    box("retail_entry_screen",max(.15,center-w*.5),min(L-.15,center+w*.5),
                        pitch+.08,eave-.24,.34)
        # Re-establish a real visible roof edge on inferred flat roofs.
        # Party/courtyard and concave corners still follow exact GIS guards.
        if roof=="flat":
            if observed_height:
                box("retail_coping",.08,L-.08,eave-.17,eave-.015,.105)
            elif not parapets:
                # Conservative fallback on invalid/acute offset geometry.
                box("retail_parapet",.08,L-.08,eave-.18,eave+.32,.12)
        if key==G and fc.openings:
            # Readable curtainwall spandrel band, aligned to storey datum.
            for f in range(1,len(layout.floor_levels)-1):
                z=f*pitch-.32
                box("retail_spandrel",.12,L-.12,z,z+.23,.15,"concrete",f%2==0)
            for u in (.16,L-.58):
                box("retail_portal_pier",u,u+.40,.1,eave-.23,.24,"concrete")
        if key==M:
            # Real macro-scale bay rhythm on large blind panels, including
            # the unglazed portion of the public face. No fake loading doors.
            n=min(12,int(L/6.))
            for i in range(1,n):
                u=L*i/n
                width=.36 if eave<7. else .52
                box("retail_panel_joint",u-width*.5,u+width*.5,.20,eave-.24,
                    .18,"concrete",True)
            if eave-pitch>1.0 and L>=10:
                z=pitch+.06
                box("retail_upper_band",.12,L-.12,z,min(z+.38,eave-.26),.12)
    # An observed top is a hard envelope: no guessed roof furniture above it.
    if roof!="flat" or observed_height:
        return modules
    # Atomic roof-edge assembly, inside footprint, no corner gaps. Start
    # above the exact shell roof; a small overlap anchors each prism.
    if parapets:
        z,Z=eave-.025,eave+.32
        if all(free(Polygon(q),z,Z,False) for _,q in parapets):
            for i,corners in parapets:
                occupied.append((Polygon(corners),z,Z))
                modules.append(dict(id=f"{footprint.building_id}:retail:retail_parapet:{i}",
                    kind="retail_parapet",corners=corners,z=z,Z=Z,
                    material="concrete",secondary=False,
                    assembly=f"{footprint.building_id}:retail:roof-edge"))
    ring=footprint.exterior
    a,b=max(zip(ring,ring[1:]+ring[:1]),key=lambda edge:math.dist(*edge))
    L=math.dist(a,b)
    tx,ty=(b[0]-a[0])/L,(b[1]-a[1])/L
    p=poly.representative_point()
    area=poly.area
    def rect(x,y,w,d):
        return [(x+tx*u-ty*v,y+ty*u+tx*v) for u,v in
                 ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
    def assembly(label,x,y,parts,secondary):
        # Real supported three-dimensional roof plant. Test complete group
        # before committing any primitive; all members share the LOD atom.
        staged=[]
        for kind,w,d,lo,hi,mat in parts:
            corners=rect(x,y,w,d)
            q=Polygon(corners);z,Z=eave+lo,eave+hi
            if not poly.buffer(-.35).covers(q) or not free(q,z,Z,False):
                return False
            if any(z<high-1e-6 and Z>low+1e-6 and q.intersection(other).area>1e-6
                   for other,low,high,_ in staged):return False
            if lo>0 and not any(abs(lo-(high-eave))<1e-6 and other.buffer(1e-8).covers(q)
                                for other,low,high,_ in staged):
                # Small overhanging sheet cap is allowed only if its
                # contact patch covers the entire previous support.
                if kind!="retail_plant_cap" or not any(abs(lo-(high-eave))<1e-6 and q.covers(other)
                                                        for other,low,high,_ in staged):return False
            staged.append((q,z,Z,dict(kind=kind,corners=corners,z=z,Z=Z,material=mat,secondary=secondary)))
        aid=f"{footprint.building_id}:retail:{label}:{len(modules)}"
        for q,z,Z,m in staged:
            occupied.append((q,z,Z))
            modules.append(dict(m,id=f"{aid}:{m['kind']}",assembly=aid))
        return True
    if key in (C,M,G) and area>=140:
        # Opaque roof curb beneath existing provisional glazing geometry.
        # The window/glass material remains exclusively A06's responsibility.
        n=min(3,max(1,int(area/450)))
        w=min(8.,max(2.8,L*.16))
        for i in range(n):
            off=(i-(n-1)/2)*(w+1.4)
            assembly("roof-skylight",p.x+tx*off,p.y+ty*off,[
                ("retail_skylight_curb",w+.24,1.84,-.025,.18,"concrete"),
                ("retail_skylight",w,1.60,.18,.50,"glass_proxy")],False)
    # Different physical plant sizes from deterministic building/slot
    # grammar. One main compact AHU group and additional smaller units
    # for larger roofs. Not every retail roof receives six identical cubes.
    n=min(6,max(1,int(area/220)))
    placed=0
    stride=max(3.0,min(6.0,L*.10))
    for row in (1.,-1.,2.,-2.,0.):
        for i in range(n):
            if placed>=n:break
            off=(i-(n-1)/2)*stride
            x=p.x+tx*off-ty*row*2.7
            y=p.y+ty*off+tx*row*2.7
            large=area>=650 and placed==0 and key in (G,M)
            choice=stable(footprint.building_id,seed,"roof-plant",placed)%3
            w,d,h=(3.6,1.70,1.04) if large else ((1.85,1.25,.64),(2.15,1.35,.76),(1.60,1.15,.62))[choice]
            # Mechanical plinth, enclosure and projecting coated top cap.
            # Primary large plant persists in Lite if budget permits.
            parts=[("retail_plant_plinth",w+.20,d+.20,-.025,.16,"concrete"),
                   ("retail_hvac",w,d,.16,h,"concrete"),
                   ("retail_plant_cap",w+.08,d+.08,h,h+.075,"concrete")]
            if assembly("roof-plant",x,y,parts,not large):placed+=1
        if placed>=n:break
    return modules
