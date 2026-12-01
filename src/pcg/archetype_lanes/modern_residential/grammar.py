"""A01 architectural grammar, compatible with canonical facade grid.

This module is dispatched only by the explicit Architecture Adapter V1 lane flag. Geometry
candidates use the existing Adler module records; finish intents require the
coordinator's reviewed export/shader adapter. No inferred mass is labelled GIS.
"""
from dataclasses import dataclass, replace
import math

from shapely.geometry import Polygon

from pcg.architecture import Profile, plan_facades
from pcg.archetypes import stable
from pcg._grammar_bays import window_offsets


@dataclass(frozen=True)
class Style:
    width: float
    height: float
    sill: float
    spacing: float
    recess: float
    base_floors: int
    group: int
    balcony: str
    depth: float
    finish: str
    accent: str


PROFILES = {
    "industrial_grid": Style(1.75, 1.65, .68, 2.95, .18, 3, 5, "rare", .95, "light_ceramic", "warm_clinker"),
    "sectional_entrances": Style(1.85, 1.72, .62, 3.05, .18, 2, 4, "columns", 1.15, "light_render", "warm_clinker"),
    "staggered_balconies": Style(1.85, 1.83, .52, 3.05, .18, 2, 4, "paired", 1.20, "light_ceramic", "terracotta"),
    "brick_deep_bays": Style(1.52, 2.02, .44, 2.65, .28, 1, 3, "columns", 1.00, "warm_clinker", "dark_clinker"),
    "perimeter_urban": Style(1.80, 1.95, .47, 2.95, .23, 1, 4, "columns", 1.15, "warm_clinker", "light_render"),
    "stacked_frame": Style(2.15, 2.12, .32, 3.15, .20, 2, 4, "paired", 1.35, "light_render", "dark_clinker"),
    "transitional_loggia": Style(1.46, 1.64, .72, 2.70, .16, 1, 3, "columns", 1.10, "pastel_render", "warm_clinker"),
    "glass_corner_tower": Style(2.42, 2.39, .24, 3.10, .15, 2, 4, "corner", 1.05, "light_metal", "dark_metal"),
    "horizontal_terraces": Style(2.32, 2.27, .32, 3.08, .20, 1, 4, "ribbon", 1.55, "light_render", "warm_metal"),
    "landmark_fins": Style(2.15, 2.30, .30, 3.12, .20, 2, 3, "columns", 1.25, "light_metal", "dark_metal"),
}


OPAQUE_GUARD_PROFILES = frozenset(("horizontal_terraces", "staggered_balconies",
    "industrial_grid", "stacked_frame", "sectional_entrances", "landmark_fins"))


def _style(archetype):
    if getattr(archetype, "use", None) != "apartments" or archetype.id not in PROFILES:
        raise ValueError("A01 only accepts modern residential catalog entries")
    return PROFILES[archetype.id]


def select(footprint, seed, floors, year=None, roof=None, region="black_sea"):
    """Candidate prior only; caller MUST retain existing old-stock routing.

    A known pre-1990 year or unsupported roof abstains. Unknown year is not
    evidence of modernity. Selection does not mutate the source geometry.
    """
    from pcg.adler import ARCHETYPES, compatible_year
    if year is not None and year < 1990:
        return None
    if roof not in (None, "flat"):
        return None
    poly = footprint.polygon()
    lengths = [math.dist(a, b) for a, b in zip(footprint.exterior,
               footprint.exterior[1:] + footprint.exterior[:1])]
    longest = max(lengths)
    slender = longest * longest / poly.area
    choices = []
    for a in ARCHETYPES:
        if a.id not in PROFILES or a.use != "apartments":
            continue
        if not a.levels[0] <= floors <= a.levels[1] or not compatible_year(a, year):
            continue
        w = a.weight
        if year is not None and year < 2005:
            w *= 5 if a.id == "transitional_loggia" else 1
        if a.id == "sectional_entrances" and longest >= 24:
            w *= 3
        if a.id == "perimeter_urban" and footprint.holes:
            w *= 4
        if a.id in ("glass_corner_tower", "landmark_fins") and slender > 4:
            w = max(1, w // 3)
        if region == "black_sea" and a.id == "horizontal_terraces":
            w *= 3
        choices.append((a, w))
    if not choices:
        return None
    ticket = stable(footprint.building_id, seed, "a01-profile-v1") % sum(w for _, w in choices)
    for a, w in choices:
        if ticket < w:
            return a
        ticket -= w
    raise AssertionError("weighted selection exhausted")


def plan(footprint, archetype, floors, eave, party, seed, direction=None):
    """Reuse shared floor/bay fitter and keep exact center alignment for LUT."""
    from pcg.adler import _front_edge
    s = _style(archetype)
    if type(floors) is not int or floors < 1 or not math.isfinite(eave) or eave / floors < 2.1:
        raise ValueError("A01 unsupported floor dimensions")
    pitch = eave / floors
    front = _front_edge(footprint, party, direction)
    height = min(s.height, pitch - s.sill - .16)
    p = Profile(archetype.id, s.width, height, s.sill, s.spacing, .43,
                1.35, min(2.25, pitch - .20), s.recess)
    local = {}
    for ri, ring in enumerate((footprint.exterior, *footprint.holes)):
        for ei, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1])):
            length = math.dist(a, b)
            # Tiny GIS facets stay geometrically exact. On a viable short
            # facet fit a single pane, rather than a storey-high blind strip.
            if 1.35 <= length < p.window_width + 2 * p.margin:
                w = min(p.window_width, length - .48)
                local[(ri, ei)] = replace(p, window_width=w, spacing=max(w + .32, length), margin=.23)
            elif ri > 0:
                local[(ri, ei)] = replace(p, window_width=min(1.65, p.window_width))
    layout = plan_facades(footprint, eave, floors, p, entrance_edge=front,
                          party_edges=party, slot_policy=lambda *args: "window",
                          facade_profiles=local)
    overrides = {f"{footprint.building_id}:facade:{r}:{i}": v for (r, i), v in local.items()}
    phase = stable(footprint.building_id, seed, "a01-axes") % s.group
    faces = []
    for fc in layout.facades:
        openings = []
        for o in fc.openings:
            if o.role != "window":
                openings.append(o)
                continue
            bay = int(o.id.rsplit(":", 1)[1])
            width, h, z = o.width, o.height, o.z
            communal = archetype.id in ("sectional_entrances", "transitional_loggia") and (bay + phase) % s.group == 0
            if communal:
                width *= .57
                h = min(h, 1.45)
                z = layout.floor_levels[o.floor] + max(.48, min(.82, pitch - h - .15))
            elif archetype.id == "glass_corner_tower" and (bay + phase) % s.group == 1:
                width *= .75
                # Residential service/solid pier rhythm, not office curtain wall.
                h *= .85
            elif archetype.id in ("brick_deep_bays", "perimeter_urban") and (bay + phase) % s.group == 1:
                width *= .76
            if o.floor == 0 and not communal:
                # A continuous base rhythm distinct from typical apartments.
                h = min(pitch - .43, max(h, 1.92))
                z = .24
            if archetype.id == "stacked_frame" and o.floor >= floors - 2:
                width *= .82
            openings.append(replace(o, u=o.u + (o.width - width) / 2,
                                    width=width, height=h, z=z))
        faces.append(replace(fc, openings=tuple(openings)))
    return replace(layout, facades=tuple(faces)), front, overrides


def finish_intent(footprint, layout, archetype, seed, overrides=None):
    """Ordered non-overlapping-in-priority finish rectangles; no shader write.

    Coordinates are metric facade U and global local Z. Priority defines
    overlap; base wins over vertical blocks, which win over body. The same
    records must be used at all tiers. Material keys are A01 intents, not
    existing PBR IDs. Explicit party walls receive only a body finish.
    """
    s = _style(archetype)
    levels = layout.floor_levels
    nf = len(levels) - 1
    base = min(s.base_floors, max(1, nf // 4))
    overrides = overrides or {}
    palette = stable(footprint.building_id, seed, "a01-palette") % 3
    rows = []
    for fc in layout.facades:
        rows.append(dict(facade=fc.id, u=0., U=fc.length, z=0., Z=levels[-1],
                         finish=s.finish, priority=0, palette=palette))
        if fc.party:
            continue
        fp = overrides.get(fc.id, layout.profile)
        cc = window_offsets(fc.length, fp.window_width, fp.spacing, fp.margin)
        if len(cc) >= 4 and archetype.id not in ("horizontal_terraces", "brick_deep_bays"):
            left = (cc[0] + cc[1]) / 2
            right = (cc[min(len(cc)-1, s.group-1)] + cc[min(len(cc)-1, s.group-2)]) / 2
            if right > left:
                rows.append(dict(facade=fc.id, u=left, U=right, z=levels[base], Z=levels[-1],
                                 finish=s.accent, priority=1, palette=palette))
        rows.append(dict(facade=fc.id, u=0., U=fc.length, z=0., Z=levels[base],
                         finish=s.accent, priority=2, palette=palette))
        if archetype.id in ("stacked_frame", "transitional_loggia", "landmark_fins") and nf >= 6:
            rows.append(dict(facade=fc.id, u=0., U=fc.length, z=levels[-2], Z=levels[-1],
                             finish=s.accent, priority=3, palette=palette))
    return rows


def attachments(footprint, layout, front, archetype, seed, roof, eave,
                observed_height, obstacles=()):
    """Geometry candidates in existing Adler module format.

    Real guard cards use the existing alpha-cutout material. No internal
    loggias, pretend glazing boxes, or invented building parts. Bounds and
    obstacle checks apply to complete balcony envelope, including guard.
    """
    s = _style(archetype)
    poly = footprint.polygon()
    modules = []
    occupied = []
    levels = layout.floor_levels
    nf = len(levels) - 1
    phase = stable(footprint.building_id, seed, "a01-balcony") % s.group
    front_id = None if front is None else f"{footprint.building_id}:facade:{front[0]}:{front[1]}"

    def add(fc, kind, u, U, z, Z, depth, material="concrete", guard=0.,
            secondary=False, assembly=None, open_guard=True):
        if not (.045 <= u < U <= fc.length - .045 and U-u >= .08 and Z-z >= .025
                and z >= 0 and Z+guard <= eave + 1e-8 and depth > 0):
            return False
        # Opaque attachment bodies must not mask canonical openings. Guard
        # envelopes are intentionally in front of their accessible windows.
        if any(min(U,o.u+o.width) > max(u,o.u)+1e-7 and
               min(Z,o.z+o.height) > max(z,o.z)+1e-7 for o in fc.openings):
            return False
        shape = Polygon([fc.point(x, 0, -d)[:2] for x, d in
                         ((u,0),(U,0),(U,depth),(u,depth))])
        if shape.intersection(poly).area > 1e-6 or any(shape.intersection(g).area > 1e-6 for g in obstacles):
            return False
        if any(z < high-1e-7 and Z+guard > low+1e-7 and
               shape.intersection(g).area > 1e-6 for g, low, high in occupied):
            return False
        occupied.append((shape, z, Z+guard))
        m = dict(id=f"{fc.id}:a01:{kind}:{len(modules)}", kind=kind, facade=fc.id,
                 u=u, U=U, z=z, Z=Z, d0=-.015, d1=depth,
                 material=material, secondary=secondary)
        if guard:
            m.update(guard=guard, open_guard=open_guard)
        if assembly:
            m["assembly"] = assembly
        modules.append(m)
        return True

    faces = sorted(layout.facades, key=lambda fc: (fc.id != front_id, -fc.length, fc.id))
    signature_count = 0
    signature_limit = 6 if archetype.id=="stacked_frame" else 12
    facade_rank = {fc.id: i for i, fc in enumerate(faces)}
    # Flat canonical shell: two triangulated polygon caps plus walls.
    # Reserve entry/base headroom before selecting a Lite-sized gallery stack.
    shell_cost=4*len(layout.facades)+4*len(footprint.holes)-4
    max_ribbon_floors=max(1,(600-shell_cost-48)//18)
    principal_ribbon=next((fc.id for fc in faces if not fc.party and not fc.courtyard
        and sum(o.role=="window" and o.floor==1 for o in fc.openings)>=2),None)
    # Signature relief and entry/roof trim are generated before deck geometry.
    # The common allocator sorts whole assemblies by ID. Explicit priorities
    # prevent repeated decks from exhausting the budget before signature ribs.
    for fc in faces:
        if fc.party or fc.length < 2.1:
            continue
        windows = [o for o in fc.openings if o.role == "window"]
        # Real horizontal members delimit multi-storey architectural frames.
        # Reserve their volumes before placing piers and decks; the common
        # shell remains unchanged, so this is relief, not occupied massing.
        frame_bands=[]
        frame_assembly=f"a01-{'00' if fc.id==front_id else '16'}-frame-{facade_rank[fc.id]:03d}"
        if archetype.id=="stacked_frame" and fc.length>=6. and not fc.courtyard:
            for k in sorted({nf//3,2*nf//3}):
                if 1<k<nf-1:
                    z,Z=levels[k]-.12,levels[k]+.10
                    if add(fc,"stack",.07,fc.length-.07,z,Z,.42,
                           secondary=False,assembly=frame_assembly):
                        frame_bands.append((z,Z))
        # Repeated exterior fins occupy actual piers, never glazing.
        if fc.length >= 5.0 and signature_count < signature_limit and archetype.id in ("brick_deep_bays","sectional_entrances","stacked_frame","landmark_fins"):
            cols = sorted({round(o.u,5) for o in windows if o.floor == 1})
            for idx, u in enumerate(cols):
                if idx % (2 if archetype.id=="landmark_fins" else s.group):
                    continue
                if signature_count >= signature_limit:
                    break
                # The primary frame must leave room for residential decks.
                # Preserve at most three full-height piers on its face; use
                # remaining signature members on secondary elevations.
                if archetype.id=="stacked_frame" and fc.id==front_id and signature_count>=3:
                    break
                a,b=max(.05,u-.32),u-.095
                if any(min(b,o.u+o.width)>max(a,o.u) and o.floor>0 for o in windows):
                    continue
                kind="fins" if archetype.id=="landmark_fins" else "piers"
                depth={"landmark_fins":.55,"stacked_frame":.40,"brick_deep_bays":.28}.get(archetype.id,.22)
                spans=[]; cursor=levels[1]+.05
                for lo,hi in frame_bands:
                    spans.append((cursor,lo));cursor=hi
                spans.append((cursor,eave-.15))
                assembly=frame_assembly if frame_bands else f"a01-00-signature-{signature_count:02d}"
                added=[add(fc,kind,a,b,lo,hi,depth,secondary=False,assembly=assembly)
                       for lo,hi in spans if hi-lo>=.025]
                if any(added):
                    signature_count += 1
        # Entry canopy attached to the actual existing canonical door.
        for o in fc.openings:
            if o.role=="door":
                z=o.z+o.height+.09
                if z+.16 <= levels[1]:
                    add(fc,"canopy",max(.05,o.u-.38),min(fc.length-.05,o.u+o.width+.38),
                        z,z+.16,1.20,secondary=False, assembly=f"a01-01-entry:{fc.id}")
        # Opaque base cornice: pronounced structural seam between retail/entry
        # plinth and apartments, never a slab that hides glazing.
        if archetype.id in ("industrial_grid","perimeter_urban","horizontal_terraces","transitional_loggia") and fc.length>=4.:
            k=min(s.base_floors,max(1,nf//4))
            add(fc,"belt",.06,fc.length-.06,levels[k]-.12,levels[k]-.025,.22,
                secondary=False,assembly=f"a01-05-base-{facade_rank[fc.id]:03d}")
        # Roof trim stays below the observed/inferred top. A real parapet
        # needs coordinated shell height accounting, not an added storey.
        if roof=="flat":
            if not add(fc,"crown",.05,fc.length-.05,eave-.25,eave-.025,.20,
                       secondary=False,assembly="a01-10-crown"):
                add(fc,"crown",.05,fc.length-.05,eave-.12,eave-.025,.12,
                    secondary=False,assembly="a01-10-crown")
    # Deck candidates follow only after structural/trim clearances are reserved.
    # Reserve one long, contiguous principal balcony run for column-based
    # profiles, after the indispensable signature and entry, ahead of trim.
    # Estimate the exact shared allocator cost of earlier opaque boxes.
    primary_cost=sum(12 for m in modules if m.get("assembly","").startswith(("a01-00","a01-01")))
    crown_cost=sum(12 for m in modules if m["kind"]=="crown")
    # Reserve the complete crown where it can fit beside a useful deck run.
    crown_reserve=crown_cost if crown_cost<=600-shell_cost-primary_cost-90 else 0
    column_chunk=max(1,min(nf-1,(600-shell_cost-primary_cost-crown_reserve-36)//18))
    principal_column=None
    for fc in faces:
        if fc.party or fc.length < 2.1:
            continue
        windows = [o for o in fc.openings if o.role == "window"]
        # The court remains residential, but protruding modules are omitted
        # on courtyard walls until their shared clearance model is reviewed.
        if not fc.courtyard:
            by_floor = {f: sorted((o for o in windows if o.floor == f), key=lambda o: o.u)
                        for f in range(1, nf)}
            for floor, ops in by_floor.items():
                if not ops:
                    continue
                groups = []
                if s.balcony == "ribbon":
                    # A gallery spans at least two apertures. Do not scatter
                    # single-window balconies onto short segmented GIS facets.
                    if len(ops) >= 2:
                        groups = [ops[i:i+6] for i in range(0,len(ops),6)]
                        if len(groups) > 1 and len(groups[-1]) == 1:
                            groups[-2].extend(groups.pop())
                        groups = [run for run in groups if len(run) >= 2]
                else:
                    for idx, o in enumerate(ops):
                        bay = int(o.id.rsplit(":", 1)[1])
                        choose = (
                            s.balcony == "rare" and fc.id == front_id and (bay+phase)%7 == 0 or
                            s.balcony == "columns" and (bay+phase)%s.group == 1 or
                            s.balcony == "paired" and (bay+phase+((floor-1)//2)*2)%s.group == 1 or
                            s.balcony == "corner" and fc.id == front_id and idx in (0,len(ops)-1)
                        )
                        if choose:
                            groups.append([o])
                for group in groups:
                    a, b = group[0], group[-1]
                    u, U = max(.09,a.u-.20), min(fc.length-.09,b.u+b.width+.20)
                    if u+.075 >= a.u or U-.075 <= b.u+b.width:
                        continue
                    # Match the shared balcony_access threshold (.17 m).
                    # Assembly includes a two-floor design group, allowing
                    # atomic Near/Lite omission rather than clipping guards.
                    col = int(a.id.rsplit(":",1)[1])
                    band = (floor-1)//2
                    rank = stable(footprint.building_id, seed, fc.id, col, band, "a01-lod") % 1000000
                    if s.balcony == "ribbon":
                        # V3 native review: isolated middle three floors in Lite
                        # are not a coherent stack. Reserve an entire principal
                        # vertical run if its actual shell budget allows it.
                        # On very tall/complex cases retain longest feasible
                        # contiguous groups rather than random missing floors.
                        chunk = max(1,min(nf-1,max_ribbon_floors)) if fc.id==principal_ribbon else 3
                        band = (floor-1)//chunk
                        priority = "02" if fc.id == principal_ribbon else "12"
                        assembly = f"a01-{priority}-ribbon-{facade_rank[fc.id]:03d}:{col:04d}:{band:03d}"
                    elif s.balcony in ("columns","corner","rare"):
                        # Complete vertical stacks where feasible, not randomly
                        # sampled pairs scattered up the facade.
                        if fc.id==front_id and s.balcony=="columns" and (principal_column is None or col==principal_column):
                            if principal_column is None:
                                principal_column=col
                            if floor<=column_chunk:
                                assembly=f"a01-02-column-{col:04d}:000"
                            else:
                                assembly=f"a01-20-column-{col:04d}:{(floor-1-column_chunk)//4:03d}"
                        else:
                            assembly = f"a01-20-stack-{facade_rank[fc.id]:03d}:{col:04d}:{(floor-1)//4:03d}"
                    else:
                        if archetype.id=="stacked_frame" and fc.id==front_id:
                            # Keep front paired balcony groups before the other
                            # frames, after the roof and primary facade relief.
                            # Order from the central height band outwards.
                            center_rank=abs(2*band-(nf-2)//2)
                            assembly=f"a01-11-deck-{center_rank:03d}:{col:04d}:{band:03d}"
                        else:
                            assembly = f"a01-20-deck-{rank:06d}:{fc.id}:{col}:{band}"
                    add(fc, "gallery" if s.balcony=="ribbon" else "stagger",
                        u,U,levels[floor]+.01,levels[floor]+.17,s.depth,
                        "balcony_slab", .95, secondary=False, assembly=assembly,
                        open_guard=archetype.id not in OPAQUE_GUARD_PROFILES)
        # Baskets only where a real sill leaves room; no arbitrary units
        # suspended in front of windows or through balcony guard envelopes.
        if archetype.id in ("industrial_grid","sectional_entrances","staggered_balconies"):
            for o in windows:
                floor=o.floor
                if floor==0 or o.z-levels[floor] < .60 or o.width<.9:
                    continue
                z=o.z-.53
                add(fc,"facade_ac",o.u+.05,o.u+min(o.width-.05,.92),
                    z,o.z-.08,.42,secondary=True)
    return modules
