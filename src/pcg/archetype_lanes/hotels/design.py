"""A02 hotel facade and attachment grammar, opt-in until coordinator dispatch.

No shared monkey patches, no schema/material changes. The common shell stays
authoritative; setback geometry is a separate, not-yet-consumed candidate.
"""
from dataclasses import replace
import hashlib
import math

from shapely.geometry import Polygon

# room width, sill, window-height fraction, bay pitch, deck depth, visual style
RULES = {
    "family_inn": (1.45, .70, .62, 2.85, 1.15, "gallery"),
    "resort_room_wing": (2.05, .42, .72, 3.35, 1.45, "rooms"),
    "panoramic_hotel": (2.65, .18, .83, 3.10, .45, "glazed"),
    "terraced_aparthotel": (2.10, .45, .72, 3.65, 1.70, "terraces"),
    "sanatorium_gallery": (1.65, .55, .65, 3.20, 1.30, "gallery"),
    "urban_boutique_hotel": (1.75, .48, .73, 2.95, .40, "framed"),
}
PALETTES = {
    "family_inn": ("warm_plaster", "cream", "sand"),
    "resort_room_wing": ("warm_white", "light_sand", "cream"),
    "panoramic_hotel": ("warm_white", "light_stone", "silver_grey"),
    "terraced_aparthotel": ("cream", "warm_white", "sand"),
    "sanatorium_gallery": ("warm_plaster", "light_concrete", "cream"),
    "urban_boutique_hotel": ("limestone", "cream", "light_stone"),
}


def _stable(*parts):
    return int.from_bytes(hashlib.sha256(repr(parts).encode()).digest()[:8], "big")


def _rule(archetype):
    if archetype.use != "hotel" or archetype.id not in RULES:
        raise ValueError("A02 accepts hotel archetypes only")
    return RULES[archetype.id]


def _edge_roles(footprint, front, party):
    """Choose one inferred service edge; don't invent observed street access."""
    party = set(party)
    ring = footprint.exterior
    eligible = [(i, math.dist(a, b)) for i, (a, b) in
                enumerate(zip(ring, ring[1:] + ring[:1]))
                if (0, i) not in party and (0, i) != front]
    service = (0, min(eligible, key=lambda x: (x[1], x[0]))[0]) if eligible else None
    return {(r, i): ("party" if (r, i) in party else "courtyard" if r
                      else "entry" if (r, i) == front else "service" if (r, i) == service
                      else "guest")
            for r, loop in enumerate((ring, *footprint.holes))
            for i in range(len(loop))}


def appearance_intent(footprint, archetype, seed, observations=None, year=None):
    """Document prior only; no material/semantic IDs or unsupported shader flags."""
    _rule(archetype)
    observations = observations or {}
    palette = PALETTES[archetype.id]
    color = observations.get("building:colour")
    inferred = palette[_stable(footprint.building_id, seed, "A02 palette") % len(palette)]
    return dict(palette=color or inferred, palette_source="OSM" if color else "inferred",
                condition="older_stock" if year and year < 1990 else
                          "recent" if year and year >= 2010 else "unknown",
                window_intent="hotel_room", entry_intent="hotel_lobby",
                service_intent="opaque_service", roof_color=observations.get("roof:colour"))


def plan(footprint, archetype, floors, eave, party, seed, direction=None):
    """Drop-in candidate for adler.plan; common aperture fit checks are retained."""
    from pcg.adler import _front_edge
    from pcg.architecture import Profile, plan_facades

    width, sill, fraction, spacing, _, style = _rule(archetype)
    if type(floors) is not int or floors < 1 or not math.isfinite(eave) or eave <= 0:
        raise ValueError("invalid vertical hotel contract")
    pitch = eave / floors
    front = _front_edge(footprint, party, direction)
    roles = _edge_roles(footprint, front, party)
    sill = min(sill, pitch * .23)
    height = max(.08, min(pitch * fraction, pitch - sill - .09))
    profile = Profile(archetype.id, width, height, sill, spacing, .37,
                      1.65, max(.08, min(2.35, pitch - .12)), .16)
    local = {}
    ground_profiles = {}
    for key, role in roles.items():
        ring = (footprint.exterior, *footprint.holes)[key[0]]
        length = math.dist(ring[key[1]], ring[(key[1]+1) % len(ring)])
        # Adapt short curved facets without altering any canonical GIS edge.
        p = profile
        if role in ("service", "courtyard"):
            p = replace(p, window_width=min(width, 1.25), spacing=max(3.0, spacing),
                        sill=min(.85, pitch * .28),
                        window_height=max(.08, min(height, pitch - min(.85, pitch*.28) - .09)))
        if 1.65 <= length < p.window_width + 2*p.margin:
            w = length - .54
            p = replace(p, window_width=w, spacing=max(w+.30, length-.18), margin=.25)
        local[key] = p
        # The public base is spatially distinct from the bedroom grid.
        if role == "entry":
            # PCG2 LUT uses one set of bay centers per facade. Keep width,
            # spacing and margin unchanged; only the vertical aperture and
            # explicit ground door differ. Reserve a solid belt above it.
            door = min(3.2 if length >= 8.0 else 2.8, max(.15, length - 2*p.margin - .05))
            ground_profiles[key] = replace(p, sill=min(.26, pitch*.12),
                window_height=max(.08, min(2.75, pitch-min(.26,pitch*.12)-.32)),
                door_width=door)
        else:
            ground_profiles[key] = p

    def rooms(r, i, floor, bay, count, length):
        role = roles[(r, i)]
        return "blank" if role == "service" and count >= 3 and bay % 3 == 1 else "window"

    def public_base(r, i, floor, bay, count, length):
        role = roles[(r, i)]
        return "blank" if role == "service" or (role == "courtyard" and bay % 2) else "window"

    upper = plan_facades(footprint, eave, floors, profile, entrance_edge=front,
                         party_edges=party, slot_policy=rooms, facade_profiles=local)
    ground = plan_facades(footprint, pitch, 1, profile, entrance_edge=front,
                          party_edges=party, slot_policy=public_base, facade_profiles=ground_profiles)
    # Preserve stable canonical opening IDs and PCG2 shared bay centers.
    # Ground apertures vary vertically; the ground door is an explicit exception.
    facades = tuple(replace(a, openings=b.openings + tuple(o for o in a.openings if o.floor))
                    for a, b in zip(upper.facades, ground.facades))
    overrides = {f"{footprint.building_id}:facade:{r}:{i}": p for (r, i), p in local.items()}
    return replace(upper, facades=facades), front, overrides


def attachments(footprint, layout, front, archetype, seed, roof, eave,
                observed_height, obstacles=(), lite_roof_reserve=None):
    """Atomic common-schema modules, geometry checked in XY and vertical extent.

    The common allocate_modules and balcony_access remain responsible for actual
    LOD budgets and retained access openings. Do not generate elevated doors here.
    """
    _, _, _, _, depth, style = _rule(archetype)
    poly = footprint.polygon()
    pitch = eave / (len(layout.floor_levels) - 1)
    party = {(int(fc.id.rsplit(":", 2)[-2]), int(fc.id.rsplit(":", 1)[-1]))
             for fc in layout.facades if fc.party}
    roles = _edge_roles(footprint, front, party)
    modules, occupied = [], []
    # Resolve concave-corner conflicts in architectural priority order, not
    # arbitrary canonical vertex order. The main entry facade gets first use.
    def face_key(fc):
        return tuple(map(int, fc.id.rsplit(":", 2)[-2:]))
    ordered_faces = sorted(layout.facades, key=lambda fc:
        (roles[face_key(fc)] != "entry", -fc.length, fc.id))
    rank = {fc.id:i for i,fc in enumerate(ordered_faces)}

    def add(fc, kind, u, U, z, Z, d0, d1, material="concrete",
            secondary=False, guard=0., assembly=None, open_guard=False):
        if not (0 <= u < U <= fc.length and 0 <= z < Z <= eave + 1e-8
                and 0 <= d0 < d1 and U-u >= .08 and Z-z >= .04):
            return False
        high = Z + guard
        if high > eave + 1e-8:
            return False
        shape = Polygon([fc.point(x, 0, -d)[:2] for x, d in
                         ((u,d0),(U,d0),(U,d1),(u,d1))])
        if not shape.is_valid or shape.intersection(poly).area > 1e-6 or any(
                shape.intersection(g).area > 1e-6 for g in obstacles):
            return False
        if any(z < b-1e-7 and high > a+1e-7 and shape.intersection(q).area > 1e-6
               for q,a,b in occupied):
            return False
        row = dict(id=f"{fc.id}:a02:{kind}:{len(modules)}", kind=kind,
                   facade=fc.id, u=u,U=U,z=z,Z=Z,d0=d0,d1=d1,
                   material=material,secondary=secondary)
        if guard:
            row.update(guard=guard, open_guard=open_guard)
        if assembly:
            row["assembly"] = assembly
        modules.append(row)
        occupied.append((shape,z,high))
        return True

    def rollback(n):
        del modules[n:]
        del occupied[n:]

    # First reserve space for a coherent entrance assembly; budget allocator
    # must keep the canopy and its supports together or discard all of them.
    for fc in layout.facades:
        if fc.party or fc.courtyard or fc.length < 3.0:
            continue
        key = tuple(map(int, fc.id.rsplit(":", 2)[-2:]))
        if roles[key] != "entry":
            continue
        door = next((o for o in fc.openings if o.role == "door"), None)
        if not door:
            continue
        assembly = "a02:00:entrance:"+fc.id
        large = style in ("rooms","glazed","terraces") and pitch >= 2.94
        for d, extension in ([(3.60,1.65),(1.65,1.0)] if large else [(1.65,1.0),(1.35,.85)]):
            u,U=max(.20,door.u-extension),min(fc.length-.20,door.u+door.width+extension)
            z=min(pitch-.24,max(door.z+door.height+.10,2.70 if d>3 else 0.))
            if z < door.z+door.height or U-u < (4.5 if d>3 else 2.5):
                continue
            n=len(modules)
            thickness=min(.28,pitch-z-.025)
            if thickness<.12 or not add(fc,"porte_cochere" if d>3 else "canopy",u,U,z,z+thickness,0,d,assembly=assembly):
                continue
            if d>3 and not all(add(fc,"post",x,x+.32,0,z,d-.48,d-.16,assembly=assembly)
                               for x in (u+.12,U-.44)):
                rollback(n)
                continue
            # Grounded opaque jambs flank the lobby, only on solid wall strips.
            # Not a window frame/material override; no aperture intersection.
            for lo,hi in ((door.u-.58,door.u-.06),(door.u+door.width+.06,door.u+door.width+.58)):
                lo,hi=max(.10,lo),min(fc.length-.10,hi)
                if hi-lo>=.20 and not any(lo<o.u+o.width+.025 and hi>o.u-.025 and o.z<z and o.z+o.height>0 for o in fc.openings):
                    add(fc,"entry_pier",lo,hi,0,z,0,.42,assembly=assembly)
            break

    for fc in ordered_faces:
        if fc.party or fc.courtyard or fc.length < 2.4:
            continue
        key = tuple(map(int, fc.id.rsplit(":", 2)[-2:]))
        role = roles[key]
        windows = [o for o in fc.openings if o.floor and o.role == "window"]
        # Continuous public base on all exposed elevations; avoid intersecting
        # any existing aperture. Stronger cornice on large flat-roof hotels.
        if roof=="flat" and poly.area>=600:
            cz=eave-.25
            if not any(o.z<cz+.17 and o.z+o.height>cz for o in fc.openings):
                add(fc,"crown",.10,fc.length-.10,cz,cz+.17,0,.32,
                    secondary=True,assembly="a02:11:crown:"+fc.id)
        # Horizontal division between public base and upper room volume.
        z = pitch-.19
        if not any(o.z < z+.16 and o.z+o.height > z for o in fc.openings):
            add(fc,"belt",.12,fc.length-.12,z,z+.16,0,.22,
                secondary=role!="entry",assembly="a02:10:belt:"+fc.id)
        # Crown below the observed/inferred envelope (never add height).
        if roof == "flat" and observed_height and not any(o.z<eave-.04 and o.z+o.height>eave-.21 for o in fc.openings):
            add(fc,"crown",.10,fc.length-.10,eave-.21,eave-.04,0,.22,assembly="a02:01:crown:"+fc.id)
        if role == "service":
            continue
        if style in ("gallery","rooms","terraces"):
            for floor in range(1,len(layout.floor_levels)-1):
                row = [o for o in windows if o.floor == floor]
                if not row:
                    continue
                z = layout.floor_levels[floor]+.02
                # Continuous deck runs cost 18 tris each regardless of width.
                # Preserve the main facade at all floors. Large resort wings
                # divide long decks into generous room groups; small wings
                # retain individual balconies. Galleries are shared access.
                if style == "gallery" and archetype.id == "family_inn" and role != "entry" and fc.length < 7:
                    continue
                if style == "rooms":
                    group_size = len(row) if poly.area >= 600 and len(row) >= 6 else 1
                else:
                    group_size = len(row)
                groups = [row[i:i+group_size] for i in range(0,len(row),group_size)]
                secondary = (archetype.id == "family_inn" and role != "entry" and rank[fc.id] >= 2)
                # Atomic facade-wide assembly keeps complete horizontal rhythm
                # at Lite. Resolve collisions by shallower decks or splitting
                # the obstructed run, never suppress an entire long facade.
                # Primary elevation keeps its full stack. Remaining elevations
                # compete by distributed complete floor bands, not whole wings.
                # Odd/even floor interleaving is deterministic and spreads the
                # residual Lite budget vertically and across long exposed walls.
                if role=="entry" or archetype.id=="family_inn":
                    assembly=f"a02:02:deck:0000:{rank[fc.id]:04d}:{fc.id}"
                else:
                    n=len(layout.floor_levels)-2
                    order=sorted(range(1,n+1),key=lambda j:((j-1)%2,abs(j-(n+1)/2),j))
                    assembly=f"a02:02:deck:{1+order.index(floor):04d}:{rank[fc.id]:04d}:{fc.id}"
                def place(group):
                    u = max(.13,min(o.u for o in group)-.18)
                    U = min(fc.length-.13,max(o.u+o.width for o in group)+.18)
                    if not any(u+.07<o.u and o.u+o.width<U-.07 for o in group):
                        return
                    for dep in dict.fromkeys((depth,max(.85,depth*.72),.78)):
                        if add(fc,"gallery" if style in ("gallery","terraces") or len(group)>1 else "stagger",
                               u,U,z,z+.15,0,dep,"balcony_slab",secondary=secondary,
                               guard=.96,assembly=assembly,open_guard=archetype.id=="family_inn"):
                            return
                    if len(group)>1:
                        mid=len(group)//2
                        place(group[:mid]);place(group[mid:])
                for group in groups:
                    place(group)
        elif windows:
            # Distinct large-scale frames/fins along real opaque piers only.
            cols = sorted({round(o.u,5) for o in windows})
            step = 2 if style=="glazed" else 1
            for index,u in enumerate(cols[::step]):
                a, b = max(.08,u-.27), u-.06
                if b-a < .08:
                    continue
                if any(a<o.u+o.width+.025 and b>o.u-.025 for o in windows):
                    continue
                add(fc,"frame" if style=="framed" else "piers",a,b,pitch+.04,
                    eave-.26,0,.30 if style=="framed" else .22,
                    secondary=bool(index%2),assembly=f"a02:04:frame:{rank[fc.id]:04d}:{index:04d}")
    # Recompose large gallery hotels into coherent room wings, not alternating
    # floor deletions. The V1 compiler only supports closed 18-triangle decks;
    # enforce a shared complete-stack representation within the Lite budget.
    # This is a deliberate architectural change to Near, not a cheap mesh ABI.
    if roof=="flat" and poly.area>=600 and style in ("rooms","gallery","terraces") and lite_roof_reserve is not None:
        stacks={}
        for m in modules:
            if m.get("guard"):
                stacks.setdefault(m["facade"],[]).append(m)
        fixed=[m for m in modules if not m.get("guard")]
        def cost(ms):return sum(12+6*bool(m.get("guard")) for m in ms)
        # Flat shell: exact triangulation for simple polygons and holes.
        n=sum(len(r) for r in (footprint.exterior,*footprint.holes))
        shell=4*n+4*len(footprint.holes)-4
        available=733-shell-lite_roof_reserve-cost([m for m in fixed if not m["secondary"]])
        selected=set()
        # Prefer largest total guest-facing band per triangle after the entry.
        # Full vertical sequences have the same topology in Near and Lite.
        for fid,ms in sorted(stacks.items(),key=lambda kv:(kv[0]!=f"{footprint.building_id}:facade:{front[0]}:{front[1]}",
                  -sum(m["U"]-m["u"] for m in kv[1])/cost(kv[1]),rank[kv[0]])):
            if len({round(m["z"],6) for m in ms})!=len(layout.floor_levels)-2:continue
            if cost(ms)>available:continue
            selected.add(fid);available-=cost(ms)
            for m in ms:
                m["secondary"]=False
                m["assembly"]=f"a02:02:deck:0000:{rank[fid]:04d}:{fid}"
        # Treat other wings as non-balcony guest elevations, not as half-
        # missing balconies. Keep opaque vertical pilasters on actual piers.
        kept=[(m,o) for m,o in zip(modules,occupied) if not m.get("guard") or m["facade"] in selected]
        modules[:]=[m for m,o in kept];occupied[:]=[o for m,o in kept]
        # add() IDs must remain unique after filtering; continue with a distinct
        # kind not used earlier. Use only actual opaque gap columns.
        for fc in ordered_faces:
            if fc.id not in stacks or fc.id in selected:continue
            ws=[o for o in fc.openings if o.floor and o.role=="window"]
            gaps=sorted({round(o.u,5) for o in ws})
            for index,u in enumerate(gaps[::3]):
                a,b=max(.10,u-.47),u-.08
                if b-a<.16 or any(a<o.u+o.width+.025 and b>o.u-.025 for o in ws):continue
                if add(fc,"wing_pier",a,b,pitch+.04,eave-.27,0,.34,
                       secondary=available<12,assembly=f"a02:05:wing:{rank[fc.id]:04d}:{index:04d}"):
                    if available>=12:available-=12
        return modules

    # Keep complete facade assemblies before shared allocation. Explicitly
    # reserve for the new roof parapet/core and shell; prioritize main front.
    fixed = [m for m in modules if not m.get("assembly", "").startswith("a02:02:deck:")]
    decks = {}
    for m in modules:
        if m.get("assembly", "").startswith("a02:02:deck:"):
            decks.setdefault(m["assembly"], []).append(m)
    cost = lambda ms: sum(12+6*bool(m.get("guard")) for m in ms)
    remaining = max(0, 2200-max(420,16*len(layout.facades)+100)-cost(fixed))
    chosen = set()
    for key in sorted(decks):
        n = cost(decks[key])
        if n <= remaining:
            chosen.add(key)
            remaining -= n
    return [m for m in modules if not m.get("assembly", "").startswith("a02:02:deck:") or m["assembly"] in chosen]


def setback_candidate(spec):
    """Unconsumed massing candidate, never interpreted as an OSM observation.

    Avoid guessed terraces with observed parts, party walls, holes, or roof
    conflicts. A coordinator-reviewed shell/semantic compiler must consume it.
    """
    if (spec.get("archetype") != "terraced_aparthotel" or spec.get("roof") != "flat"
        or spec["floors"] < 4 or spec.get("party_edges") or
        spec["footprint"].get("holes") or
        spec.get("geo",{}).get("observations_osm",{}).get("building:part")):
        return None
    base = Polygon(spec["footprint"]["exterior"])
    if not base.is_valid or base.area <= 0:
        return None
    upper = base.buffer(-1.35,join_style=2)
    if (upper.geom_type != "Polygon" or upper.is_empty or not upper.is_valid or
        upper.interiors or not base.covers(upper) or upper.area/base.area < .60):
        return None
    floors = spec["floors"]
    lower = max(2, floors-2)
    return dict(source="inferred_candidate_not_active", lower_floors=lower,
                upper_floors=floors-lower, split_z=spec["eave_m"]*lower/floors,
                top_m=spec["top_m"], upper_ring=list(upper.exterior.coords)[:-1])
