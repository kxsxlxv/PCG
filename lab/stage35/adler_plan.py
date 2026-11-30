"""Join Adler architecture to the Stage 35 geometry and semantic contracts."""
from dataclasses import asdict, replace
import math

from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import split, unary_union

from pcg import adler, massing
from pcg.archetypes import stable
from pcg.footprint import Footprint
from pcg.geometry import Shell, Surface
from stage35.archetype_dispatch import LANES, load_lane


def profile_roof(footprint, eave, rise, roof):
    """Piecewise planar roof over the exact outline and holes."""
    flat = massing.build_massing(footprint, eave).shell
    poly = footprint.polygon()
    ring = footprint.exterior
    a, b = max(zip(ring, ring[1:] + ring[:1]), key=lambda edge: math.dist(*edge))
    length = math.dist(a, b)
    tx, ty = (b[0]-a[0])/length, (b[1]-a[1])/length

    def normal(point):
        return -ty*(point[0]-a[0]) + tx*(point[1]-a[1])

    low, high = min(map(normal, ring)), max(map(normal, ring))
    reach = math.hypot(poly.bounds[2]-poly.bounds[0], poly.bounds[3]-poly.bounds[1]) * 2
    breaks = {"shed":(), "gable":(.5,), "mansard":(.20,.50,.80)}[roof]
    ridges = []
    pieces = (poly,)
    for fraction in breaks:
        offset = low + fraction*(high-low)
        x, y = a[0]-offset*ty, a[1]+offset*tx
        ridge = LineString([(x-reach*tx,y-reach*ty),(x+reach*tx,y+reach*ty)])
        ridges.append(ridge)
        pieces = tuple(part for piece in pieces for part in split(piece, ridge).geoms)

    def height(point):
        t = min(1.,max(0.,(normal(point)-low)/(high-low)))
        section = min(t,1-t)
        if roof=="shed":
            return eave+rise*t
        if roof=="gable":
            return eave+rise*(2*section)
        # Steep lower skirt, shallow upper slope.
        return eave+rise*(min(section,.20)*3.65+max(0.,section-.20)*.90)

    points = list(flat.vertices)
    vertices = {tuple(round(v,9) for v in point):i for i,point in enumerate(points)}

    def vertex(p):
        key=tuple(round(v,9) for v in p)
        if key not in vertices:
            vertices[key] = len(points)
            points.append(p)
        return vertices[key]

    surfaces = [s for s in flat.surfaces if s.role == "base"]
    for ri,boundary in enumerate((ring,*footprint.holes)):
        for ei,(p,q) in enumerate(zip(boundary,boundary[1:]+boundary[:1])):
            edge=LineString([p,q])
            crests=[edge.intersection(ridge) for ridge in ridges]
            crossings=[(crest.x,crest.y) for crest in crests if crest.geom_type=="Point" and not crest.is_empty
                       and min(crest.distance(Point(p)),crest.distance(Point(q))) > 1e-8]
            upper = [q,*sorted(crossings,key=lambda pos:math.dist(pos,q)),p]
            wall = [(p[0],p[1],0.),(q[0],q[1],0.)] + [(u,v,height((u,v))) for u,v in upper]
            surfaces.append(Surface(f"{footprint.building_id}:wall:{ri}:{ei}", "wall",
                                    tuple(map(vertex,wall))))
    for piece in pieces:
        for triangle in constrained_delaunay_triangles(piece).geoms:
            xy = list(triangle.exterior.coords)[:-1]
            if not triangle.exterior.is_ccw:
                xy.reverse()
            surface_id = f"{footprint.building_id}:roof:{len(surfaces)}"
            surfaces.append(Surface(surface_id, "roof", tuple(vertex((u,v,height((u,v)))) for u,v in xy)))
    return Shell(footprint.building_id, tuple(points), tuple(surfaces), ())


def triangulate_roof(shell):
    """Triangulate each roof facet in XY, the footprint coverage domain."""
    result=[]
    for face in shell.surfaces:
        if face.role!="roof" or len(face.vertices)==3:
            result.append(face)
            continue
        positions={shell.vertices[i][:2]:i for i in face.vertices}
        polygon=Polygon(list(positions))
        if len(positions)!=len(face.vertices) or not polygon.is_valid:
            raise ValueError(f"Invalid roof ring {face.id}")
        for triangle in constrained_delaunay_triangles(polygon).geoms:
            xy=list(triangle.exterior.coords)[:-1]
            if not triangle.exterior.is_ccw:
                xy.reverse()
            result.append(Surface(face.id+":"+str(len(result)), "roof", tuple(positions[p] for p in xy)))
    return replace(shell,surfaces=tuple(result))


def roof_accessories(footprint, shell, archetype, roof, eave, observed):
    if observed:
        return []
    poly = footprint.polygon()
    ring = footprint.exterior
    a,b = max(zip(ring,ring[1:]+ring[:1]), key=lambda edge:math.dist(*edge))
    length = math.dist(a,b)
    tx,ty = (b[0]-a[0])/length,(b[1]-a[1])/length
    p = poly.representative_point()
    modifiers = {
        "chimney": (.50, .60, .86, 1),
        "dormer": (1.35, 1.30, 1.25, 1),
        "core": (3.0, 2.2, 1.30, 1),
        "equipment": (1.8, 1.1, .65, 3),
        "skylight": (3.2, 1.25, .33, 2),
    }
    result = []
    for j,kind in enumerate(archetype.modules):
        if kind=="dormer" and archetype.use=="house":continue # roof-space shell replacement, never opaque roof box
        if kind not in modifiers:
            continue
        pitched = kind in ("chimney","dormer")
        if pitched == (roof == "flat"):
            continue
        w,d,h,count = modifiers[kind]
        for i in range(count):
            offset = (i-(count-1)/2)*(w+.8)
            shift = 1.2 if kind=="dormer" else 0.
            x,y = p.x+tx*offset+ty*shift,p.y+ty*offset-tx*shift
            corners = [(x+tx*u-ty*v,y+ty*u+tx*v) for u,v in
                       ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
            if not poly.buffer(-.18).covers(Polygon(corners)):
                continue
            z = eave-.04
            high = eave+h
            if pitched:
                roof_heights = []
                for face in shell.surfaces:
                    if face.role != "roof":
                        continue
                    pts = [shell.vertices[i] for i in face.vertices]
                    if not Polygon([pt[:2] for pt in pts]).buffer(1e-6).covers(Point(x,y)):
                        continue
                    a,b,c = pts[:3]
                    ux,uy,uz = (v-u for u,v in zip(a,b))
                    vx,vy,vz = (v-u for u,v in zip(a,c))
                    nz=ux*vy-uy*vx
                    if abs(nz)>1e-9:
                        roof_heights.append(a[2]-((uy*vz-uz*vy)*(x-a[0])+(uz*vx-ux*vz)*(y-a[1]))/nz)
                if not roof_heights:
                    continue
                local_height=max(roof_heights)
                z = max(eave-.06,local_height-.65)
                high = local_height+h*(.62 if kind=="dormer" else 1.)
            result.append(dict(id=f"{footprint.building_id}:{kind}:{j}:{i}", kind=kind,
                               corners=corners, z=z, Z=high, secondary=kind!="dormer",
                               material="glass_proxy" if kind=="skylight" else "concrete"))
    return result


def eaves(footprint, layout, archetype, shell, roof, eave, obstacles):
    kind=next((m for m in archetype.modules if m in ("eave","deep_eave")),None)
    if roof=="flat" or kind is None:
        return []
    depth=.85 if kind=="deep_eave" else .46
    poly=footprint.polygon()
    wall_heights={}
    for facet in shell.surfaces:
        if facet.role=="roof":
            for i in facet.vertices:
                x,y,z=shell.vertices[i]
                key=(round(x,6),round(y,6))
                wall_heights[key]=max(wall_heights.get(key,z),z)
    outside=[fc for fc in layout.facades if not fc.courtyard]
    eligible=[]
    for fc in outside:
        za=wall_heights.get(tuple(round(i,6) for i in fc.start),eave)
        zb=wall_heights.get(tuple(round(i,6) for i in fc.end),eave)
        # On gables, the verge changes height at a ridge crossing. The
        # eaves stay at the common low boundary along the sloping panels.
        if roof in ("gable","mansard") and max(za,zb)>eave+.08:
            continue
        if not fc.party and fc.length>.35:
            eligible.append((fc,za,zb))
    faces={f.id for f,_,_ in eligible}

    def join(a,b):
        dot=sum(u*v for u,v in zip(a,b))
        if dot < -.45:
            return a
        return tuple((u+v)/(1+dot) for u,v in zip(a,b))

    modules=[]
    for fc,za,zb in eligible:
        i=int(fc.id.rsplit(":",1)[1])
        previous,next_=outside[i-1],outside[(i+1)%len(outside)]
        na=join(fc.outward,previous.outward) if previous.id in faces else fc.outward
        nb=join(fc.outward,next_.outward) if next_.id in faces else fc.outward
        x,y=fc.start
        u,v=fc.end
        corners=[(x,y),(u,v),(u+depth*nb[0],v+depth*nb[1]),(x+depth*na[0],y+depth*na[1])]
        apron=Polygon(corners)
        if not apron.is_valid or apron.intersection(poly).area>1e-6 or any(apron.intersection(g).area>1e-6 for g in obstacles):
            continue
        modules.append(dict(id=fc.id+":"+kind,kind=kind,corners=corners,z=eave-.09,Z=eave,
                            rim=[za,zb,zb-.11,za-.11],material="roof",secondary=False))
    return modules


def house_roof_trim(footprint,shell,aprons,roof,top):
    """Metric ridge/hip and valley flashings on actual roof facets.

    No coplanar triangulation seams, no roof shape changes, no added height
    above the observed crest. Each strip lies over one adjacent triangle.
    Use existing shared concrete/trim channel, not a unique raster material.
    """
    if roof=="flat":return []
    edges={}
    for face in shell.surfaces:
        if face.role!="roof" or len(face.vertices)!=3:continue
        pts=[tuple(shell.vertices[i]) for i in face.vertices]
        for j in range(3):
            a,b,c=pts[j],pts[(j+1)%3],pts[(j+2)%3]
            key=tuple(sorted((tuple(round(x,7) for x in a),tuple(round(x,7) for x in b))))
            if key[0]!=key[1]:edges.setdefault(key,[]).append(c)
    rows=[]
    def strip(kind,corners,rim,thickness,assembly=None):
        poly=Polygon(corners)
        if not poly.is_valid or poly.area<.001:return
        if poly.exterior.is_ccw:corners=corners[::-1];rim=rim[::-1]
        rows.append(dict(id=f"{footprint.building_id}:{kind}:{len(rows)}",kind=kind,
            corners=corners,rim=rim,z=min(rim)-thickness,Z=min(rim),
            material="concrete",secondary=False,assembly=assembly))
    creases={}
    def edge_key(a,b):
        return tuple(sorted((tuple(round(x,7) for x in a),tuple(round(x,7) for x in b))))
    def edge_height(a,b,c):
        dx,dy=b[0]-a[0],b[1]-a[1]
        length=math.hypot(dx,dy)
        along=((c[0]-a[0])*dx+(c[1]-a[1])*dy)/(length*length)
        altitude=abs(dx*(c[1]-a[1])-dy*(c[0]-a[0]))/length
        return c[2]-(a[2]+along*(b[2]-a[2])),altitude
    for (a,b),thirds in sorted(edges.items()):
        if len(thirds)!=2 or math.dist(a[:2],b[:2])<.45:continue
        samples=[edge_height(a,b,c) for c in thirds]
        if min(alt for _,alt in samples)<.12:continue
        g,h=(rise/alt for rise,alt in samples)
        if max(g,h)<-.065:creases[(a,b)]=.095
        elif min(g,h)>.065:creases[(a,b)]=.075
    # A roof apron is part of the finished cover, not the GIS shell.
    # Index its two radial edges (wall junction -> outer verge/corner).
    # Only paired radial edges which continue an existing true crease may
    # extend a flashing. Never extrapolate past an omitted/party eave.
    radial={}
    cover=unary_union([Polygon([shell.vertices[i][:2] for i in f.vertices])
                       for f in shell.surfaces if f.role=="roof"]+
                      [Polygon(row["corners"]) for row in aprons if row.get("label")=="main_eave"])
    for row in aprons:
        if row.get("label")!="main_eave":continue
        p=[(*xy,z) for xy,z in zip(row["corners"],row["rim"])]
        for i,j,k,l in ((0,3,1,2),(1,2,0,3)):
            inner,outer,neighbor,outer_neighbor=p[i],p[j],p[k],p[l]
            # Quantized keys can disagree at a rounding boundary even for
            # the same physical seam. Cluster only genuinely coincident 3D
            # endpoints, with a metric tolerance much smaller than the cap.
            key=next((k for k in radial if math.dist(k[0],inner)<2e-6 and math.dist(k[1],outer)<2e-6),None)
            if key is None:key=(inner,outer)
            radial.setdefault(key,[]).append((neighbor,outer_neighbor,p,row))
    # A bent hip at a mixed-depth miter is a piecewise planar cover.
    # Preserve the old, zero-extra-triangle straight path; queue only
    # unsupported straight extensions for a surface-conforming end patch.
    pending=[]
    shell_triangles=[tuple(shell.vertices[i] for i in f.vertices)
                     for f in shell.surfaces if f.role=="roof" and len(f.vertices)==3]
    def signed_side(a,b,p):
        return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
    def continued_end(a,b,width,thirds):
        # The quad stays in the original roof plane. A non-collinear or
        # non-planar mixed-depth junction needs segmented flashing and is
        # deliberately not extrapolated by this straight-strip path.
        for (inner,outer),pair in sorted(radial.items()):
            if math.dist(a,inner)>2e-6 or len(pair)!=2:continue
            if math.dist(inner[:2],outer[:2])<.025:continue
            L=math.dist(a[:2],b[:2])
            if abs(signed_side(a,b,outer))/L>2e-5:continue
            if sum((outer[i]-a[i])*(b[i]-a[i]) for i in range(2))>=0:continue
            t=sum((outer[i]-a[i])*(b[i]-a[i]) for i in range(2))/(L*L)
            if abs(outer[2]-(a[2]+t*(b[2]-a[2])))>2e-5:continue
            results={}
            for c in thirds:
                side=signed_side(a,b,c)
                matches=[x for x in pair if side*signed_side(a,b,x[0])>0]
                if len(matches)!=1:break
                neighbor,far,points,_=matches[0]
                # Check that the entire apron quad belongs to this slope.
                dx,dy,dz=(b[i]-a[i] for i in range(3))
                ex,ey,ez=(c[i]-a[i] for i in range(3))
                nx,ny,nz=dy*ez-dz*ey,dz*ex-dx*ez,dx*ey-dy*ex
                if abs(nz)<1e-10:break
                if any(abs(nx*(p[0]-a[0])+ny*(p[1]-a[1])+nz*(p[2]-a[2]))/abs(nz)>2e-5 for p in points):break
                span=abs(signed_side(a,b,far))/L
                if span<.001:break
                fraction=min(.20,width/span)
                offset=tuple(x+fraction*(y-x) for x,y in zip(outer,far))
                results[c]=(outer,offset)
            if len(results)==2:return results
        return {}
    def fraction(a,b,c):
        width=creases.get(edge_key(a,b))
        if width is None:return None
        _,alt=edge_height(a,b,c)
        return min(.20,width/max(alt,.001))
    def blend(a,b,c,u,v):
        return tuple((1-u-v)*x+u*y+v*z for x,y,z in zip(a,b,c))
    for (a,b),width in sorted(creases.items()):
        length=math.dist(a[:2],b[:2])
        trim=min(.035/length,.12)
        group=f"{footprint.building_id}:flashing:{len(rows)}"
        thirds=edges[(a,b)]
        left_joint=any(fraction(a,c,b) is not None for c in thirds)
        right_joint=any(fraction(b,c,a) is not None for c in thirds)
        # Both halves must share IDENTICAL centerline endpoints even if only
        # one of the adjacent triangles has another crease at the junction.
        # Near-collinear unequal edges are numerically unstable in polygon unions.
        ltrim=0. if left_joint else trim
        rtrim=0. if right_joint else trim
        start=continued_end(a,b,width,thirds) if not left_joint else {}
        end=continued_end(b,a,width,thirds) if not right_joint else {}
        candidates=[]
        for c in thirds:
            t=fraction(a,b,c)
            # Miter in each triangular facet using barycentric distances.
            # Adjacent crease strips meet on the same segment from the
            # shared corner to their common offset-line intersection.
            left=fraction(a,c,b);right=fraction(b,c,a)
            p=blend(a,b,c,ltrim,0.)
            q=blend(b,a,c,rtrim,0.)
            P=blend(a,b,c,left if left is not None else ltrim*(1-t),t)
            Q=blend(b,a,c,right if right is not None else rtrim*(1-t),t)
            base=[p,q,Q,P]
            if c in start:p,P=start[c]
            if c in end:q,Q=end[c]
            candidates.append((base,[p,q,Q,P]))
        # Never retain a one-sided extension or a strip which leaves the
        # actual finished cover. Check both halves before emitting geometry.
        extend=bool(start or end) and all(Polygon([v[:2] for v in pts]).is_valid and
                    cover.buffer(2e-6).covers(Polygon([v[:2] for v in pts]))
                    for _,pts in candidates)
        for a0,b0,joint_ok,continuation,i,j in ((a,b,left_joint,start,0,3),(b,a,right_joint,end,1,2)):
            if not joint_ok and not (extend and continuation):
                ends=[(c,(pts if extend else base)[i],(pts if extend else base)[j])
                      for c,(base,pts) in zip(thirds,candidates)]
                pending.append((a0,b0,width,group,ends))
        for base,pts in candidates:
            pts=pts if extend else base
            count=len(rows)
            strip("flashing",[v[:2] for v in pts],
                  [min(top,v[2]+.025) for v in pts],.035,group)
            if extend and len(rows)>count and pts!=base:
                fallback_rim=[min(top,v[2]+.025) for v in base]
                fallback_corners=[v[:2] for v in base]
                if Polygon(fallback_corners).exterior.is_ccw:
                    fallback_corners.reverse();fallback_rim.reverse()
                rows[-1]["eave_fallback"]=dict(corners=fallback_corners,rim=fallback_rim,
                    z=min(fallback_rim)-.035,Z=min(fallback_rim))
                rows[-1]["requires_eaves"]=footprint.building_id+":main_eaves"
    # Fit a short segmented cap to the ACTUAL apron triangles, including
    # warped miters. Keep both cap halves in a single optional assembly.
    # Explicitly share the chosen top triangulation with the Blender cook.
    def apron_split(row):
        p=[(*xy,z) for xy,z in zip(row["corners"],row["rim"])]
        area=Polygon(row["corners"]).area
        choices=[row["top_split"]] if row.get("top_split") else [((0,1,2),(0,2,3)),((0,1,3),(1,2,3))]
        for indices in choices:
            tri=[tuple(p[i] for i in idx) for idx in indices]
            regions=[Polygon([v[:2] for v in t]) for t in tri]
            if min(t.area for t in regions)>1e-7 and abs(sum(t.area for t in regions)-area)<1e-7:
                return indices,tri
        return None,None
    def polygons(geom):
        if geom.geom_type=="Polygon":
            if not geom.is_empty:yield geom
        elif hasattr(geom,"geoms"):
            for g in geom.geoms:yield from polygons(g)
    def height_on(tri,xy):
        a,b,c=tri
        dx,dy,dz=(b[i]-a[i] for i in range(3))
        ex,ey,ez=(c[i]-a[i] for i in range(3))
        det=dx*ey-dy*ex
        u=((xy[0]-a[0])*ey-(xy[1]-a[1])*ex)/det
        v=(dx*(xy[1]-a[1])-dy*(xy[0]-a[0]))/det
        return a[2]+u*dz+v*ez
    occupied=unary_union([Polygon(m["corners"]) for m in rows if m["kind"]=="flashing"])
    for a,b,width,base_group,ends in pending:
        for (inner,outer),pair in sorted(radial.items()):
            if len(pair)!=2 or math.dist(inner,a)>2e-6:continue
            ray=tuple(outer[i]-a[i] for i in range(2))
            axis=tuple(a[i]-b[i] for i in range(2))
            length=math.hypot(*ray);L=math.hypot(*axis)
            if length<.025 or sum(x*y for x,y in zip(ray,axis))<.70*length*L:continue
            anchor=tuple(a[i]-.10*axis[i]/L for i in range(2))
            center=LineString([anchor,a[:2],outer[:2]])
            splits=[];bands=[]
            # Continue each half from its EXISTING terminal cross-section,
            # not a fresh buffered polyline. Avoid tiny overlap slivers and
            # preserve the inner cap width through the bent joint.
            for c,p,P in ends:
                matches=[x for x in pair if signed_side(a,b,c)*signed_side(a,b,x[0])>0]
                if len(matches)!=1:break
                neighbor,far,_,row=matches[0]
                span=abs(signed_side(a,b,neighbor))/L
                outer_span=abs(signed_side(a,outer,far))/length
                if min(span,outer_span)<.001:break
                t=min(.20,width/span);u=min(.20,width/outer_span)
                I=tuple(x+t*(y-x) for x,y in zip(a,neighbor))
                O=tuple(x+u*(y-x) for x,y in zip(outer,far))
                joint=Polygon([v[:2] for v in (p,a,I,P)])
                apron=Polygon([v[:2] for v in (a,outer,O,I)])
                if not joint.is_valid or not apron.is_valid:break
                indices,tri=apron_split(row)
                if indices is None:break
                splits.append((row,indices))
                bands.extend(((joint,shell_triangles),(apron,tri)))
            if len(splits)!=2 or splits[0][0] is splits[1][0]:continue
            pieces=[]
            for band,support in bands:
                if band.area<1e-8:continue
                band=band.difference(occupied)
                for tri in support:
                    region=Polygon([v[:2] for v in tri])
                    if region.area<1e-8 or not region.intersects(band):continue
                    for piece in polygons(region.intersection(band)):
                        if piece.area<1e-6:continue
                        corners=list(piece.exterior.coords)[:-1]
                        if not piece.interiors and len(corners) in (3,4) and piece.convex_hull.area-piece.area<1e-9:
                            cells=[piece]
                        else:
                            cells=constrained_delaunay_triangles(piece).geoms
                        for cell in cells:
                            if cell.area<1e-6:continue
                            xy=list(cell.exterior.coords)[:-1]
                            if min(math.dist(p,q) for p,q in zip(xy,xy[1:]+xy[:1]))<1e-5:continue
                            if cell.exterior.is_ccw:xy.reverse()
                            rim=[min(top,height_on(tri,p)+.025) for p in xy]
                            pieces.append((xy,rim))
            if not pieces:continue
            combined=unary_union([Polygon(xy) for xy,_ in pieces])
            if sum(Polygon(xy).area for xy,_ in pieces)-combined.area>1e-6:continue
            if combined.intersection(occupied).area>1e-6:continue
            if center.difference(unary_union([occupied,combined]).buffer(2e-5)).length>1e-4:continue
            if not cover.buffer(2e-6).covers(combined):continue
            # Do not let a microscopic corner consume the whole house
            # triangle budget; retain the conservative shell-only cap.
            if sum(4*len(xy)-4 for xy,_ in pieces)>96:continue
            for row,indices in splits:row["top_split"]=indices
            group=f"{footprint.building_id}:zz_flashing_end:{len(rows)}"
            for xy,rim in pieces:
                rows.append(dict(id=f"{footprint.building_id}:flashing:{len(rows)}",kind="flashing",
                    corners=xy,rim=rim,z=min(rim)-.035,Z=min(rim),material="concrete",
                    secondary=False,assembly=group,segmented_end=True,
                    requires_assemblies=[base_group,pair[0][3]["assembly"],pair[1][3]["assembly"]]))
            occupied=unary_union([occupied,combined])
            break
    # Eave gutters run only along the low horizontal edges of valid aprons.
    # Their whole footprint remains inside the previously cleared overhang.
    for row in aprons:
        if row.get("label")!="main_eave":continue
        a,b,c,d=row["corners"];h=row["rim"]
        if abs(h[2]-h[3])>.04 or math.dist(c,d)<.45:continue
        def toward(p,q):
            t=min(.30,.12/max(.12,math.dist(p,q)))
            return tuple(x+t*(y-x) for x,y in zip(p,q))
        strip("gutter_side",[d,c,toward(c,b),toward(d,a)],
              [h[3]-.075,h[2]-.075,h[2]-.075,h[3]-.075],.125)
    return rows


def connect_house_downpipes(footprint,layout,modules,aprons,obstacles):
    """Retain a vertical pipe only when there is a real low horizontal
    gutter above it. Bridge the overhang with an atomic short connector.
    A gable verge is not a gutter; never hang a disconnected black strip.
    """
    faces={fc.id:fc for fc in layout.facades}
    result=[m for m in modules if m["kind"]!="downpipe"]
    poly=footprint.polygon()
    for m in modules:
        if m["kind"]!="downpipe":continue
        fc=faces[m["facade"]];u=(m["u"]+m["U"])*.5
        a=fc.start;t=((fc.end[0]-a[0])/fc.length,(fc.end[1]-a[1])/fc.length)
        def local(p):
            x,y=p[0]-a[0],p[1]-a[1]
            return x*t[0]+y*t[1],x*fc.outward[0]+y*fc.outward[1]
        for ap in aprons:
            if ap["facade"]!=fc.id or abs(ap["rim"][2]-ap["rim"][3])>.04:continue
            i,j=local(ap["corners"][0]),local(ap["corners"][1])
            if not min(i[0],j[0])+.05<=u<=max(i[0],j[0])-.05:continue
            c,d=local(ap["corners"][2]),local(ap["corners"][3])
            if abs(c[0]-d[0])<.1:continue
            k=(u-d[0])/(c[0]-d[0])
            if not 0<=k<=1:continue
            depth=d[1]+(c[1]-d[1])*k
            height=ap["rim"][3]+(ap["rim"][2]-ap["rim"][3])*k
            if depth<m["d1"]+.055 or height<m["z"]+.35:continue
            u0,U=m["u"],m["U"]
            q=Polygon([fc.point(x,0,-y)[:2] for x,y in ((u0,m["d0"]),(U,m["d0"]),(U,depth-.025),(u0,depth-.025))])
            if q.intersection(poly).area>1e-6 or any(q.intersection(o).area>1e-6 for o in obstacles):continue
            group=m["id"]+":drain"
            result.append(dict(m,Z=height-.135,assembly=group))
            result.append(dict(m,id=m["id"]+":connector",kind="gutter_connector",
                               z=height-.19,Z=height-.095,d1=depth-.025,assembly=group))
            break
    return result


def balcony_access(layout,modules):
    apertures={}
    for module in modules:
        if module.get("guard") and module["kind"]!="stair_guard":
            apertures.setdefault(module["facade"],[]).append(module)
    faces=[]
    for facade in layout.facades:
        accesses=set()
        for module in apertures.get(facade.id,()):
            floor=min(range(len(layout.floor_levels)),
                      key=lambda i:abs(layout.floor_levels[i]-module["z"]))
            choices=[o for o in facade.openings if o.role=="window" and o.floor==floor
                     and module["u"]+.07<o.u and o.u+o.width<module["U"]-.07]
            if choices:
                mid=(module["u"]+module["U"])/2
                accesses.add(min(choices,key=lambda o:abs(o.u+o.width/2-mid)).id)
        openings=[]
        for o in facade.openings:
            if o.id in accesses and layout.floor_levels[o.floor+1]-layout.floor_levels[o.floor]>1.9:
                z=layout.floor_levels[o.floor]+.17
                o=replace(o,role="balcony_door",z=z,height=min(2.13,layout.floor_levels[o.floor+1]-z-.09))
            openings.append(o)
        faces.append(replace(facade,openings=tuple(openings)))
    return replace(layout,facades=tuple(faces))


def allocate_modules(modules, shell, budget):
    """Keep whole modules, then derive balcony apertures from retained decks."""
    used = sum(len(surface.vertices)-2 for surface in shell.surfaces)
    if used > budget:
        raise ValueError(f"Shell alone uses {used} triangles, budget {budget}")
    def cost(module):
        kind = module["kind"]
        if kind=="stair_guard":return 4
        if kind=="terrace_guard":return 2
        if kind=="flashing" and len(module.get("corners",()))==3:return 8
        return 12*module.get("steps",1)+(6 if module.get("guard") else 0)+(4 if kind=="dormer" else 0)

    ordered = sorted(modules,key=lambda row:row["secondary"])
    if used+sum(map(cost,ordered))<=budget:
        return [dict(module,tris=cost(module)) for module in ordered],[]
    groups={}
    assemblies={}
    primary,secondary=[],[]
    for module in ordered:
        if module.get("assembly"):
            assemblies.setdefault(module["assembly"],[]).append(module)
        elif module["kind"]=="stagger":
            key=(module["facade"],round(module["u"],5),round(module["U"],5))
            groups.setdefault(key,[]).append(module)
        elif module["secondary"]:
            secondary.append([module])
        else:
            primary.append([module])
    # An undersized budget drops complete vertical balcony sequences. This
    # avoids crowding every balcony into the lowest levels of the first wall.
    repeats=[groups[key] for key in sorted(groups,key=lambda key:stable(*key,"deck-stack"))]
    included,omitted=[],[]
    # Whole roofs/porches/landings are kept or omitted together. The
    # roof edge and safe access outrank decorative sill/lintel modules.
    atomic=[assemblies[key] for key in sorted(assemblies,key=lambda k:("main_eaves" not in k,k))]
    retained=set()
    for group in atomic+primary+repeats+secondary:
        total=sum(map(cost,group))
        dependencies={a for m in group for a in m.get("requires_assemblies",())}
        if dependencies<=retained and used+total <= budget:
            included.extend(dict(module,tris=cost(module)) for module in group)
            used+=total
            retained.update(m.get("assembly") for m in group)
        else:
            omitted.extend(module["id"] for module in group)
    # A reduced LOD may reject the complete apron assembly. In that case
    # retain the original shell-only cap rather than a floating extension.
    retained={m.get("assembly") for m in included}
    included=[dict(m,**m["eave_fallback"]) if m.get("requires_eaves") and
              m["requires_eaves"] not in retained else m for m in included]
    return included,omitted


def export_adler(spec, skeleton_roof_shell):
    f = Footprint(spec["building_id"], spec["footprint"]["exterior"], spec["footprint"].get("holes", ()))
    lane = load_lane(spec)
    archetype = adler.BY_ID[spec["archetype"]] if lane is None else lane.resolve(spec, f)
    floors, eave, top = spec["floors"], spec["eave_m"], spec["top_m"]
    if lane is not None:
        if not isinstance(archetype, adler.AdlerArchetype):
            raise ValueError("Lane must return canonical AdlerArchetype")
        if archetype.use != spec["use"] or archetype.id != spec["archetype"] or not archetype.levels[0] <= floors <= archetype.levels[1]:
            raise ValueError("Lane archetype inconsistent with declared case")
    roof = spec["roof"]
    party = tuple(tuple(edge) for edge in spec.get("party_edges", ()))
    if lane is None:
        layout, front, overrides = adler.plan(f, archetype, floors, eave, party, spec["seed"])
    else:
        layout, front, overrides = lane.plan(spec, f, archetype, party)
        if layout.footprint_digest != f.digest() or len(layout.floor_levels) != floors+1 or not math.isclose(layout.floor_levels[-1],eave,rel_tol=0.,abs_tol=1e-6):
            raise ValueError("Lane layout violates footprint/floor contract")
        if any(fc.openings for fc in layout.facades if fc.party):
            raise ValueError("Lane layout opens party walls")
    if roof in ("gable", "shed", "mansard"):
        shell = profile_roof(f,eave,top-eave,roof)
        actual, algorithm, fallback = roof, "clipped_roof_planes", None
    else:
        mass = massing.build_massing(f,eave,roof,top-eave)
        shell, actual, algorithm, fallback = mass.shell, mass.actual_roof, "analytical_massing", mass.fallback_reason
        if actual != roof and roof == "hip":
            sk_shell, reason = skeleton_roof_shell(f,eave,top-eave)
            if sk_shell is not None:
                shell, actual, algorithm, fallback = sk_shell, roof, reason, None
            else:
                fallback = reason
    if actual != roof and spec["observed_roof"]:
        raise ValueError(f"Cannot reproduce observed roof {roof}: {fallback}")
    shell = triangulate_roof(shell)
    obstacles = [Polygon(row["exterior"],row.get("holes", ())) for row in spec.get("obstacles", ())]
    step_mass=None
    dormer=None
    composition=None
    annex=None
    identity=None
    history=None
    if archetype.use=="house":
        from pcg.house_design import regional_identity,evolution
        identity=regional_identity(f.building_id,archetype,spec["seed"])
        history=evolution(f.building_id,archetype,spec["seed"],identity,spec["geo"]["observations_osm"])
        from stage35.house_massing import appearance
        observed_cover=appearance(spec)
        compatible_cover=not spec["geo"]["observations_osm"].get("roof:material") or (observed_cover and observed_cover.get("cover") in {"profiled_metal","standing_seam","fiber_cement"})
        if actual=="hip" and compatible_cover and not spec["geo"]["observations_osm"].get("building:part"):
            from stage35.house_massing import annex_house
            result=annex_house(f,archetype,floors,eave,top,party,spec["seed"],obstacles,history)
            if result is not None:
                shell,layout,front,overrides,artifacts,roof_edge_omitted,annex=result
                algorithm="inferred_occupied_annex"
    if archetype.use=="house" and actual=="flat" and not spec["geo"]["observations_osm"].get("building:part"):
        from stage35.house_massing import stepped
        step=stepped(f,archetype,floors,eave,party,spec["seed"],obstacles)
        if step is not None:
            shell,layout,front,overrides,artifacts,roof_edge_omitted,step_mass=step
            algorithm="inferred_setback_shell"
    if step_mass is None and annex is None:
        artifacts = (adler.attachments(f,layout,front,archetype,spec["seed"],actual,eave,
                                  spec["observed_height"],obstacles) if lane is None else
                     list(lane.attachments(spec,f,layout,front,archetype,actual,obstacles)))
        roof_edge_omitted=[]
        if archetype.use=="house":
            from pcg.house_design import roof_aprons
            from stage35.house_massing import attic_glazing, roof_dormer, cross_gable
            shell,composition=cross_gable(f,layout,shell,actual,eave,top,dict(spec,evolution=history),overrides)
            if composition:algorithm="inferred_transverse_gable"
            aprons,roof_edge_omitted=roof_aprons(f,layout,shell,archetype,actual,obstacles)
            artifacts = connect_house_downpipes(f,layout,artifacts,aprons,obstacles)
            artifacts += aprons
            artifacts += house_roof_trim(f,shell,aprons,actual,top)
            layout,attic_modules=attic_glazing(f,layout,shell,actual,eave,top,spec,overrides)
            artifacts += attic_modules
            if not composition and (history["roof_form"]!="plain"):
                shell,layout,overrides,dormer=roof_dormer(f,layout,shell,actual,eave,top,spec,overrides)
        elif lane is None or not callable(getattr(lane,"roof_modules",None)):
            artifacts += eaves(f,layout,archetype,shell,actual,eave,obstacles)
        accessories=(list(lane.roof_modules(spec,f,layout,archetype,shell,actual,obstacles))
                     if lane is not None and callable(getattr(lane,"roof_modules",None)) else
                     roof_accessories(f,shell,archetype,actual,eave,spec["observed_height"]))
        if dormer or composition:
            patch=Polygon((dormer or composition)["corners"])
            accessories=[m for m in accessories if not patch.buffer(.20).intersects(Polygon(m["corners"]))]
        artifacts += accessories
    budget = adler.NEAR_CAP[archetype.use] if lane is None else LANES[spec["archetype_lane"]][2]
    lite_budget = max(120,budget//3)
    artifacts,omitted = allocate_modules(artifacts,shell,budget)
    omitted += roof_edge_omitted
    lite_candidates=[dict(module,steps=5) if module.get("steps",0)>5 and archetype.use!="house" else module
                     for module in artifacts if not module["secondary"]]
    lite_modules,lite_omitted = allocate_modules(lite_candidates,shell,lite_budget)
    lite_omitted += [module["id"] for module in artifacts if module["secondary"]]
    far_layout = balcony_access(layout,[])
    lite_layout = balcony_access(layout,lite_modules)
    layout = balcony_access(layout,artifacts)
    def facade_records(facades):
        return [dict(asdict(facade),profile=asdict(overrides[facade.id])) if facade.id in overrides
                else asdict(facade) for facade in facades]

    from stage35.house_massing import appearance
    roof_appearance=appearance(spec) if archetype.use=="house" else None
    if annex and roof_appearance and roof_appearance["cover_source"]!="OSM":
        slope=math.degrees(math.atan2(annex["roof_rise_m"],annex["depth_m"]))
        if annex.get("occupied_bay"):
            slope=min(slope,math.degrees(math.atan2(.16,annex["occupied_bay"]["projection_m"])))
        if roof_appearance["cover"]=="clay_tile" or (roof_appearance["cover"]=="fiber_cement" and slope<10.):
            roof_appearance=dict(roof_appearance,cover="profiled_metal",cover_source="inferred_low_slope_compatible_prior")
    if step_mass:
        for tier_modules in (artifacts,lite_modules):
            if not any(m["kind"]=="terrace_guard" for m in tier_modules):
                raise ValueError("setback terrace lost mandatory perimeter guard")
    return {
        **spec, "evolution":history,"regional_identity":identity,"annex_mass":annex,"step_mass":step_mass,"dormer":dormer,"house_composition":composition,"roof_appearance":roof_appearance,"rule": archetype.id, "variant": 0, "roof_requested": roof,
        "roof_actual": actual, "roof_algorithm": algorithm, "fallback_reason": fallback,
        "shell": {"vertices": shell.vertices,
                  "surfaces": [{"id":s.id,"role":s.role,"verts":s.vertices} for s in shell.surfaces]},
        "facades":facade_records(layout.facades),
        "lite_facades":facade_records(lite_layout.facades),
        "far_facades":facade_records(far_layout.facades),
        "profile": asdict(layout.profile), "floor_levels":layout.floor_levels, "modules":artifacts,
        "lite_modules":lite_modules, "omitted_near":omitted, "omitted_lite":omitted+lite_omitted,
        "projections": [], "entries": [], "roof_cores": [], "balconies": [], "parapet": None,
        "budget":budget, "lite_budget":lite_budget,
    }
