"""Regional architecture priors for Adler, independent of the mesh backend."""
from dataclasses import dataclass, replace
import math

from shapely.geometry import Polygon

from .architecture import Profile, plan_facades
from .archetypes import stable


@dataclass(frozen=True)
class AdlerArchetype:
    id: str
    use: str
    levels: tuple[int, int]
    roof: str
    facade: str
    modules: tuple[str, ...]
    weight: int


def family(use, rows):
    return tuple(AdlerArchetype(name, use, levels, roof, facade, tuple(modules.split()), weight)
                 for name, levels, roof, facade, modules, weight in rows)


ARCHETYPES = (
    *family("house", (
        ("plastered_hip", (1, 2), "hip", "paired", "chimney eave", 26),
        ("gable_cottage", (1, 2), "gable", "end", "porch chimney", 22),
        ("brick_veranda", (1, 2), "hip", "paired", "veranda eave", 18),
        ("block_garage_house", (1, 2), "gable", "sparse", "garage porch", 12),
        ("mansard_cottage", (1, 2), "mansard", "end", "dormer eave", 11),
        ("villa_loggia", (2, 3), "hip", "wide", "gallery eave", 12),
        ("exterior_stair_house", (2, 3), "hip", "paired", "stair gallery", 7),
        ("terrace_house", (2, 3), "flat", "wide", "terrace parapet", 7),
        ("cantilever_villa", (2, 3), "flat", "panoramic", "blade canopy parapet", 5),
        ("deep_eave_house", (1, 3), "hip", "sparse", "deep_eave porch", 10),
        ("courtyard_house", (1, 3), "hip", "wide", "veranda eave", 8),
        ("private_guesthouse", (2, 4), "hip", "rooms", "gallery canopy eave", 12),
    )),
    *family("apartments", (
        ("industrial_grid", (5, 26), "flat", "wide", "frame core parapet", 17),
        ("sectional_entrances", (5, 26), "flat", "paired", "piers sectional core parapet", 14),
        ("staggered_balconies", (5, 26), "flat", "paired", "stagger core parapet", 16),
        ("brick_deep_bays", (4, 20), "flat", "paired", "piers crown parapet", 12),
        ("perimeter_urban", (4, 16), "flat", "wide", "sectional belt crown parapet", 10),
        ("stacked_frame", (6, 30), "flat", "wide", "stack frame core parapet", 7),
        ("transitional_loggia", (6, 28), "flat", "rooms", "gallery piers crown parapet", 12),
        ("glass_corner_tower", (8, 40), "flat", "panoramic", "corner blade core", 8),
        ("horizontal_terraces", (6, 30), "flat", "panoramic", "gallery terrace crown parapet", 12),
        ("landmark_fins", (8, 40), "flat", "panoramic", "fins stack crown", 3),
    )),
    *family("hotel", (
        ("family_inn", (2, 5), "hip", "rooms", "gallery porch eave", 20),
        ("resort_room_wing", (3, 14), "flat", "rooms", "stagger porte_cochere core parapet", 18),
        ("panoramic_hotel", (4, 20), "flat", "panoramic", "corner porte_cochere crown", 14),
        ("terraced_aparthotel", (3, 16), "flat", "wide", "gallery terrace core parapet", 12),
        ("sanatorium_gallery", (3, 16), "flat", "rooms", "gallery piers belt parapet", 9),
        ("urban_boutique_hotel", (2, 9), "flat", "panoramic", "frame canopy crown", 15),
    )),
    *family("garage", (
        ("garage_row", (1, 1), "flat", "blind", "garage_row", 25),
        ("garage_overbuild", (2, 5), "gable", "garage_upper", "garage_row stair eave", 10),
    )),
    *family("retail", (
        ("neighbourhood_retail", (1, 4), "flat", "wide", "storefront canopy equipment parapet", 21),
        ("mall_service_box", (1, 8), "flat", "blind", "storefront equipment skylight parapet", 17),
        ("glass_shopping_centre", (2, 10), "flat", "panoramic", "corner blade porte_cochere equipment", 12),
        ("covered_shopping_gallery", (1, 6), "flat", "wide", "storefront veranda skylight crown", 9),
    )),
)
BY_ID = {archetype.id: archetype for archetype in ARCHETYPES}

WINDOWS = {
    "paired": (1.26, 1.35, .78, 2.68),
    "end": (1.14, 1.25, .80, 2.44),
    "sparse": (.95, 1.18, .88, 3.05),
    "wide": (1.82, 1.42, .65, 2.87),
    "rooms": (1.36, 1.62, .42, 2.78),
    "panoramic": (2.65, 2.55, .17, 2.88),
    "blind": (1.2, 1.30, .74, 2.55),
    "garage_upper": (1.05, 1.22, .74, 2.55),
}
NEAR_CAP = {"house": 1500, "apartments": 1800, "hotel": 2200, "garage": 600, "retail": 2200}
MODERN_FROM = {
    "transitional_loggia":1990,"sectional_entrances":2000,"brick_deep_bays":2005,
    "industrial_grid":2008,"staggered_balconies":2008,"perimeter_urban":2008,
    "stacked_frame":2008,"horizontal_terraces":2008,"glass_corner_tower":2008,
    "landmark_fins":2012,
}


def compatible_year(archetype,year):
    return year is None or year>=MODERN_FROM.get(archetype.id,0)


def select(use, building_id, seed, floors, roof=None, *, concave=False, courtyard=False, year=None):
    candidates = [a for a in ARCHETYPES if a.use == use and a.levels[0] <= floors <= a.levels[1]]
    candidates = [a for a in candidates if compatible_year(a,year)]
    if not candidates:
        return None
    matching = [a for a in candidates if a.roof == roof]
    if matching:
        candidates = matching
    if not (concave or courtyard):
        candidates = [a for a in candidates if a.id != "courtyard_house"] or candidates
    ticket = stable(building_id, seed, "adler-architecture") % sum(a.weight for a in candidates)
    for archetype in candidates:
        if ticket < archetype.weight:
            return archetype
        ticket -= archetype.weight


def _front_edge(footprint, party, direction):
    ring = footprint.exterior
    eligible = []
    for i, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1])):
        length = math.dist(a, b)
        if (0, i) in party:
            continue
        # Prefer a street-facing wall among plausible facade lengths.
        align = 0 if direction is None else ((b[1]-a[1])*direction[0]-(b[0]-a[0])*direction[1])/length
        eligible.append((length * (1 + .35 * align), -i))
    return (0, -max(eligible)[1]) if eligible else None


def plan(footprint, archetype, floors, eave, party, seed, direction=None):
    front = _front_edge(footprint, party, direction)
    if archetype.use == "house":
        from . import house_design
        return house_design.plan(footprint,archetype,floors,eave,party,seed,front)
    style = archetype.facade
    width, height, sill, spacing = WINDOWS[style]
    if style == "panoramic" and archetype.use == "retail":
        height = max(height,eave/floors-.47)
    height = min(height, eave / floors - sill - .06)
    profile = Profile(archetype.id, width, max(.45, height), sill, spacing, .60,
                      1.05 if archetype.use == "house" else 1.35,
                      min(2.20, max(1.7, eave / floors - .12)), .16)

    def slot(ring, edge, floor, bay, count, length):
        if style == "blind" or (style == "garage_upper" and floor == 0):
            return "blank"
        if style == "sparse" and bay % 2 and count > 2:
            return "blank"
        if style == "end" and (ring, edge) != front and length < 4.5:
            return "blank"
        if archetype.use == "retail" and (ring, edge) != front and floor == 0:
            return "blank"
        return "window"

    local={}
    if style=="panoramic":
        for ri,ring in enumerate((footprint.exterior,*footprint.holes)):
            for ei,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
                length=math.dist(a,b)
                if 1.65<=length<width+2*profile.margin:
                    # A short facet of a curved facade receives a single pane
                    # while its exact GIS edge remains the structural wall.
                    local[(ri,ei)]=replace(profile,window_width=length-.48,spacing=length-.20,margin=.23)
    layout = plan_facades(footprint, eave, floors, profile, entrance_edge=front,
                          party_edges=party, slot_policy=slot,facade_profiles=local)
    overrides={f"{footprint.building_id}:facade:{r}:{i}":p for (r,i),p in local.items()}
    return layout, front, overrides


def attachments(footprint, layout, front, archetype, seed, roof, eave, observed_height, obstacles=()):
    """Return atomic facade/roof modules, with checked horizontal placement."""
    if archetype.use == "house":
        from . import house_design
        return house_design.attachments(footprint,layout,front,archetype,seed,roof,eave,observed_height,obstacles)
    poly = footprint.polygon()
    modules = []
    floors = len(layout.floor_levels) - 1
    pitch = eave / floors
    phase = stable(footprint.building_id, seed, "facade") % 2
    front_id = None if front is None else f"{footprint.building_id}:facade:{front[0]}:{front[1]}"

    for fc in layout.facades:
        if fc.party or fc.courtyard or fc.length < 2.2:
            continue
        length = fc.length
        is_front = fc.id == front_id
        openings = [o for o in fc.openings if o.role == "window"]
        door = next((o for o in fc.openings if o.role == "door"), None)

        def box(kind, u, end, z, high, depth, material="concrete", secondary=False):
            if end-u < .06 or high-z < .02 or depth <= .0:
                return
            corners = [fc.point(x, 0, -d)[:2] for x,d in ((u,0),(end,0),(end,depth),(u,depth))]
            shape = Polygon(corners)
            if shape.intersection(poly).area > 1e-6 or any(shape.intersection(g).area > 1e-6 for g in obstacles):
                return
            modules.append(dict(id=f"{fc.id}:{kind}:{len(modules)}", kind=kind, facade=fc.id,
                                u=u, U=end, z=z, Z=high, d0=-.015, d1=depth, material=material,
                                secondary=secondary))

        def balcony(kind, u, end, z, depth):
            start = len(modules)
            box(kind, u, end, z, z+.16, depth, "balcony_slab")
            if len(modules) > start:
                modules[-1]["guard"] = .88

        inset = .18
        for kind in archetype.modules:
            if kind == "parapet" and roof == "flat" and not observed_height:
                box(kind, .04, length-.04, eave-.06, eave+.35, .07, secondary=True)
            elif kind in ("crown", "belt", "blade", "stack"):
                z = {"crown":eave-.48, "belt":pitch-.29, "blade":eave-.29, "stack":pitch*max(2,floors//2)}[kind]
                a, b = (inset,length-inset) if kind != "stack" else (length*.20,length*.79)
                depth = .94 if kind=="blade" and archetype.use=="house" else .54 if kind in ("blade","stack") else .22
                box(kind, a, b, z, z+(.21 if kind != "stack" else .30), depth)
            elif kind in ("frame", "piers", "fins") and openings:
                columns = sorted({round(o.u, 5) for o in openings})
                if kind == "frame":
                    columns = [columns[0], columns[-1]]
                else:
                    columns = columns[::2] if kind == "piers" else columns
                for u in columns:
                    box(kind, max(0,u-.27), u-.07, pitch if floors > 2 else .12,
                        eave-.25, .46 if kind == "fins" else .27, secondary=kind=="fins")
            elif kind in ("corner",) and openings:
                # Full-height corner glazing appears as shallow glazed return bays.
                if length > 5 and not any(o.u < 1.05 for o in openings):
                    box(kind, .12, 1.0, pitch, eave-.24, .12, "glass_proxy")
            elif kind == "gallery" and (is_front or length > 9):
                for floor in range(1, floors):
                    if any(o.floor == floor for o in openings):
                        balcony(kind, inset, length-inset, floor*pitch, .96 if archetype.use=="house" else 1.28)
            elif kind == "stagger":
                for opening in openings:
                    if opening.floor and (int(opening.id.rsplit(":",1)[1])+opening.floor+phase)%2==0:
                        balcony(kind, opening.u-.16, opening.u+opening.width+.16, opening.floor*pitch, 1.10)
            elif kind == "terrace" and is_front and floors > 1:
                balcony(kind, length*.19, length*.81, pitch, 1.65)
            elif kind in ("canopy", "porch", "veranda", "porte_cochere") and is_front and door:
                u, end = (.22,length-.22) if kind=="veranda" else (door.u-.55,door.u+door.width+.55)
                depth = {"canopy":1.25,"porch":1.0,"veranda":1.65,"porte_cochere":2.6}[kind]
                z = min(pitch-.16, door.z+door.height+.12)
                box(kind, u,end,z,z+.16,depth)
                if kind != "canopy":
                    for p in (u+.12,end-.23):
                        box("post", p,p+.12,0,z,depth-.09,secondary=True)
                        # Keep only the tip of the post, not a full-depth pier.
                        if modules and modules[-1]["kind"]=="post" and modules[-1]["u"]==p:
                            modules[-1]["d0"]=depth-.23
            elif kind in ("garage", "garage_row", "storefront", "sectional") and is_front:
                if kind == "garage":
                    count = 1
                else:
                    count = max(1, int(length / ({"garage_row":3.18,"storefront":4.0,"sectional":8.5}[kind])))
                for bay in range(count):
                    step = length / count
                    mid = (bay+.5)*step if kind != "garage" else length*.24
                    if kind == "sectional" and door and abs(mid-(door.u+door.width/2)) < 2.:
                        continue
                    half = min(step*.41, 1.48 if kind.startswith("garage") else 1.58)
                    if kind == "garage":
                        half = min(half,length*.21)
                    material="glass_proxy" if kind=="storefront" else "guard"
                    if kind.startswith("garage") and stable(footprint.building_id,seed,bay,"gate")%5<2:
                        material="concrete"
                    box(kind, mid-half,mid+half,.08,min(pitch-.22,2.35),.045,material)
            elif kind == "stair" and is_front and floors >= 2 and length >= 5.1:
                start = len(modules)
                start_u, end = length*.14, length*.76
                box(kind, start_u, end, .02, pitch+.14, 1.0)
                if len(modules) > start:
                    modules[-1]["steps"] = max(8, math.ceil(pitch/.22))
                    balcony("landing", end, min(length-.12,end+1.12), pitch, 1.0)
    return modules
