"""A05 open parking Far: retain genuine voids, not an opaque envelope.

Experimental geometry-only reduction of the existing Lite structural solids.
No shared compiler activation, fake windows, or inferred circulation guarantee.
Reject an impossible budget rather than closing an open structure.
"""
from collections import defaultdict
from itertools import combinations
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from .parking import Solid, RimDeck, _parts, structure, mesh, containment_audit
from shapely.geometry.polygon import orient


def open_far_v2(footprint, levels, party=(), *, roof="covered", cap=300, access=False):
    if type(cap) is not int or not 1<=cap<=300:
        raise ValueError("Far cap must be 1..300")
    if roof!="covered" or party or footprint.holes:
        raise ValueError("Far V2 requires covered standalone contour without holes; use validated fallback")
    lite=structure(footprint,levels,party,envelope="open",tier="Lite",roof=roof,access=access)
    # All floor/roof slabs and real party-wall structure remain. For an open
    # rooftop the actual top barrier must remain, not a fictional roof slab.
    mandatory=[s for s in lite if s.role in ("deck","roof","wall")]
    p=footprint.polygon()
    inner=p.buffer(-.12,join_style=2)
    if inner.geom_type!="Polygon" or not inner.is_valid or inner.is_empty or inner.interiors:
        raise ValueError("unsupported Far rim inset")
    inner=orient(inner,sign=1.)
    if len(inner.exterior.coords)!=len(p.exterior.coords):
        raise ValueError("Far rim changed corner topology")
    mandatory=[RimDeck(s.role,s.xy,s.low,s.high,inner,s.high+.57)
               if s.role=="deck" and s.low>0. else s for s in mandatory]
    cost=len(mesh(mandatory))
    if cost>cap:
        raise ValueError("Far mandatory decks/party/top exceed budget")
    rings=(footprint.exterior,*footprint.holes)
    exposed={(r,i):LineString([a,b]) for r,ring in enumerate(rings)
             for i,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])) if (r,i) not in set(party)}
    groups=defaultdict(list)
    for s in lite:
        if s.role=="column":
            groups[s.xy.wkb].append(s)
    candidates=[]
    for group in groups.values():
        xy=group[0].xy
        edges={k for k,line in exposed.items() if xy.distance(line)<1e-7}
        if not edges:
            continue # interior columns are beyond the Far silhouette need
        # At Far only: replace a clipped rectangular column by an inscribed
        # triangular prism if it retains the same exposed edges and >=45%
        # of its footprint. Keep its actual vertical spans; never add a new
        # support or move it across the OSM boundary.
        choices=[]
        for corners in combinations(list(xy.exterior.coords)[:-1],3):
            q=Polygon(corners)
            if q.area<.45*xy.area or not xy.buffer(1e-9).covers(q):
                continue
            if any(q.distance(exposed[e])>=1e-7 for e in edges):
                continue
            if q.difference(xy).area>1e-9:continue
            choices.append(q)
        if choices:
            q=max(choices,key=lambda p:(p.area,p.wkb))
            reduced=[Solid(s.role,q,s.low,s.high) for s in group]
            if len(mesh(reduced))<len(mesh(group)):group=reduced
        group=sorted(group,key=lambda s:s.low)
        if len(group)!=len(levels)-1 or any(a.high>b.low for a,b in zip(group,group[1:])):continue
        # Preserve the selected original section; span only hidden slab volumes.
        group=[Solid("column",group[0].xy,group[0].low,group[-1].high)]
        candidates.append(dict(solids=group,edges=edges,cost=len(mesh(group)),
                               center=xy.centroid,key=xy.wkb))
    selected=[];remaining=set(exposed)
    # First ensure every exposed edge reads as supported. Choosing a corner
    # can support two faces with one column stack. Preserve the same stack
    # through every floor; do not make a floor float to save triangles.
    while remaining:
        choices=[c for c in candidates if c["edges"]&remaining and cost+c["cost"]<=cap]
        if not choices:raise ValueError("Far budget cannot retain exposed-edge supports")
        chosen=max(choices,key=lambda c:(len(c["edges"]&remaining)/c["cost"],len(c["edges"]&remaining),
                                         -c["cost"],c["key"]))
        selected.append(chosen);candidates.remove(chosen);remaining-=chosen["edges"];cost+=chosen["cost"]
    # Spend remaining geometry only on additional well-spaced perimeter
    # stacks. No continuous barriers across occupied levels in Far.
    while True:
        choices=[c for c in candidates if cost+c["cost"]<=cap]
        if not choices:break
        chosen=max(choices,key=lambda c:(min((c["center"].distance(d["center"]) for d in selected),default=0.),
                                         -c["cost"],c["key"]))
        selected.append(chosen);candidates.remove(chosen);cost+=chosen["cost"]
    solids=tuple(mandatory+[s for c in selected for s in c["solids"]])
    containment_audit(p,solids)
    triangles=mesh(solids)
    if len(triangles)!=cost or len(triangles)>cap:
        raise ValueError("Far measured triangle budget mismatch")
    if max(s.high for s in solids)!=levels[-1] or min(s.low for s in solids)!=0.:
        raise ValueError("Far structure changed vertical envelope")
    return solids,dict(triangles=cost,column_stacks=len(selected),edge_coverage=len(exposed),
                       geometry="open physical stepped decks and continuous supports",omitted="interior columns and thin rails; integrated elevated rims retained",
                       roof=roof,closed_proxy=False)
