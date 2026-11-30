"""A04 office-only grammar. Pure regional priors; no shared dispatch yet.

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

def select(building_id, seed, floors, roof=None, *, year=None, override=None):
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
    ticket = stable(building_id,seed,"A04-office-v1") % sum(a.weight for a in candidates)
    for a in candidates:
        if ticket<a.weight:
            return a
        ticket-=a.weight

def _profile(a,pitch):
    sill=min(a.sill,pitch*.26)
    height=min(pitch*a.glazing,pitch-sill-.09)
    return Profile(a.id,a.bay,max(.45,height),sill,a.spacing,
                   .30 if a.finish=="metal" else .45,
                   2.4 if a.finish=="metal" else 1.65,
                   min(2.65,pitch-.12),a.recess)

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
    for fc in layout.facades:
        if fc.party or fc.courtyard or fc.length<2.2:
            continue
        def add(kind,u,U,z,Z,d,secondary=False):
            if not (0<=u<U<=fc.length and 0<=z<Z<=eave+1e-8 and U-u>=.06 and Z-z>=.03):
                return
            if any(u<o.u+o.width+.025 and U>o.u-.025 and z<o.z+o.height+.025 and Z>o.z-.025 for o in fc.openings):
                return
            corners=[fc.point(x,0,-y)[:2] for x,y in ((u,0),(U,0),(U,d),(u,d))]
            shape=Polygon(corners)
            if not shape.is_valid or shape.intersection(poly).area>1e-7 or any(shape.intersection(g).area>1e-7 for g in obstacles):
                return
            if any(z<hi-1e-7 and Z>lo+1e-7 and shape.intersection(q).area>1e-7 for q,lo,hi in placed):
                return
            placed.append((shape,z,Z))
            result.append(dict(id=f"{fc.id}:office:{kind}:{len(result)}",kind=kind,facade=fc.id,
                               u=u,U=U,z=z,Z=Z,d0=-.015,d1=d,material="concrete",secondary=secondary))
        door=next((o for o in fc.openings if o.role=="door"),None)
        if fc.id==front_id and door:
            add("canopy",max(.08,door.u-.35),min(fc.length-.08,door.u+door.width+.35),
                door.z+door.height+.06,min(pitch-.04,door.z+door.height+.24),1.05)
        # Crown sits below the original eave; opaque upper band is not an extra floor.
        add("crown",.08,fc.length-.08,eave-.075,eave-.015,.13)
        if "belt" in a.modules:
            for i in range(1,floors):
                add("belt",.08,fc.length-.08,i*pitch-.07,i*pitch+.065,.12,secondary=(i%3!=0))
        if "piers" in a.modules:
            columns=sorted({round(o.u,6) for o in fc.openings if o.role=="window" and o.floor>0})
            for u in columns[::2]:
                add("piers",max(.05,u-.20),u-.045,pitch+.05,eave-.12,.18,secondary=True)
    return result

def appearance_intent(footprint,archetype,seed,year=None):
    """Metadata proposal only. No unapproved shader/semantic role changes."""
    a=BY_ID[archetype.id]
    t=stable(footprint.building_id,seed,"office-palette")%100
    palette="neutral_silver" if t<55 else "muted_blue_gray" if t<83 else "warm_gray" if t<96 else "muted_green_gray"
    return dict(finish=a.finish,glass_palette=palette,opaque_spandrel=True,
                macro_weathering="age_dependent" if year is not None else "unknown_age",
                night_model="correlated_tenant_floor_zones",source="inferred_office_prior")
