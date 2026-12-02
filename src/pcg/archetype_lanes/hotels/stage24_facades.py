"""Stage24 hotel facade repair: partial planimetric party walls only.

Opt-in semantic recipe postprocessor, never a global dispatch or mesh rewrite.
Full contact or missing vertical context remains conservative. A separate
showcase placement is not evidence that an actual GIS neighbour disappeared.
"""
from copy import deepcopy
import math
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg._grammar_bays import window_offsets

TIERS = ("Near", "Lite", "Far")
CONTACT = .10       # same tolerance as frozen GIS case producer
SIDE_MARGIN = .25   # no opening touching a neighbour boundary
CLEAR_DEPTH = .60   # small exterior clear corridor, not a balcony


def _context(spec):
    fp = Footprint(spec["building_id"], spec["footprint"]["exterior"],
                   spec["footprint"].get("holes", ()))
    if "obstacles" not in spec or "party_edges" not in spec:
        raise ValueError("missing frozen adjacency provenance")
    obstacles = [Polygon(x["exterior"], x.get("holes", ()))
                 for x in spec["obstacles"]]
    if any(not p.is_valid or p.is_empty for p in obstacles):
        raise ValueError("invalid neighbour geometry")
    return fp, unary_union(obstacles)


def _line_parts(geometry):
    if geometry.geom_type == "LineString":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from _line_parts(part)


def _blocked_intervals(line, obstacle):
    blocked = line.intersection(obstacle.buffer(CONTACT))
    intervals = sorted((min(line.project(part.interpolate(0)),
                            line.project(part.interpolate(part.length))),
                        max(line.project(part.interpolate(0)),
                            line.project(part.interpolate(part.length))))
                       for part in _line_parts(blocked) if part.length > 1e-8)
    merged = []
    for lo, hi in intervals:
        if merged and lo <= merged[-1][1] + 1e-8:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged


def adjacency_report(spec):
    """Report exact metric contact intervals, never infer neighbour heights."""
    fp, obstacle = _context(spec)
    rings = (fp.exterior, *fp.holes)
    rows = []
    for r, i in sorted(set(map(tuple, spec["party_edges"]))):
        if not (0 <= r < len(rings) and 0 <= i < len(rings[r])):
            raise ValueError("invalid canonical party edge")
        ring = rings[r]
        line = LineString((ring[i], ring[(i+1) % len(ring)]))
        intervals = _blocked_intervals(line, obstacle)
        blocked = sum(b-a for a,b in intervals)
        # Missing contact is inconsistent provenance, not permission to open.
        classification = ("unresolved" if blocked < CONTACT else
                          "full_contact" if line.length-blocked < 2*SIDE_MARGIN+.60
                          else "partial_contact")
        rows.append(dict(facade=f"{fp.building_id}:facade:{r}:{i}",
                         ring=r, edge=i, length_m=line.length,
                         blocked_intervals_m=intervals,
                         blocked_m=blocked, exposed_m=line.length-blocked,
                         classification=classification))
    return rows


def _new_windows(f, profile, levels, row, obstacle, host):
    """Keep archived bay grid and physical walls; infer ordinary guest windows
    only in entire free bay rectangles. No new entrances or walkable access."""
    L = float(f["length"])
    a, b = f["start"], f["end"]
    tx, ty = (b[0]-a[0])/L, (b[1]-a[1])/L
    nx, ny = ty, -tx
    if math.dist((nx,ny), f["outward"]) > 1e-6:
        raise ValueError("facade outward drift")
    width, spacing, margin = (float(profile[k]) for k in
                              ("window_width","spacing","margin"))
    height, sill, recess = (float(profile[k]) for k in
                            ("window_height","sill","recess"))
    if not (width >= .60 and height >= .60 and spacing > width and
            min(margin,sill,recess)>0):
        raise ValueError("invalid recovered room profile")
    centers = window_offsets(L, width, spacing, margin)
    out = []
    # Reserve the original ground-floor service/podium condition. Do not
    # fabricate a new lobby or street access on a newly exposed upper wing.
    for bay, center in enumerate(centers):
        u, U = center-width/2, center+width/2
        lo, hi = max(0., u-SIDE_MARGIN), min(L, U+SIDE_MARGIN)
        if any(min(hi,d)-max(lo,c)>1e-8
               for c,d in row["blocked_intervals_m"]):
            continue
        def xy(t, n):
            return a[0]+tx*t+nx*n, a[1]+ty*t+ny*n
        corridor = Polygon([xy(lo,0),xy(hi,0),
                            xy(hi,CLEAR_DEPTH),xy(lo,CLEAR_DEPTH)])
        if corridor.intersection(obstacle).area > 1e-8 or corridor.intersection(host).area > 1e-8:
            continue
        for floor in range(1,len(levels)-1):
            if sill+height+.05 > levels[floor+1]-levels[floor]+1e-8:
                continue
            out.append(dict(id=f'{f["id"]}:window:{floor}:{bay}',
                            role="window",floor=floor,u=u,
                            z=levels[floor]+sill,width=width,height=height,recess=recess))
    return sorted(out,key=lambda o:(o["floor"],o["u"]))


def repair_recipes(spec, recipes):
    """Return copied three-tier recipe family and audit.

    Inputs are the exact archived semantic recipes for the same building.
    The PCG2 blobs, keys, triangles, original openings, source spec and all
    non-target plan fields stay unchanged. Compile PCS1 on the returned
    recipes with the existing native compiler; never use old semantic bytes.
    """
    if spec.get("use") != "hotel" or set(recipes) != set(TIERS):
        raise ValueError("requires hotel and complete three-tier family")
    fp, obstacle = _context(spec)
    rows = adjacency_report(spec)
    work = deepcopy(recipes)
    rings = (fp.exterior,*fp.holes)
    report = []
    for row in rows:
        rec = dict(row,added=0,added_ids=[])
        report.append(rec)
        if row["classification"] != "partial_contact":
            continue
        fid = row["facade"]
        ring = rings[row["ring"]]; i = row["edge"]
        candidates = []
        for tier in TIERS:
            plan = work[tier]["plan"]
            if plan["id"] != fp.building_id or plan.get("use") != "hotel":
                raise ValueError("recipe source identity mismatch")
            arch = plan["architecture"]
            levels = arch["floor_levels"]
            if len(levels) != spec["floors"]+1 or abs(levels[-1]-spec["eave_m"])>1e-6:
                raise ValueError("recipe floor contract drift")
            faces = [f for f in arch["facades"] if f["id"]==fid]
            if len(faces)!=1:
                raise ValueError("ambiguous canonical facade")
            f = faces[0]
            if (math.dist(f["start"],ring[i])>1e-6 or
                math.dist(f["end"],ring[(i+1)%len(ring)])>1e-6 or
                abs(f["length"]-row["length_m"])>1e-6):
                raise ValueError("recipe edge geometry drift")
            if not f["party"] or f["openings"]:
                # This v1 acts only on a completely suppressed archived wall;
                # no overwriting an existing repair or mixed wall layout.
                raise ValueError("expected original fully suppressed facade")
            openings = _new_windows(f,f.get("profile",arch["profile"]),
                                    levels,row,obstacle,fp.polygon())
            candidates.append((f,openings))
        if not all(c[1]==candidates[0][1] for c in candidates):
            raise ValueError("new room identity or rectangle differs across LOD")
        openings = candidates[0][1]
        if openings:
            for f, ops in candidates:
                f["party"] = False
                f["openings"] = ops
            rec.update(added=len(openings),added_ids=[o["id"] for o in openings])
    return work,report
