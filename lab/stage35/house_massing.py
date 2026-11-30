"""Footprint-preserving residential massing: inhabited setbacks and attic glazing.

A step is a real change in occupied cross section, not a facade ornament.
The GIS footprint is the ground shell, roof projections partition that footprint,
and upper floor indices remain in the original global semantic coordinates.
"""
from dataclasses import replace
import math
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, Point, LineString
from pcg import adler, house_design, massing
from pcg.footprint import Footprint
from pcg.geometry import Shell, Surface
from pcg.archetypes import stable

def stepped(f, archetype, floors, eave, party, seed, obstacles):
    if archetype.id not in {"terrace_house","cantilever_villa"} or floors<2:
        return None
    poly=f.polygon()
    if poly.interiors:
        return None
    front=adler._front_edge(f,party,None)
    if front is None:return None
    a,b=f.exterior[front[1]],f.exterior[(front[1]+1)%len(f.exterior)]
    L=math.dist(a,b);t=((b[0]-a[0])/L,(b[1]-a[1])/L);n=(-t[1],t[0])
    def coord(u,d):return (a[0]+u*t[0]+d*n[0],a[1]+u*t[1]+d*n[1])
    reach=max(30.,poly.length*2)
    # A continuous usable perimeter with an enlarged public terrace. Keep
    # the complete measured ground footprint, never expand the GIS shell.
    upper=None
    for inset,depth in ((.95,2.0),(.85,1.65),(.75,1.35)):
        q=poly.buffer(-inset,join_style=2).intersection(Polygon([coord(-reach,depth),coord(reach,depth),coord(reach,reach),coord(-reach,reach)]))
        if q.geom_type=="Polygon" and not q.interiors and q.is_valid and q.area>=max(24.,poly.area*.42) and q.area<=poly.area*.82 and q.minimum_clearance>.08:
            upper=q;break
    if upper is None:return None
    # A second occupied upper-storey wing projects into the existing
    # terrace envelope, not outside the GIS footprint. Keep a usable
    # terrace and a continuous core. Never turn a party wall into a bay.
    wing=None
    if archetype.id=="terrace_house" and not party:
        candidates=[]
        ring=list(upper.exterior.coords)
        if not upper.exterior.is_ccw:ring=ring[::-1]
        for p,q in zip(ring,ring[1:]):
            length=math.dist(p,q)
            if length<5.4:continue
            tx,ty=(q[0]-p[0])/length,(q[1]-p[1])/length
            if tx*t[0]+ty*t[1]<.90:continue
            ox,oy=ty,-tx
            def pos(h,d):return (p[0]+h*tx+d*ox,p[1]+h*ty+d*oy)
            for w in (3.4,2.8):
                for dep in (1.25,1.0,.8):
                    for left in (.60,length-w-.60):
                        if left<.45 or length-left-w<.45:continue
                        patch=Polygon([pos(left,-.05),pos(left+w,-.05),pos(left+w,dep),pos(left,dep)])
                        if not poly.buffer(-.48).covers(patch):continue
                        # precision-safe merge: overlap instead of edge touch.
                        combined=upper.union(patch)
                        if combined.geom_type!="Polygon" or combined.interiors or not combined.is_valid:continue
                        extra=combined.difference(upper)
                        if extra.geom_type!="Polygon" or extra.area<2.1 or combined.area>poly.area*.815 or combined.minimum_clearance<.035:continue
                        candidates.append((extra.area,combined,extra,dep,w))
        if candidates:
            _,combined,extra,dep,w=max(candidates,key=lambda row:row[0])
            upper=combined
            wing=dict(source="inferred_occupied_upper_wing",area_m2=extra.area,
                      width_m=w,projection_m=dep,ring=list(extra.exterior.coords)[:-1])
    u=Footprint(f.building_id+":upper",list(upper.exterior.coords)[:-1])
    pitch=eave/floors;lower_count=floors-1;z=pitch*lower_count
    low,front,lo_profiles=adler.plan(f,archetype,lower_count,z,party,seed)
    # Retain the full GIS footprint as a continuous foundation/podium. On
    # eligible modern villas recess a non-public ground wall beneath the
    # occupied upper volume, rather than merely extending its roof eaves.
    # This is an inferred design, not an observed ground-floor wall trace.
    podium=low
    lower=f
    recess=None
    if archetype.id=="cantilever_villa" and not party:
        candidates=[]
        for i,(p,q) in enumerate(zip(f.exterior,f.exterior[1:]+f.exterior[:1])):
            if (0,i)==front:continue
            length=math.dist(p,q)
            if length<3.6:continue
            tx,ty=(q[0]-p[0])/length,(q[1]-p[1])/length
            nx,ny=-ty,tx
            def pos(u,v):return (p[0]+u*tx+v*nx,p[1]+u*ty+v*ny)
            for dep in (2.05,1.8,1.55):
                half=Polygon([pos(-reach,dep),pos(reach,dep),pos(reach,reach),pos(-reach,reach)])
                cut=poly.intersection(half)
                if cut.geom_type!="Polygon" or cut.interiors or cut.area<poly.area*.68 or cut.minimum_clearance<.07:continue
                over=upper.difference(cut)
                if over.area<2.1 or over.area>upper.area*.25:continue
                # Preserve the front entrance facade and a usable lower core.
                if LineString([a,b]).intersection(cut.buffer(1e-6)).length<L*.72:continue
                candidates.append((over.area,-dep,-i,cut,dep,over.area))
        if candidates:
            _,_,_,cut,dep,over_area=max(candidates,key=lambda row:row[:3])
            lower=Footprint(f.building_id+":lower",list(cut.exterior.coords)[:-1])
            lf=max(range(len(lower.exterior)),key=lambda i: (
                (lower.exterior[(i+1)%len(lower.exterior)][0]-lower.exterior[i][0])*t[0]+
                (lower.exterior[(i+1)%len(lower.exterior)][1]-lower.exterior[i][1])*t[1]))
            low,front,lo_profiles=house_design.plan(lower,archetype,lower_count,z,(),seed,(0,lf))
            low=replace(low,facades=tuple(replace(fc,openings=tuple(
                replace(o,z=max(.23,o.z),height=min(o.height,z-max(.23,o.z)-.10)) if o.floor==0 and o.role=="door" else o
                for o in fc.openings)) for fc in low.facades))
            recess=dict(lower_ring=lower.exterior,lower_area_m2=cut.area,
                occupied_cantilever_area_m2=over_area,recess_depth_m=dep,podium_height_m=.18)
    # Upper public facade faces the terrace; choose actual parallel normal.
    up_front=max(range(len(u.exterior)),key=lambda i: (
        (u.exterior[(i+1)%len(u.exterior)][0]-u.exterior[i][0])*t[0]+
        (u.exterior[(i+1)%len(u.exterior)][1]-u.exterior[i][1])*t[1]))
    high,_,hi_profiles=house_design.plan(u,archetype,1,pitch,(),seed,(0,up_front))
    upper_faces=[]
    terrace_access=[]
    for face in high.facades:
        openings=[replace(o,floor=lower_count,z=o.z+z) for o in face.openings if o.role!="door"]
        if face.id.endswith(":facade:0:"+str(up_front)):
            door=next((o for o in face.openings if o.role=="door"),None)
            if door:
                # The semantic ABI has a separate exact rectangle for a door,
                # independent of its floor; don't invent a fake regular bay.
                o=replace(door,floor=lower_count,z=z+.17,height=min(2.18,pitch-.25))
                openings.append(o);terrace_access.append(o.id)
            elif openings:
                k=min(range(len(openings)),key=lambda j:abs(openings[j].u+openings[j].width*.5-face.length*.5))
                o=openings[k]
                openings[k]=replace(o,role="balcony_door",z=z+.17,height=min(2.18,pitch-.25))
                terrace_access.append(openings[k].id)
        upper_faces.append(replace(face,openings=tuple(openings)))
    if not terrace_access:return None
    high=replace(high,facades=tuple(upper_faces),floor_levels=tuple(z+x for x in high.floor_levels))
    podium_faces=tuple(replace(fc,openings=()) for fc in podium.facades) if recess else ()
    layout=replace(low,facades=podium_faces+low.facades+high.facades,
                   floor_levels=tuple(pitch*i for i in range(floors+1)))
    vertices=[];ids={};surfaces=[]
    def vertex(pt):
        key=tuple(round(x,9) for x in pt)
        if key not in ids:ids[key]=len(vertices);vertices.append(tuple(pt))
        return ids[key]
    def add(id,role,pts):
        surfaces.append(Surface(id,role,tuple(vertex(pt) for pt in pts)))
    def caps(p,h,role,prefix):
        for i,tri in enumerate(constrained_delaunay_triangles(p).geoms):
            xy=list(tri.exterior.coords)[:-1]
            if tri.exterior.is_ccw!=(role in {"roof","ground_pad"}):xy.reverse()
            add(prefix+":"+str(i),role,[(x,y,h) for x,y in xy])
    def walls(fp,z0,z1):
        for ri,ring in enumerate((fp.exterior,*fp.holes)):
            for j,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
                add(fp.building_id+f":wall:{ri}:{j}","wall",[(a[0],a[1],z0),(b[0],b[1],z0),(b[0],b[1],z1),(a[0],a[1],z1)])
    terrace=poly.difference(upper)
    caps(poly,0.,"base",f.building_id+":base")
    if recess:
        walls(f,0.,.18)
        walls(lower,.18,z)
        caps(poly.difference(lower.polygon()),.18,"ground_pad",f.building_id+":ground_pad")
        # A visible soffit beneath the projected storey and perimeter terrace.
        # It is downward facing and is not included in the GIS roof union.
        caps(poly.difference(lower.polygon()),z,"soffit",f.building_id+":soffit")
    else:walls(f,0.,z)
    caps(terrace,z,"roof",f.building_id+":terrace")
    walls(u,z,eave)
    caps(upper,eave,"roof",u.building_id+":roof")
    shell=Shell(f.building_id,tuple(vertices),tuple(surfaces),())
    # Lower-storey porch and trim; remove earlier fake upper galleries.
    modules=[m for m in adler.attachments(lower,low,front,archetype,seed,"flat",z,True,obstacles)
             if m["kind"] not in {"gallery","landing","parapet","stair_guard","stair"}]
    # Safety rail on the real roof perimeter. Geometry uses the common cutout
    # mask and never adds unique PBR maps. All edges share one assembly.
    for face in (podium.facades if recess else low.facades):
        if face.courtyard:continue
        modules.append(dict(id=face.id+":terrace_guard",kind="terrace_guard",facade=face.id,
            u=0.,U=face.length,z=z,Z=z+.98,d0=-.045,d1=0.,
            material="pcg_cutout_balcony",secondary=False,assembly=f.building_id+":terrace_guard"))
    if archetype.id=="cantilever_villa":
        # The upper roof is genuinely projected above the recessed facade.
        upper_shell=massing.build_massing(u,pitch,"flat").shell
        upper_shell=replace(upper_shell,vertices=tuple((x,y,h+z) for x,y,h in upper_shell.vertices))
        # Roof apron works only with local facade IDs; actual planes are global.
        aprons,omitted=house_design.roof_aprons(u,high,upper_shell,archetype,"flat",obstacles)
        modules.extend(aprons)
    else:omitted=[]
    return shell,layout,front,{**lo_profiles,**hi_profiles},modules,omitted,dict(
        source="inferred_cantilever_prior" if recess else "inferred_setback_prior",cantilever=recess,wing=wing,upper_ring=u.exterior,upper_area_m2=upper.area,
        ground_area_m2=poly.area,terrace_area_m2=terrace.area,terrace_z=z,
        terrace_access=terrace_access,lower_floors=lower_count)

def annex_house(f,archetype,floors,eave,top,party,seed,obstacles,history=None):
    """An inhabited single-storey side wing and a higher hipped main volume.
    The ground footprint is unchanged; the two roof projections partition it.
    Only convex, detached two-storey houses with a feasible shallow roof fit.
    No unobserved protrusions outside the supplied GIS outline.
    """
    from stage35.adler_plan import triangulate_roof,house_roof_trim,connect_house_downpipes
    from shapely import constrained_delaunay_triangles
    poly=f.polygon()
    if archetype.id not in {"plastered_hip","deep_eave_house"} or floors!=2 or party or f.holes:
        return None
    if poly.area<58 or poly.convex_hull.area-poly.area>1e-6 or top-eave<1.25:return None
    low,front,lo_profiles=adler.plan(f,archetype,1,eave/2,(),seed)
    z=eave/2;rise=.32
    reach=max(30.,poly.length*2)
    candidates=[]
    for i,(a,b) in enumerate(zip(f.exterior,f.exterior[1:]+f.exterior[:1])):
        if (0,i)==front:continue
        L=math.dist(a,b)
        if L<5.0:continue
        t=((b[0]-a[0])/L,(b[1]-a[1])/L);n=(-t[1],t[0])
        def pos(u,d):return (a[0]+u*t[0]+d*n[0],a[1]+u*t[1]+d*n[1])
        for dep in (2.5,2.1,1.7):
            clip=Polygon([pos(-reach,dep),pos(reach,dep),pos(reach,reach),pos(-reach,reach)])
            core=poly.intersection(clip).simplify(1e-8,preserve_topology=True)
            if core.geom_type!="Polygon" or core.interiors or core.minimum_clearance<.10:continue
            wing=poly.difference(core)
            if wing.geom_type!="Polygon" or wing.area<10 or not .13<=wing.area/poly.area<=.34:continue
            # A high side wall needs the same observed crest and a valid hip.
            try:
                upper=Footprint(f.building_id+":upper",list(core.exterior.coords)[:-1])
                mass=massing.build_massing(upper,z,"hip",top-eave)
            except ValueError:continue
            if mass.actual_roof!="hip":continue
            def height(p):return z-rise*(1-min(1.,max(0.,((p[0]-a[0])*n[0]+(p[1]-a[1])*n[1])/dep)))
            if any(o.z+o.height>min(height(fc.point(o.u,0)),height(fc.point(o.u+o.width,0)))-.06
                   for fc in low.facades for o in fc.openings):continue
            if any(wing.intersection(g).area>1e-6 for g in obstacles):continue
            candidates.append((stable(f.building_id,seed,"annex",i,dep),upper,mass.shell,wing,a,n,dep))
    if not candidates:return None
    _,upper,us,wing,a,n,dep=min(candidates,key=lambda row:row[0])
    def distance(p):return (p[0]-a[0])*n[0]+(p[1]-a[1])*n[1]
    def height(p):return z-rise*(1-min(1.,max(0.,distance(p)/dep)))
    # Conversion within the existing occupied wing, with real semantic
    # apertures. Preserve the canonical bay centers and masonry piers.
    glazed=None
    if history and history["phase"] in {"partial_renewal","facade_renewal"}:
        faces=[]
        for fc in low.facades:
            if max(abs(distance(fc.start)),abs(distance(fc.end)))>1e-5:
                faces.append(fc);continue
            windows=[o for o in fc.openings if o.role=="window"]
            if len(windows)<2:
                faces.append(fc);continue
            profile=lo_profiles[fc.id];revised=[]
            for o in fc.openings:
                if o.role!="window":revised.append(o);continue
                center=o.u+o.width*.5
                w=min(2.05,profile.spacing-.32,2*min(center,fc.length-center)-.40)
                h=min(1.95,z-rise-.42-.14)
                if w<1.20 or h<1.45 or any(q.role!="window" and center-w*.5<q.u+q.width+.12 and center+w*.5>q.u-.12 for q in fc.openings):
                    revised.append(o);continue
                revised.append(replace(o,u=center-w*.5,width=w,z=.42,height=h))
            selected=[o for o,old in zip(revised,fc.openings) if o.role=="window" and (o.width>old.width+.05 or o.height>old.height+.10)]
            if len(selected)<2:
                faces.append(fc);continue
            faces.append(replace(fc,openings=tuple(revised)))
            glazed=dict(facade=fc.id,openings=[o.id for o in selected],
                         aperture_area_m2=sum(o.width*o.height for o in selected),
                         source="inferred_enclosed_veranda_conversion")
        if glazed:low=replace(low,facades=tuple(faces))
    # Occupied upper-storey bay extending into the existing lower wing.
    # A shallow trapezoid, with its own sloped roof and two angled walls.
    # Never extend beyond the observed ground outline or change the crest.
    bay=None;bay_patch=None;core=upper.polygon()
    if history and history["phase"] in {"partial_renewal","facade_renewal"}:
        edge=LineString([(a[0]-n[1]*reach+n[0]*dep,a[1]+n[0]*reach+n[1]*dep),
                         (a[0]+n[1]*reach+n[0]*dep,a[1]-n[0]*reach+n[1]*dep)]).intersection(core.buffer(1e-8))
        if edge.geom_type=="LineString" and edge.length>=4.7:
            # Use canonical core edge exactly, rather than buffered line.
            candidates=[]
            ring=upper.exterior
            for p,q in zip(ring,ring[1:]+ring[:1]):
                if max(abs(distance(p)-dep),abs(distance(q)-dep))>1e-6:continue
                L=math.dist(p,q)
                if L<4.7:continue
                tx,ty=(q[0]-p[0])/L,(q[1]-p[1])/L
                def pos(u,d):return (p[0]+u*tx-d*n[0],p[1]+u*ty-d*n[1])
                for width in (3.4,3.0,2.7):
                    for projection in (1.15,.95,.8):
                        for center in (L*.5,L*.38,L*.62):
                            lo,hi=center-width*.5,center+width*.5
                            if lo<.5 or hi>L-.5 or projection>dep-.45:continue
                            shoulder=.42
                            patch=Polygon([pos(lo,-.05),pos(hi,-.05),pos(hi-shoulder,projection),pos(lo+shoulder,projection)])
                            combined=core.union(patch)
                            if combined.geom_type!="Polygon" or combined.interiors or combined.minimum_clearance<.035:continue
                            if not poly.buffer(-.35).covers(patch):continue
                            extra=combined.difference(core);remaining=poly.difference(combined)
                            if extra.geom_type!="Polygon" or remaining.geom_type!="Polygon" or extra.area<2.1 or remaining.area<10.:continue
                            candidates.append((extra.area,combined,extra,remaining,projection,width))
            if candidates:
                _,combined,bay_patch,wing,projection,width=max(candidates,key=lambda row:row[0])
                upper=Footprint(f.building_id+":upper",list(combined.exterior.coords)[:-1])
                bay=dict(source="inferred_occupied_canted_bay",ring=list(bay_patch.exterior.coords)[:-1],
                         area_m2=bay_patch.area,projection_m=projection,width_m=width,core_ring=list(core.exterior.coords)[:-1])
    def upper_height(p):
        return eave-.16*max(0.,min(1.,(dep-distance(p))/(bay["projection_m"] if bay else 1.)))
    high,_,hi_profiles=adler.plan(upper,archetype,1,z,(),seed)
    if bay:
        # Keep bay aperture heads below the sloping roof and ensure a
        # substantial central window on the new occupied front wall.
        faces=[];bay_faces=[]
        for fc in high.facades:
            if min(distance(fc.start),distance(fc.end))>=dep-1e-6:
                faces.append(fc);continue
            ops=[]
            for o in fc.openings:
                if o.role!="window":continue
                h=min(o.height,min(upper_height(fc.point(o.u,0)),upper_height(fc.point(o.u+o.width,0)))-z-o.z-.09)
                if h>=.30:ops.append(replace(o,height=h))
            if ops:bay_faces.append(fc.id)
            faces.append(replace(fc,openings=tuple(ops)))
        if not bay_faces:return None
        high=replace(high,facades=tuple(faces))
        bay["facades"]=bay_faces
    high=replace(high,facades=tuple(replace(fc,openings=tuple(
        replace(o,floor=1,z=o.z+z) for o in fc.openings if o.role=="window")) for fc in high.facades),
        floor_levels=(z,eave))
    layout=replace(low,facades=low.facades+high.facades,floor_levels=(0.,z,eave))
    vertices=[];ids={};surfaces=[]
    def vertex(p):
        key=tuple(round(x,8) for x in p)
        if key not in ids:ids[key]=len(vertices);vertices.append(tuple(p))
        return ids[key]
    def add(sid,role,pts):
        surfaces.append(Surface(sid,role,tuple(vertex(p) for p in pts)))
    base=massing.build_massing(f,z).shell
    for face in base.surfaces:
        if face.role=="base":
            add(face.id,"base",[base.vertices[i] for i in face.vertices])
    for fc in low.facades:
        p,q=fc.start,fc.end
        d0,d1=distance(p),distance(q)
        cuts=[]
        if (d0-dep)*(d1-dep)<-1e-10:
            k=(dep-d0)/(d1-d0)
            cuts=[tuple(x+k*(y-x) for x,y in zip(p,q))]
        pts=[(*p,0.),(*q,0.),(*q,height(q)),*[(*v,z) for v in cuts],(*p,height(p))]
        add(fc.id.replace(":facade:",":wall:"),"wall",pts)
    us=triangulate_roof(us)
    for face in us.surfaces:
        if face.role!="base" and (not bay or face.role!="wall"):
            add(face.id,face.role,[(x,y,h+z) for x,y,h in (us.vertices[i] for i in face.vertices)])
    if bay:
        for fc in high.facades:
            p,q=fc.start,fc.end
            add(fc.id.replace(":facade:",":wall:"),"wall",[(*p,z),(*q,z),(*q,upper_height(q)),(*p,upper_height(p))])
        for i,tri in enumerate(constrained_delaunay_triangles(bay_patch).geoms):
            xy=list(tri.exterior.coords)[:-1]
            if not tri.exterior.is_ccw:xy.reverse()
            add(f.building_id+":roof:occupied_bay:"+str(i),"roof",[(x,y,upper_height((x,y))) for x,y in xy])
    for i,tri in enumerate(constrained_delaunay_triangles(wing).geoms):
        xy=list(tri.exterior.coords)[:-1]
        if not tri.exterior.is_ccw:xy.reverse()
        add(f.building_id+":roof:annex:"+str(i),"roof",[(x,y,height((x,y))) for x,y in xy])
    shell=Shell(f.building_id,tuple(vertices),tuple(surfaces),())
    # Lower entrance, plinth and trim; upper eave follows actual main roof.
    modules=adler.attachments(f,low,front,archetype,seed,"flat",z,True,obstacles)
    shifted=replace(us,vertices=tuple((x,y,h+z) for x,y,h in us.vertices))
    if bay:
        shifted=replace(shell,surfaces=tuple(s for s in shell.surfaces if s.role=="roof" and ":roof:annex:" not in s.id))
    # The bay has a shallow roof of its own: do not extend a deep main
    # eave across it. Adjacent offset lines meet at a common miter.
    bay_depths={fc.id:.22 for fc in high.facades if bay and min(distance(fc.start),distance(fc.end))<dep-1e-6}
    aprons,omitted=house_design.roof_aprons(upper,high,shifted,archetype,"hip",obstacles,depth_by_facade=bay_depths)
    modules+=aprons+house_roof_trim(upper,shifted,aprons,"hip",top)
    # A real sloped lower apron with a gutter and connected drain. Fit
    # every projected part against the original footprint and neighbors.
    lower_aprons=[]
    for fc in low.facades:
        if max(abs(distance(fc.start)),abs(distance(fc.end)))>1e-5:continue
        L=fc.length;depth=.30
        corners=[fc.point(u,0,-d)[:2] for u,d in ((0,0),(L,0),(L,depth),(0,depth))]
        q=Polygon(corners)
        if not q.is_valid or q.intersection(poly).area>1e-6 or any(q.intersection(g).area>1e-6 for g in obstacles):continue
        rim=[z-rise,z-rise,z-rise*(1+depth/dep),z-rise*(1+depth/dep)]
        ap=dict(id=fc.id+":annex_eave",kind="roof_apron",label="main_eave",facade=fc.id,
            corners=corners,rim=rim,z=min(rim)-.12,Z=min(rim),thickness=.12,
            material="roof",secondary=False,assembly=f.building_id+":annex_eaves")
        lower_aprons.append(ap)
        for c in (.25,L-.25):
            if any(o.u-.13<c+.055 and o.u+o.width+.13>c-.055 for o in fc.openings):continue
            pipe=Polygon([fc.point(u,0,-d)[:2] for u,d in ((c-.045,.075),(c+.045,.075),(c+.045,.165),(c-.045,.165))])
            if any(pipe.intersection(g).area>1e-6 for g in obstacles):continue
            modules.append(dict(id=fc.id+":annex_downpipe",kind="downpipe",facade=fc.id,
                u=c-.045,U=c+.045,z=.18,Z=z-rise-.12,d0=.075,d1=.165,
                material="concrete",secondary=True))
            break
    modules=connect_house_downpipes(f,low,modules,lower_aprons,obstacles)
    modules+=lower_aprons
    modules+=house_roof_trim(f,replace(shell,surfaces=()),lower_aprons,"hip",top)
    # Thin sheet flashing against the actual upper wall at the lean-to
    # junction. Clip to the wing, rather than spanning neighboring roofs.
    tangent=(n[1],-n[0])
    def pos(u,d):return (a[0]+u*tangent[0]+d*n[0],a[1]+u*tangent[1]+d*n[1])
    strip=wing.intersection(Polygon([pos(-reach,dep-.15),pos(reach,dep-.15),pos(reach,dep),pos(-reach,dep)]))
    if strip.geom_type=="Polygon" and strip.area>.1:
        # Use the longest inner cut segment to fit one convex strip.
        edge=LineString([pos(-reach,dep),pos(reach,dep)]).intersection(poly)
        if edge.geom_type=="LineString" and edge.length>.65:
            p,q=edge.coords[0],edge.coords[-1]
            t=((q[0]-p[0])/edge.length,(q[1]-p[1])/edge.length)
            P=(p[0]+t[0]*.15,p[1]+t[1]*.15);Q=(q[0]-t[0]*.15,q[1]-t[1]*.15)
            corners=[P,Q,(Q[0]-n[0]*.12,Q[1]-n[1]*.12),(P[0]-n[0]*.12,P[1]-n[1]*.12)]
            if wing.buffer(1e-6).covers(Polygon(corners)):
                if Polygon(corners).exterior.is_ccw:corners.reverse()
                rim=[height(v)+.025 for v in corners]
                modules.append(dict(id=f.building_id+":annex_abutment",kind="flashing",corners=corners,
                    rim=rim,z=min(rim)-.035,Z=min(rim),material="concrete",secondary=False))
    return shell,layout,front,{**lo_profiles,**hi_profiles},modules,omitted,dict(
        source="inferred_occupied_single_storey_wing",upper_ring=upper.exterior,
        wing_ring=list(wing.exterior.coords)[:-1],area_m2=wing.area,depth_m=dep,
        roof_rise_m=rise,lower_top_m=z,glazed_veranda=glazed,occupied_bay=bay,drain_count=sum(m["kind"]=="downpipe" for m in modules))

def cross_gable(f,layout,shell,roof,eave,top,spec,profiles):
    """A full facade-connected transverse roof, not a dormer or extra box.

    The replacement triangular plan reaches the original wall, with two
    valleys ending on that wall and one continuous ridge. Preserve the GIS
    projection and the original crest. Use the existing exact wall/bay ABI.
    """
    from pcg._grammar_bays import window_offsets
    from shapely.ops import unary_union
    from shapely import set_precision
    if roof!="gable" or top-eave<1.85 or f.holes:
        return shell,None
    if spec["archetype"] not in {"gable_cottage"}:
        return shell,None
    tags=spec.get("geo",{}).get("observations_osm",{})
    if tags.get("building:part") or str(tags.get("roof:levels",""))=="0":
        return shell,None
    history=spec.get("evolution") or {}
    form=history.get("roof_form","cross")
    if form not in {"cross","offset_cross"}:return shell,None
    for fc in sorted(layout.facades,key=lambda x:(-x.length,x.id)):
        if fc.party or fc.courtyard or fc.length<6.2:continue
        L=fc.length;a=fc.start
        t=((fc.end[0]-a[0])/L,(fc.end[1]-a[1])/L)
        n=(-fc.outward[0],-fc.outward[1])
        def local(p):
            x,y=p[0]-a[0],p[1]-a[1]
            return (round(x*t[0]+y*t[1],8),round(x*n[0]+y*n[1],8))
        def world(u,v,z):
            return (a[0]+u*t[0]+v*n[0],a[1]+u*t[1]+v*n[1],z)
        # Main eave must be horizontal and roof must rise perpendicular to
        # this facade. Group all coplanar triangles before retriangulation.
        planes={}
        for face in shell.surfaces:
            if face.role!="roof" or len(face.vertices)!=3:continue
            pp=[shell.vertices[i] for i in face.vertices]
            xy=[local(p) for p in pp]
            (x,y),(X,Y),(u,v)=xy
            dx,dy=X-x,Y-y;ex,ey=u-x,v-y
            det=dx*ey-dy*ex
            if abs(det)<1e-8:continue
            dz=pp[1][2]-pp[0][2];ez=pp[2][2]-pp[0][2]
            gx=(dz*ey-dy*ez)/det;gy=(dx*ez-dz*ex)/det
            k=pp[0][2]-gx*x-gy*y
            if abs(gx)>1e-5 or gy<.18 or abs(k-eave)>1e-5:continue
            planes.setdefault(round(gy,6),[]).append((face,Polygon(xy)))
        profile=profiles.get(fc.id,layout.profile)
        centers=window_offsets(L,profile.window_width,profile.spacing,profile.margin)
        for g,rows in sorted(planes.items()):
            region=set_precision(unary_union([p for _,p in rows]),1e-8)
            # Recover exact slope from a distant original roof vertex.
            samples=[(local(shell.vertices[i])[1],shell.vertices[i][2]) for face,_ in rows for i in face.vertices]
            v,z=max(samples,key=lambda x:x[0]);g=(z-eave)/v
            target=L*(.34 if stable(f.building_id,spec.get("seed",0),"gable-offset")%2 else .66) if form=="offset_cross" else L*.5
            for c in sorted(centers,key=lambda x:abs(x-target)):
                c=round(c,8)
                for w in ((4.2,5.0,3.6) if stable(f.building_id,spec.get("seed",0),"gable-span")%2 else (5.0,4.2,3.6)):
                    lo=round(c-w/2,8);hi=round(c+w/2,8)
                    if lo<.65 or hi>L-.65:continue
                    peak=top-.09
                    dep=round((peak-eave)/g,8)
                    patch=Polygon([(lo,0),(hi,0),(c,dep)])
                    if not region.buffer(2e-7).covers(patch):continue
                    if patch.area<5.0:continue
                    # Rebuild just the one main slope. Exact local precision
                    # avoids near-collinear microscopic Blender triangles.
                    remainder=region.difference(patch,grid_size=1e-8)
                    if abs(remainder.area+patch.area-region.area)>1e-5:continue
                    vertices=list(shell.vertices)
                    ids={tuple(round(x,7) for x in p):i for i,p in enumerate(vertices)}
                    xyids={tuple(round(x,7) for x in local(p)):i for face,_ in rows for i in face.vertices for p in (shell.vertices[i],)}
                    surfaces=[]
                    def vertex(p):
                        key=tuple(round(x,7) for x in p)
                        old=xyids.get(tuple(round(x,7) for x in local(p)))
                        if old is not None and abs(vertices[old][2]-p[2])<1e-5:return old
                        if key not in ids:ids[key]=len(vertices);vertices.append(tuple(p))
                        return ids[key]
                    def add(sid,role,pts):
                        surfaces.append(Surface(sid,role,tuple(vertex(p) for p in pts)))
                    removed={face.id for face,_ in rows}
                    wall_id=fc.id.replace(":facade:",":wall:")
                    for face in shell.surfaces:
                        if face.id in removed:continue
                        if face.id==wall_id:
                            # Do not feed BMesh one concave wall n-gon with
                            # collinear eave corners. A tessellator may bridge
                            # across the reflex corner into the roof space.
                            # The exact upper triangle keeps the original
                            # wall identity for attic_glazing, both surfaces
                            # resolve to the same facade semantic record.
                            add(face.id+":body","wall",[world(0,0,0),world(L,0,0),
                                world(L,0,eave),world(0,0,eave)])
                            add(face.id,"wall",[world(lo,0,eave),world(hi,0,eave),world(c,0,peak)])
                        else:surfaces.append(face)
                    for tri in constrained_delaunay_triangles(remainder).geoms:
                        if tri.area<1e-7:continue
                        xy=list(tri.exterior.coords)[:-1]
                        if not tri.exterior.is_ccw:xy.reverse()
                        add(f.building_id+":roof:cross_host:"+str(len(surfaces)),"roof",
                            [world(u,v,eave+g*v) for u,v in xy])
                    A=world(lo,0,eave);B=world(hi,0,eave)
                    C=world(c,0,peak);P=world(c,dep,peak)
                    add(f.building_id+":roof:cross_gable:0","roof",[A,C,P])
                    add(f.building_id+":roof:cross_gable:1","roof",[C,B,P])
                    return replace(shell,vertices=tuple(vertices),surfaces=tuple(surfaces)),dict(
                        source="inferred_transverse_gable",style=form,facade=fc.id,width_m=w,
                        depth_m=dep,crest_m=peak,area_m2=patch.area,
                        corners=[world(u,v,0)[:2] for u,v in list(patch.exterior.coords)[:-1]])
    return shell,None

def attic_glazing(f,layout,shell,roof,eave,top,spec,profiles):
    """Actual semantic windows in gable wall, not opaque glass-proxy boxes.
    Keep the observed main floor count; add a separate roof-space interval
    only if the existing physical gable has enough room for an aperture.
    """
    if roof not in {"gable","mansard"} or top-eave<1.65:return layout,[]
    from pcg.architecture import Opening
    from pcg._grammar_bays import window_offsets
    rows=[];faces=[]
    for face in layout.facades:
        if face.party or face.courtyard or face.length<2.8:
            faces.append(face);continue
        sid=face.id.replace(":facade:",":wall:")
        wall=next((s for s in shell.surfaces if s.id==sid),None)
        if wall is None:faces.append(face);continue
        pts=[shell.vertices[i] for i in wall.vertices]
        tx=(face.end[0]-face.start[0])/face.length;ty=(face.end[1]-face.start[1])/face.length
        uv=Polygon([((x-face.start[0])*tx+(y-face.start[1])*ty,z) for x,y,z in pts])
        if not uv.is_valid:faces.append(face);continue
        profile=profiles.get(face.id,layout.profile)
        centers=window_offsets(face.length,profile.window_width,profile.spacing,profile.margin)
        openings=list(face.openings)
        for k,c in sorted(enumerate(centers),key=lambda q:abs(q[1]-face.length*.5)):
            width=min(profile.window_width,1.10)
            lo=eave+.24;hi=lo+min(1.15,top-eave-.48)
            rect=Polygon([(c-width/2,lo),(c+width/2,lo),(c+width/2,hi),(c-width/2,hi)])
            if not uv.buffer(-.045).covers(rect):continue
            oid=face.id+":attic_window:"+str(k)
            openings.append(Opening(oid,"window",len(layout.floor_levels)-1,c-width/2,lo,width,hi-lo,.14))
            rows.append(dict(id=face.id+":attic_sill",kind="sill",material="concrete",
                facade=face.id,u=c-width/2-.06,U=c+width/2+.06,z=lo-.07,Z=lo-.012,
                d0=-.01,d1=.11,secondary=False))
            break
        faces.append(replace(face,openings=tuple(openings)))
    if not rows:return layout,[]
    return replace(layout,facades=tuple(faces),floor_levels=layout.floor_levels+(top,)),rows

def roof_dormer(f,layout,shell,roof,eave,top,spec,profiles):
    """A gabled dormer is a replacement roof patch, not a box on a roof.
    Two valleys join the existing plane, the front has a real semantic window,
    and the roof union and maximum height remain unchanged.
    """
    from pcg.architecture import Facade, Opening, Profile
    from shapely.ops import unary_union
    if roof not in {"gable","hip","mansard"} or top-eave<1.95:
        return shell,layout,profiles,None
    if spec["archetype"] not in {"gable_cottage","mansard_cottage","block_garage_house"}:
        return shell,layout,profiles,None
    tags=spec.get("geo",{}).get("observations_osm",{})
    # Unknown roof occupancy is a prior; explicit zero roof levels rules it out.
    if str(tags.get("roof:levels",""))=="0":return shell,layout,profiles,None
    groups={}
    for face in shell.surfaces:
        if face.role!="roof" or len(face.vertices)!=3:continue
        a,b,c=[shell.vertices[i] for i in face.vertices]
        dx,dy,dz=(b[i]-a[i] for i in range(3))
        ex,ey,ez=(c[i]-a[i] for i in range(3))
        det=dx*ey-dy*ex
        if abs(det)<1e-8:continue
        gx=(dz*ey-dy*ez)/det;gy=(dx*ez-dz*ex)/det
        g=math.hypot(gx,gy)
        if g<.32:continue
        k=a[2]-gx*a[0]-gy*a[1]
        key=tuple(round(x,6) for x in (gx,gy,k))
        groups.setdefault(key,[]).append((face,Polygon([a[:2],b[:2],c[:2]])))
    # Fit the largest compatible roof plane. A 0.96 x 0.64 m aperture
    # requires at least 0.91 m visible vertical front and a safe roof margin.
    choice=None
    for (gx,gy,k),rows in sorted(groups.items(),key=lambda x:-sum(p.area for _,p in x[1])):
        region=unary_union([p for _,p in rows]).buffer(-.18)
        if region.is_empty:continue
        g=math.hypot(gx,gy);nx,ny=gx/g,gy/g;tx,ty=ny,-nx
        project=lambda p,d:p[0]*d[0]+p[1]*d[1]
        verts=[p for _,q in rows for p in list(q.exterior.coords)[:-1]]
        us=[project(p,(tx,ty)) for p in verts];vs=[project(p,(nx,ny)) for p in verts]
        def xy(u,v):return (u*tx+v*nx,u*ty+v*ny)
        def height(p):return gx*p[0]+gy*p[1]+k
        # A cross-gable intersects the host roof along two real valleys.
        # Its eaves and ridge are horizontal in this local upslope frame.
        for width in (1.95,1.65):
            for side_height,rise in ((1.02,.43),(.92,.36)):
                side_depth=side_height/g;ridge_depth=(side_height+rise)/g
                for v0 in (min(vs)+.42,min(vs)+.65,min(vs)+.90):
                    for shift in (0.,-.85,.85,-1.7,1.7):
                        u=(min(us)+max(us))*.5+shift
                        corners=[xy(u-width*.5,v0),xy(u+width*.5,v0),
                                 xy(u+width*.5,v0+side_depth),xy(u,v0+ridge_depth),
                                 xy(u-width*.5,v0+side_depth)]
                        patch=Polygon(corners)
                        if not region.covers(patch):continue
                        low=height(corners[0]);peak=height(corners[3]);side=low+side_height
                        if peak>top-.04 or low<eave+.08:continue
                        choice=(rows,corners,patch,height,low,side,peak,width,side_depth)
                        break
                    if choice:break
                if choice:break
            if choice:break
        if choice:break
    if choice is None:return shell,layout,profiles,None
    rows,corners,patch,height,low,side,peak,width,depth=choice
    ids={tuple(round(v,9) for v in p):i for i,p in enumerate(shell.vertices)}
    vertices=list(shell.vertices);surfaces=[]
    def vertex(p):
        key=tuple(round(v,9) for v in p)
        if key not in ids:ids[key]=len(vertices);vertices.append(tuple(p))
        return ids[key]
    def add(id,role,pts):
        surfaces.append(Surface(id,role,tuple(vertex(p) for p in pts)))
    selected={face.id for face,_ in rows}
    for face in shell.surfaces:
        if face.id not in selected:surfaces.append(face);continue
        pts=[shell.vertices[i] for i in face.vertices]
        poly=Polygon([p[:2] for p in pts])
        if poly.intersection(patch).area<1e-9:surfaces.append(face);continue
        remain=poly.difference(patch)
        for tri in constrained_delaunay_triangles(remain).geoms:
            if tri.area<1e-10:continue
            coords=list(tri.exterior.coords)[:-1]
            if not tri.exterior.is_ccw:coords.reverse()
            add(face.id+":cut:"+str(len(surfaces)),"roof",[(x,y,height((x,y))) for x,y in coords])
    pref=f.building_id+":dormer"
    a,b,c,p,d=corners
    A=(*a,low);B=(*b,low);C=(*c,side);D=(*d,side)
    E=(*a,side);F=(*b,side)
    G=((a[0]+b[0])*.5,(a[1]+b[1])*.5,peak);P=(*p,peak)
    # Two planar roof slopes, not a shallow cap. The roof patch exactly
    # replaces the five-sided projection of the main slope.
    add(pref+":roof:0","roof",[E,G,P])
    add(pref+":roof:1","roof",[E,P,D])
    add(pref+":roof:2","roof",[G,F,C])
    add(pref+":roof:3","roof",[G,C,P])
    add(pref+":wall:0:0","wall",[A,B,F,G,E])
    add(pref+":wall:0:1","wall",[B,C,F])
    add(pref+":wall:0:2","wall",[D,A,E])
    levels=layout.floor_levels
    if abs(levels[-1]-eave)<1e-6:levels=levels+(top,)
    floor=len(levels)-2
    faces=[]
    new_profiles=dict(profiles)
    for i,(p,q) in enumerate(((a,b),(b,c),(d,a))):
        length=math.dist(p,q);normal=((q[1]-p[1])/length,-(q[0]-p[0])/length)
        fid=pref+":facade:0:"+str(i)
        ops=(Opening(fid+":window","window",floor,(width-.96)*.5,low+.14,.96,.64,.12),) if i==0 else ()
        faces.append(Facade(fid,p,q,length,normal,False,False,ops))
        new_profiles[fid]=Profile("dormer",.96,.64,.14,max(length+.2,1.1),.18,1.,2.,.12)
    return replace(shell,vertices=tuple(vertices),surfaces=tuple(surfaces)),replace(layout,facades=layout.facades+tuple(faces),floor_levels=levels),new_profiles,dict(source="inferred_roof_space",front=faces[0].id,window=faces[0].openings[0].id,area_m2=patch.area,style="cross_gable",front_height_m=side-low,roof_top_m=peak,corners=corners)

# Authored appearance priors, not satellite measurements. The existing RGB
# LUT is shared. Keep provenance explicit and respect observed OSM colour.
# Rev13: lift inferred blue/green pigments only; previous sRGB priors were
# near-black in the native scene. Native calibration is still required.
PALETTE=(("terracotta",(157,100,79),35),("brick_red",(131,77,68),18),
         ("green",(111,137,108),14),("gray",(125,130,132),13),
         ("brown",(113,92,77),12),("blue",(108,134,163),8))
NAMED={"red":(155,57,45),"green":(65,105,73),"blue":(53,86,129),
       "grey":(115,123,128),"gray":(115,123,128),"brown":(108,81,62),
       "black":(58,62,64),"white":(205,205,196),"silver":(152,158,161)}
def appearance(spec):
    tags=spec["geo"]["observations_osm"]
    value=tags.get("roof:colour",tags.get("roof:color","")).lower().strip()
    if value in NAMED:rgb=NAMED[value];name=value;source="OSM"
    elif len(value)==7 and value.startswith("#"):
        try:rgb=tuple(int(value[i:i+2],16) for i in (1,3,5))
        except ValueError:return None
        name=value;source="OSM"
    elif value:return None # unsupported observation, not an invented substitute
    elif spec["roof"]=="flat":return None
    else:
        ticket=stable(spec["building_id"],spec["seed"],"adler-roof-color")%100
        for name,rgb,w in PALETTE:
            if ticket<w:break
            ticket-=w
        source="regional_design_prior"
    # Roof material selection is an independent prior, constrained by any
    # supported observed roof:material. Coated metal is dielectric, not bare metal.
    material=tags.get("roof:material","").lower()
    observed={"tiles":"clay_tile","tile":"clay_tile","metal":"profiled_metal",
              "metal_sheet":"standing_seam","slate":"fiber_cement","asbestos":"fiber_cement"}
    if material in observed:cover=observed[material];cover_source="OSM"
    elif material:cover="clay_tile";cover_source="unsupported_observation"
    else:
        ticket=stable(spec["building_id"],spec["seed"],"adler-roof-cover")%100
        if name in {"blue","green"}:cover="profiled_metal" if ticket<72 else "standing_seam"
        elif name=="gray":cover="fiber_cement" if ticket<66 else "standing_seam"
        elif ticket<51:cover="clay_tile"
        elif ticket<87:cover="profiled_metal"
        else:cover="standing_seam"
        cover_source="regional_design_prior"
    # Reduce saturation of inferred palettes; observed colors remain untouched.
    if source!="OSM":
        mean=sum(rgb)/3
        rgb=tuple(.76*x+.24*mean for x in rgb)
    return dict(srgb=[x/255 for x in rgb],confidence=1. if source=="OSM" else .84,
                source=source,palette=name,cover=cover,cover_source=cover_source)
