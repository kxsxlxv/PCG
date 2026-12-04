"""A04 office-only grammar. Adapter V1, regional priors and bounded detail.

Uses the canonical facade planner and existing module contract. Does not
pretend that an inferred architectural feature is a GIS observation.
"""
from dataclasses import dataclass, replace
import math
from shapely.geometry import Polygon
from pcg.architecture import Profile, plan_facades
from pcg.archetypes import stable

NEAR_CAP = 2200
LITE_CAP = 733
FAR_TARGET = 300

@dataclass(frozen=True)
class Office:
    id: str
    levels: tuple
    roof: str
    min_year: int
    weight: int
    # bay, pitch, sill, fraction of floor for aperture, reveal, finish
    bay: float
    spacing: float
    sill: float
    glazing: float
    recess: float
    finish: str
    modules: tuple
    use: str = "office"
    facade: str = "office"

OFFICES = (
    Office("masonry_office",(1,12),"hip",0,23,1.35,2.50,.78,.56,.20,"masonry",("crown","canopy")),
    Office("civic_block",(1,8),"gable",0,15,1.50,2.75,.85,.58,.23,"stone",("piers","crown","canopy")),
    Office("modern_ribbon",(2,60),"flat",1950,26,2.65,2.92,.72,.67,.09,"concrete",("belt","crown","canopy")),
    Office("glass_grid",(2,100),"flat",1985,19,1.48,1.64,.20,.82,.055,"metal",("crown","canopy")),
    Office("office_stone_grid",(3,35),"flat",1995,19,1.65,2.16,.33,.79,.16,"stone",("piers","crown","canopy")),
    Office("office_glass_pavilion",(1,4),"flat",1995,13,1.95,2.12,.18,.84,.065,"metal",("crown","canopy")),
)
BY_ID = {a.id:a for a in OFFICES}

def classify(tags):
    """Only unambiguous building-level office evidence; not office POIs."""
    if tags.get("building:part") not in (None,"","no"):
        return None
    b = tags.get("building")
    if (tags.get("tourism") in {"hotel","motel","guest_house","hostel"}
        or tags.get("shop") in {"mall","supermarket","department_store"}
        or tags.get("parking") == "multi-storey"):
        return None
    if b == "office":
        return "office"
    office = tags.get("office")
    if b in {"yes","commercial"} and isinstance(office,str) and office.strip().lower() not in {"","no","vacant","unknown","disused"}:
        return "office"
    return None

def select(building_id, seed, floors, roof=None, *, year=None, override=None, region="generic"):
    if type(floors) is not int or not 1 <= floors <= 200:
        raise ValueError("invalid floors")
    candidates = [a for a in OFFICES if a.levels[0]<=floors<=a.levels[1]
                  and (year is None or year>=a.min_year)]
    if roof:
        # Never change an observed roof. Flat-only glass archetypes are not
        # silently selected for pitched roofs; unsupported cases remain exclusions.
        candidates = [a for a in candidates if a.roof == roof or
                      (a.id in {"masonry_office","civic_block"} and roof in {"flat","hip","gable","mansard","shed"})]
    if override is not None:
        return next((a for a in candidates if a.id==override),None)
    if not candidates:
        return None
    # Regional priors change odds, never override observed constraints.
    regional={
        "baltic":{"masonry_office":1.5,"civic_block":1.3},
        "central_europe":{"masonry_office":1.5,"office_stone_grid":1.25},
        "nordic":{"modern_ribbon":1.3,"office_stone_grid":1.25},
        "mediterranean":{"office_stone_grid":1.3,"office_glass_pavilion":1.2},
        "caucasus":{"modern_ribbon":1.35,"glass_grid":1.15},
    }.get(region,{})
    weights=[max(1,round(a.weight*regional.get(a.id,1.)*
                 (1.35 if floors>=16 and a.id=="glass_grid" else 1.))) for a in candidates]
    ticket = stable(building_id,seed,"A04-office-v2") % sum(weights)
    for a,weight in zip(candidates,weights):
        if ticket<weight:
            return a
        ticket-=weight

def _profile(a,pitch):
    sill=min(a.sill,pitch*.26)
    height=min(pitch*a.glazing,pitch-sill-.09)
    return Profile(a.id,a.bay,max(.45,height),sill,a.spacing,
                   .30 if a.finish=="metal" else .45,
                   3.0 if a.finish=="metal" else 2.25 if a.finish=="stone" else 2.0,
                   min(2.70,pitch-.16),a.recess)

def plan(footprint, archetype, floors, eave, party, seed, direction=None):
    """Same return ABI as adler.plan; all tiers share exact opening coordinates."""
    a=BY_ID[archetype.id]
    if type(floors) is not int or not a.levels[0]<=floors<=a.levels[1]:
        raise ValueError("incompatible office levels")
    if not math.isfinite(eave) or eave/floors<1.8:
        raise ValueError("incompatible office pitch")
    pitch=eave/floors
    party=set(party)
    eligible=[]
    ring=footprint.exterior
    for i,(p,q) in enumerate(zip(ring,ring[1:]+ring[:1])):
        length=math.dist(p,q)
        if (0,i) not in party:
            align=0. if direction is None else ((q[1]-p[1])*direction[0]-(q[0]-p[0])*direction[1])/length
            eligible.append((length*(1+.35*align),-i))
    front=(0,-max(eligible)[1]) if eligible else None
    profile=_profile(a,pitch)
    local={}
    for ri,ring in enumerate((footprint.exterior,*footprint.holes)):
        for ei,(p,q) in enumerate(zip(ring,ring[1:]+ring[:1])):
            length=math.dist(p,q)
            if (ri,ei) in party: continue
            # Segmented curved curtain walls: one legal pane on each sufficiently
            # wide facet, never straighten the GIS perimeter.
            if a.finish=="metal" and 1.05<=length<profile.window_width+2*profile.margin:
                margin=.16
                width=length-2*margin-.04
                local[(ri,ei)]=replace(profile,window_width=width,spacing=width+.12,margin=margin)
            elif ri>0 and length>=4.:
                local[(ri,ei)]=replace(profile,window_width=min(profile.window_width,1.45),
                                         spacing=max(profile.spacing,2.35))
    def slot(r,i,floor,bay,count,length):
        # Mechanical/service band is coherent across all elevations. Keep some
        # ventilation apertures; never invent balconies or openings on party walls.
        if a.id in {"glass_grid","modern_ribbon"} and floors>=14 and floor==floors//2:
            return "window" if bay%4==0 else "blank"
        # Large elevations need solid service/structural axes. These are
        # actual suppressed bays, not painted windows.
        if r==0 and count>=8 and a.id in {"office_stone_grid","glass_grid","office_glass_pavilion"}:
            stride=7 if a.id=="office_stone_grid" else 9
            if (bay+1)%stride==0 and 0<bay<count-1:
                return "blank"
        if r>0 and floor==0 and count>=3 and bay%3==0:
            return "blank"
        return "window"
    layout=plan_facades(footprint,eave,floors,profile,party_edges=party,
                        entrance_edge=front,slot_policy=slot,facade_profiles=local)
    overrides={f"{footprint.building_id}:facade:{r}:{i}":p for (r,i),p in local.items()}
    return layout,front,overrides

def attachments(footprint,layout,front,archetype,seed,roof,eave,observed_height,obstacles=()):
    """Bounded architectural modules, existing native material roles only.

    Avoid covering apertures, intersecting adjacent buildings, or exceeding
    observed height. Roof cores are deliberately not invented above top_m.
    """
    a=BY_ID[archetype.id]
    poly=footprint.polygon()
    result=[]
    placed=[]
    floors=len(layout.floor_levels)-1
    pitch=eave/floors
    front_id=None if front is None else f"{footprint.building_id}:facade:{front[0]}:{front[1]}"
    # Primary frontage first, followed by exposed elevations. Stable tie-break.
    faces=sorted(layout.facades,key=lambda f:(f.id!=front_id,-f.length,f.id))
    for fc in faces:
        if fc.party or fc.courtyard or fc.length<2.2:
            continue
        def add(kind,u,U,z,Z,d,secondary=False,assembly=None):
            if not (0<=u<U<=fc.length and 0<=z<Z<=eave+1e-8 and U-u>=.06 and Z-z>=.03):
                return False
            if any(u<o.u+o.width+.025 and U>o.u-.025 and z<o.z+o.height+.025 and Z>o.z-.025 for o in fc.openings):
                return False
            corners=[fc.point(x,0,-y)[:2] for x,y in ((u,0),(U,0),(U,d),(u,d))]
            shape=Polygon(corners)
            if not shape.is_valid or shape.intersection(poly).area>1e-7 or any(shape.intersection(g).area>1e-7 for g in obstacles):
                return False
            if any(z<hi-1e-7 and Z>lo+1e-7 and shape.intersection(q).area>1e-7 for q,lo,hi in placed):
                return False
            placed.append((shape,z,Z))
            row=dict(id=f"{fc.id}:office:{kind}:{len(result)}",kind=kind,facade=fc.id,
                     u=u,U=U,z=z,Z=Z,d0=-.015,d1=d,material="concrete",secondary=secondary)
            if assembly:row["assembly"]=assembly
            result.append(row)
            return True

        # Entrances outrank repetitive ornament. A complete portal is retained
        # as one assembly in both Near and Lite, or omitted as a whole.
        door=next((o for o in fc.openings if o.role=="door"),None)
        if fc.id==front_id and door:
            upper=door.z+door.height
            d=1.65 if a.finish=="metal" else 1.35
            u=max(.08,door.u-.55); U=min(fc.length-.08,door.u+door.width+.55)
            z=upper+.045; Z=min(eave-.02,upper+.32)
            if Z-z>=.06:
                n=len(result);p=len(placed)
                key=fc.id+":office:entry"
                canopy=add("canopy",u,U,z,Z,d,assembly=key)
                if canopy and a.finish in {"metal","stone"}:
                    w=.26 if a.finish=="metal" else .32
                    left=add("frame",door.u-.055-w,door.u-.055,.035,z,min(.68,d),assembly=key)
                    right=add("frame",door.u+door.width+.055,door.u+door.width+.055+w,.035,z,min(.68,d),assembly=key)
                    if not (left and right):
                        del result[n:];del placed[p:]
                        canopy=add("canopy",u,U,z,Z,d,assembly=key)
                # Tall contiguous panes can block the extended portal.
                # Narrower head beam in the actual doorway interval; shorter
                # projections for nearby obstacles. Never cross an aperture.
                if not canopy:
                    for side in (.16,.035,0.):
                        if canopy:break
                        for depth in (d,1.10,.70):
                            if add("canopy",max(.08,door.u-side),
                                   min(fc.length-.08,door.u+door.width+side),
                                   z,min(Z,z+.18),depth,assembly=key):
                                canopy=True;break
            # If no safe canopy fits the known apertures/height, omit it.

        highest=max((o.z+o.height for o in fc.openings),default=0.)
        cap=.62 if a.finish in {"masonry","stone"} else .44
        crown_z=max(eave-cap,highest+.045)
        add("crown",.08,fc.length-.08,crown_z,eave-.015,.28 if a.finish in {"masonry","stone"} else .20)
        if "piers" in a.modules or a.id in {"glass_grid","office_glass_pavilion"}:
            # Solid service cores / structural axes are deep macro relief;
            # ordinary curtain wall gaps do not get fake concrete mullions.
            # Find intervals clear of ALL openings, including ground-floor
            # windows and entrance. Full-height structural rhythm rather
            # than hanging strips beside a single upper-floor window.
            intervals=sorted((max(.08,o.u-.045),min(fc.length-.08,o.u+o.width+.045))
                             for o in fc.openings)
            gaps=[];cursor=.08
            for lo,hi in intervals:
                if lo-cursor>=.19:gaps.append((cursor,lo))
                cursor=max(cursor,hi)
            if fc.length-.08-cursor>=.19:gaps.append((cursor,fc.length-.08))
            # Keep at most ten distributed pier positions per facade.
            # Sample by index including both end bays rather than filling
            # one end of a long elevation when budget is exhausted.
            if a.finish=="metal":
                gaps=[(lo,hi) for lo,hi in gaps if hi-lo>=.9]
            count=min(6 if a.id=="office_stone_grid" else 4 if a.finish=="metal" else 8,len(gaps))
            indices=([0] if count==1 else
                     [round(i*(len(gaps)-1)/(count-1)) for i in range(count)] if count else [])
            major_count=min(5 if fc.id==front_id else 3,count)
            major_indices=({indices[len(indices)//2]} if major_count==1 else
                           {indices[round(i*(count-1)/(major_count-1))] for i in range(major_count)}
                           if major_count else set())
            # Keep intentionally solid wide axes in the signature.
            wide=[j for j,(lo,hi) in enumerate(gaps) if hi-lo>=1.15]
            # Macro axes take precedence over minor repeated pilasters.
            cap_count=8 if a.id=="office_stone_grid" else 4 if a.finish=="metal" else 8
            mandatory=wide[:min(4,cap_count)]
            indices=sorted(set(mandatory+ [j for j in indices if j not in mandatory][:max(0,cap_count-len(mandatory))]))
            major_indices.update(mandatory)
            for j in indices:
                lo,hi=gaps[j]
                major=j in major_indices
                macro=hi-lo>=1.15 and a.id in {"office_stone_grid","glass_grid","office_glass_pavilion"}
                width=min(hi-lo-.015,1.35 if macro else .48 if major else .25)
                center=(lo+hi)*.5
                add("piers",center-width*.5,center+width*.5,.035,crown_z-.035,
                    .58 if macro else .34 if major else .19,secondary=not major)
        def band(z,Z,depth,runs=None):
            # Piers and portal are primary structural elements. Fit bands
            # around them rather than allowing a band to suppress all piers.
            spans=[(.08,fc.length-.08)] if runs is None else list(runs)
            for m in result:
                if m.get("facade")!=fc.id or m["kind"] not in {"piers","frame","canopy"} or z>=m["Z"]-1e-7 or Z<=m["z"]+1e-7:
                    continue
                lo,hi=m["u"]-.016,m["U"]+.016
                split=[]
                for u,U in spans:
                    if hi<=u or lo>=U:split.append((u,U));continue
                    if lo-u>=.06:split.append((u,lo))
                    if U-hi>=.06:split.append((hi,U))
                spans=split
            for u,U in spans:
                # A cut-up 6 cm strip is not structural architecture. Keep
                # masonry plinth fragments and minor bands subordinate.
                has_piers=any(m.get("facade")==fc.id and m["kind"]=="piers" for m in result)
                minimum=1.5 if has_piers and a.id=="office_stone_grid" else .85 if has_piers else .10
                if U-u<minimum:continue
                secondary=has_piers and (z<.10 or U-u<1.6)
                add("belt",u,U,z,Z,depth,secondary=secondary)
        if a.finish in {"masonry","stone"}:
            base_top=min(.36,min((o.z for o in fc.openings if o.role=="window"),default=.36)-.04)
            runs=[(.08,fc.length-.08)] if door is None else [(.08,door.u-.045),(door.u+door.width+.045,fc.length-.08)]
            band(.035,base_top,.16,runs)
        # First-floor datum on existing opaque spandrel only.
        if a.id in {"glass_grid","office_glass_pavilion","office_stone_grid"} and floors>=2:
            band(pitch-.14,pitch+.035,.30 if a.finish=="metal" else .25)
        if "belt" in a.modules or a.id=="civic_block":
            stride=max(1,math.ceil(floors/16))
            for i in range(stride,floors,stride):
                band(i*pitch-.15,i*pitch+.065,.22 if a.id=="modern_ribbon" else .13)
    # The allocator consumes primary modules in sequence, previously
    # starving the visible facade in Lite. Round-robin structural signature
    # across exposed facades; a bounded atomic group survives together.
    primary_by_face={f.id:[m for m in result if m["kind"]=="piers" and
                            m.get("facade")==f.id and not m["secondary"]]
                     for f in faces}
    selected=[]
    for i in range(5):
        for f in faces:
            candidates=primary_by_face[f.id]
            if i<len(candidates) and len(selected)<20:selected.append(candidates[i])
    chosen={m["id"] for m in selected}
    signature=f"a04:signature:{footprint.building_id}"
    for m in result:
        if m["kind"]=="piers" and not m["secondary"]:
            if m["id"] in chosen:m["assembly"]=signature
            else:m["secondary"]=True
    # Whole assemblies are allocated before regular primary modules.
    # Preserve crown and long ribbon bands before decorative fragments.
    order={"canopy":0,"frame":0,"piers":1,"crown":2,"belt":3}
    result.sort(key=lambda m:(m["secondary"],order.get(m["kind"],4),
                             -(m["U"]-m["u"]),m["id"]))
    return result

def appearance_intent(footprint,archetype,seed,year=None):
    """Metadata proposal only. No unapproved shader/semantic role changes."""
    a=BY_ID[archetype.id]
    t=stable(footprint.building_id,seed,"office-palette")%100
    palette="neutral_silver" if t<55 else "muted_blue_gray" if t<83 else "warm_gray" if t<96 else "muted_green_gray"
    return dict(finish=a.finish,glass_palette=palette,opaque_spandrel=True,
                macro_weathering="age_dependent" if year is not None else "unknown_age",
                night_model="correlated_tenant_floor_zones",source="inferred_office_prior")

def roof_modules(footprint,archetype,seed,roof,eave,observed_height):
    """Inferred flat-roof service clusters; not allowed above observed height."""
    if roof!="flat" or observed_height:
        return []
    poly=footprint.polygon()
    inner=poly.buffer(-.45)
    if inner.is_empty:
        return []
    a,b=max(zip(footprint.exterior,footprint.exterior[1:]+footprint.exterior[:1]),key=lambda row:math.dist(*row))
    length=math.dist(a,b)
    tx,ty=(b[0]-a[0])/length,(b[1]-a[1])/length
    p=inner.representative_point()
    area=poly.area
    w=min(8.,max(2.6,math.sqrt(area)*.22))
    d=min(5.,max(2.,w*.64))
    h=2.15 if archetype.id in {"glass_grid","office_stone_grid"} else 1.35
    variant=stable(footprint.building_id,seed,"roof-service")%3
    if variant==1:w=min(w*1.25,9.);d=max(2.,d*.80)
    if variant==2:d=min(5.5,d*1.20);w=max(2.6,w*.83)
    candidates=[("core",0.,0.,w,d,h,False)]
    # A coherent service cluster: a lower attached-looking access volume
    # and a row of larger HVAC housings, not tiny random boxes.
    candidates.append(("core",w*.5+1.25,0.,2.05,min(d,2.6),h*.67,False))
    # Plant screen, not an invented occupied storey.
    if area>=450:
        candidates.append(("core",0.,-d*.5-1.10,min(7.5,w+1.0),.24,h*.78,False))
    for i in range(min(5,max(2,int(area//220)))):
        candidates.append(("equipment",(i-2)*2.35,d*.5+1.55,
                           1.85 if i%2==0 else 1.45,1.20,.95 if i%2==0 else .70,True))
    out=[]
    placed=[]
    # Complete roof-edge band for unobserved flat-roof heights only.
    # Offset vertices via intersection of inward edge lines. Reject the
    # ENTIRE band if a narrow/concave corner is geometrically unsupported.
    ring=footprint.exterior
    def inset(dist):
        pts=[]
        for i,p0 in enumerate(ring):
            p1,p2=ring[i-1],ring[(i+1)%len(ring)]
            v1=(p0[0]-p1[0],p0[1]-p1[1]);v2=(p2[0]-p0[0],p2[1]-p0[1])
            l1,l2=math.hypot(*v1),math.hypot(*v2)
            n1=(-v1[1]/l1,v1[0]/l1);n2=(-v2[1]/l2,v2[0]/l2)
            denom=1+n1[0]*n2[0]+n1[1]*n2[1]
            if denom<.12:return None
            pts.append((p0[0]+dist*(n1[0]+n2[0])/denom,p0[1]+dist*(n1[1]+n2[1])/denom))
        return pts
    outer,inside=inset(.10),inset(.34)
    if outer and inside:
        strips=[]
        for i in range(len(ring)):
            j=(i+1)%len(ring)
            corners=[outer[i],outer[j],inside[j],inside[i]]
            q=Polygon(corners)
            if not q.is_valid or q.area<.025 or not poly.covers(q) or any(q.intersection(old).area>1e-7 for _,old in strips):
                strips=[];break
            strips.append((corners,q))
        if strips:
            key=f"{footprint.building_id}:office:parapet"
            for corners,q in strips:
                placed.append(q)
                out.append(dict(id=f"{key}:{len(out)}",kind="parapet",corners=corners,
                                z=eave-.015,Z=eave+.48,secondary=False,material="concrete",assembly=key))
    for kind,u,v,w,d,h,secondary in candidates:
        x=p.x+u*tx-v*ty;y=p.y+u*ty+v*tx
        corners=[(x+tx*du-ty*dv,y+ty*du+tx*dv) for du,dv in
                 ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
        q=Polygon(corners)
        if not inner.covers(q) or any(q.distance(prev)<.20 for prev in placed):
            continue
        placed.append(q)
        out.append(dict(id=f"{footprint.building_id}:office:roof:{kind}:{len(out)}",kind=kind,corners=corners,
                        z=eave-.015,Z=eave+h,secondary=secondary,material="concrete"))
    return out

def night_intent(footprint,layout,seed):
    """Deterministic tenant-zone occupancy intent, independent of LOD.

    Not a claim of native emissive rendering. Group adjacent office bays and
    correlate whole floors so illumination is not apartment-like random noise.
    """
    bid=footprint.building_id
    out=[]
    for f in layout.facades:
        for o in f.openings:
            if o.role!="window":continue
            bay=int(o.id.rsplit(":",1)[1])
            group_size=3+stable(bid,seed,f.id,o.floor,"tenant-width")%4
            group=bay//group_size
            floor_active=stable(bid,seed,o.floor,"tenant-floor")%100<48
            zone_active=stable(bid,seed,f.id,o.floor,group,"tenant-zone")%100 < (86 if floor_active else 13)
            light=zone_active and stable(bid,seed,o.id,"tenant-exception")%100>=8
            kelvin=3500+500*(stable(bid,seed,f.id,o.floor,group,"tenant-cct")%4)
            out.append(dict(opening=o.id,zone=f"{f.id}:{o.floor}:{group}",lit=light,kelvin=kelvin))
    return out
