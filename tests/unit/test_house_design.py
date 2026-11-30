import unittest
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from pcg import house_design
from stage35.adler_plan import profile_roof,triangulate_roof,balcony_access

class HouseArchitectureTests(unittest.TestCase):
    def make(self,name,ring,floors=2,eave=5.7,party=()):
        f=Footprint("house-regression",ring)
        a=adler.BY_ID[name]
        layout,front,_=adler.plan(f,a,floors,eave,party,3701)
        return f,a,layout,front
    def test_gable_overhang_includes_verges_and_ridge_crossings(self):
        f,a,l,_=self.make("gable_cottage",[(0,0),(12,0),(12,8),(0,8)],1,2.85)
        s=triangulate_roof(profile_roof(f,2.85,2.2,"gable"))
        rows,omitted=house_design.roof_aprons(f,l,s,a,"gable",[])
        self.assertFalse(omitted)
        self.assertEqual(len(rows),6)
        polys=[Polygon(m["corners"]) for m in rows]
        union=unary_union(polys)
        self.assertAlmostEqual(sum(p.area for p in polys),union.area,places=5)
        self.assertAlmostEqual(union.intersection(f.polygon()).area,0.,places=6)
        self.assertGreater(union.area,10.)
        shared={}
        for m in rows:
            self.assertLessEqual(max(m["rim"]),5.05+1e-6)
            for p,h in zip(m["corners"],m["rim"]):
                key=tuple(round(x,6) for x in p)
                if key in shared:self.assertAlmostEqual(shared[key],h,places=5)
                shared[key]=h
    def test_skew_gable_verge_preserves_true_ridge_line(self):
        from shapely.geometry import Point
        from stage35.adler_plan import house_roof_trim
        f,a,l,_=self.make("gable_cottage",[(0,0),(12,0),(14,8),(2,8)],1,2.85)
        s=triangulate_roof(profile_roof(f,2.85,2.2,"gable"))
        rows,omitted=house_design.roof_aprons(f,l,s,a,"gable",[])
        self.assertFalse(omitted)
        self.assertEqual(len(rows),6)
        crest=[]
        for m in rows:
            for xy,z in zip(m["corners"][2:],m["rim"][2:]):
                if abs(z-5.05)<1e-5:
                    self.assertAlmostEqual(xy[1],4.,places=5)
                    crest.append(xy)
        self.assertEqual(len(set(crest)),2)
        caps=unary_union([Polygon(m["corners"]) for m in house_roof_trim(f,s,rows,"gable",5.05)
                          if m["kind"]=="flashing"])
        for xy in crest:
            self.assertLess(caps.distance(Point(xy)),1e-6)
        cover=unary_union([f.polygon(),*(Polygon(m["corners"]) for m in rows)])
        self.assertTrue(cover.buffer(1e-6).covers(caps))

    def test_flat_villa_continuous_apron_never_exceeds_top(self):
        f,a,l,_=self.make("cantilever_villa",[(0,0),(10,0),(10,6),(6,6),(6,10),(0,10)])
        from pcg.massing import build_massing
        s=triangulate_roof(build_massing(f,5.7).shell)
        rows,omitted=house_design.roof_aprons(f,l,s,a,"flat",[])
        self.assertFalse(omitted)
        self.assertEqual(len(rows),6)
        self.assertTrue(all(abs(h-5.7)<1e-6 for row in rows for h in row["rim"]))
        union=unary_union([Polygon(m["corners"]) for m in rows])
        self.assertAlmostEqual(union.area,sum(Polygon(m["corners"]).area for m in rows),places=6)
    def test_garage_reserves_own_opening_zone(self):
        f,a,l,front=self.make("block_garage_house",[(0,0),(12,0),(12,8),(0,8)],1,2.85)
        modules=adler.attachments(f,l,front,a,3701,"gable",2.85,False)
        gate=next(m for m in modules if m["kind"]=="garage")
        fc=next(f for f in l.facades if f.id==gate["facade"])
        self.assertTrue(all(not(o.u<gate["U"] and o.u+o.width>gate["u"]) for o in fc.openings))
        self.assertTrue(any(m["kind"]=="gate_seam" for m in modules))
    def test_stair_is_linked_to_real_upper_door_and_no_ground_windows(self):
        f,a,l,front=self.make("exterior_stair_house",[(0,0),(14,0),(14,10),(0,10)])
        modules=adler.attachments(f,l,front,a,3701,"hip",5.7,False)
        stair=next(m for m in modules if m["kind"]=="stair")
        fc=next(f for f in l.facades if f.id==stair["facade"])
        self.assertFalse(any(o.floor==0 for o in fc.openings))
        revised=balcony_access(l,modules)
        self.assertTrue(any(o.role=="balcony_door" for f in revised.facades if f.id==fc.id for o in f.openings))
        self.assertTrue(any(m["kind"]=="stair_guard" for m in modules))
    def test_house_porches_are_sloped_and_have_supports(self):
        f,a,l,front=self.make("brick_veranda",[(0,0),(12,0),(12,8),(0,8)],1,2.85)
        modules=adler.attachments(f,l,front,a,3701,"hip",2.85,False)
        cover=next(m for m in modules if m.get("label")=="veranda_cover")
        self.assertGreater(cover["rim"][0],cover["rim"][2])
        self.assertGreaterEqual(sum(m["kind"]=="porch_post" for m in modules),3)

    def test_guesthouse_room_balconies_are_separate_and_accessible(self):
        f,a,l,front=self.make("private_guesthouse",[(0,0),(14,0),(14,9),(0,9)],3,8.7)
        modules=adler.attachments(f,l,front,a,3701,"hip",8.7,True)
        decks=[m for m in modules if m["kind"]=="gallery"]
        self.assertGreaterEqual(len(decks),4)
        self.assertTrue(all(m["U"]-m["u"]<2.6 for m in decks))
        for floor_z in sorted({m["z"] for m in decks}):
            spans=sorted((m["u"],m["U"]) for m in decks if m["z"]==floor_z)
            self.assertTrue(all(b<c for (_,b),(c,_) in zip(spans,spans[1:])))
        revised=balcony_access(l,modules)
        self.assertEqual(sum(o.role=="balcony_door" for fc in revised.facades for o in fc.openings),len(decks))

    def test_villa_gallery_has_structural_supports(self):
        f,a,l,front=self.make("villa_loggia",[(0,0),(14,0),(14,9),(0,9)],3,8.7)
        modules=adler.attachments(f,l,front,a,3701,"hip",8.7,True)
        decks=[m for m in modules if m["kind"]=="gallery"]
        self.assertTrue(decks)
        fid=f"{f.building_id}:facade:{front[0]}:{front[1]}"
        for deck in decks:
            posts=[m for m in modules if m["kind"]=="gallery_column" and m.get("assembly") and m["assembly"]==deck.get("assembly")]
            if deck["facade"]==fid:
                self.assertGreaterEqual(len(posts),2)
                self.assertTrue(all(p["Z"]==deck["z"] and p["d1"]<=deck["d1"] for p in posts))
            else:
                self.assertFalse(posts)
                self.assertLessEqual(deck["d1"],.92)

    def test_roof_trim_follows_actual_crease_without_raising_gis_top(self):
        from stage35.adler_plan import house_roof_trim
        f,a,l,_=self.make("gable_cottage",[(0,0),(12,0),(12,8),(0,8)],1,2.85)
        s=triangulate_roof(profile_roof(f,2.85,2.2,"gable"))
        aprons,_=house_design.roof_aprons(f,l,s,a,"gable",[])
        rows=house_roof_trim(f,s,aprons,"gable",5.05)
        ridge=[m for m in rows if m["kind"]=="flashing"]
        self.assertGreaterEqual(len(ridge),2)
        self.assertTrue(any(m["kind"]=="gutter_side" for m in rows))
        self.assertTrue(all(max(m["rim"])<=5.05 for m in rows))
        finished=unary_union([f.polygon(),*(Polygon(m["corners"]) for m in aprons)])
        caps=unary_union([Polygon(m["corners"]) for m in ridge])
        self.assertTrue(finished.buffer(1e-6).covers(caps))
        # The gable ridge must touch both OUTER verge edges, not just
        # the two wall ends. Width and GIS top are still unchanged.
        from shapely.geometry import Point
        lo,_,hi,_=finished.bounds
        self.assertLess(caps.distance(Point(lo,4.)),1e-6)
        self.assertLess(caps.distance(Point(hi,4.)),1e-6)
        self.assertAlmostEqual(sum(Polygon(m["corners"]).area for m in ridge),caps.area,places=5)
        no_eaves=[Polygon(m["corners"]) for m in house_roof_trim(f,s,[],"gable",5.05) if m["kind"]=="flashing"]
        self.assertTrue(all(f.polygon().buffer(1e-6).covers(p) for p in no_eaves))
        self.assertGreater(unary_union(no_eaves).distance(Point(lo,4.)),.1)
        self.assertTrue(all(Polygon(m["corners"]).is_valid for m in rows))
        self.assertEqual(house_roof_trim(f,s,aprons,"flat",5.05),[])

    def test_hip_flashing_miter_has_no_overlapping_strip_footprints(self):
        from pcg.massing import build_massing
        from stage35.adler_plan import house_roof_trim
        f,a,l,_=self.make("plastered_hip",[(0,0),(12,0),(12,8),(0,8)],2,5.7)
        mass=build_massing(f,5.7,"hip",2.3)
        s=triangulate_roof(mass.shell)
        aprons,_=house_design.roof_aprons(f,l,s,a,"hip",[])
        strips=[Polygon(m["corners"]) for m in house_roof_trim(f,s,aprons,"hip",8.) if m["kind"]=="flashing"]
        self.assertGreaterEqual(len(strips),8)
        self.assertAlmostEqual(sum(p.area for p in strips),unary_union(strips).area,places=5)
        finished=unary_union([f.polygon(),*(Polygon(m["corners"]) for m in aprons)])
        caps=unary_union(strips)
        self.assertTrue(finished.buffer(1e-6).covers(caps))
        from shapely.geometry import Point
        x0,y0,x1,y1=finished.bounds
        for xy in ((x0,y0),(x0,y1),(x1,y0),(x1,y1)):
            self.assertLess(caps.distance(Point(xy)),1e-6)


    def test_mixed_depth_hip_end_follows_actual_apron_mesh(self):
        from pcg.massing import build_massing
        from stage35.adler_plan import house_roof_trim,allocate_modules
        from shapely.geometry import Point
        f,a,l,_=self.make("plastered_hip",[(0,0),(12,0),(12,8),(0,8)],2,5.7)
        s=triangulate_roof(build_massing(f,5.7,"hip",2.3).shell)
        aprons,omitted=house_design.roof_aprons(f,l,s,a,"hip",[],depth_by_facade={l.facades[0].id:.22})
        self.assertFalse(omitted)
        caps=[m for m in house_roof_trim(f,s,aprons,"hip",8.) if m["kind"]=="flashing"]
        segments=[m for m in caps if m.get("segmented_end")]
        self.assertTrue(segments)
        self.assertTrue(any(m.get("top_split") for m in aprons))
        cover=unary_union([f.polygon(),*(Polygon(m["corners"]) for m in aprons)])
        pieces=[Polygon(m["corners"]) for m in caps]
        union=unary_union(pieces)
        self.assertAlmostEqual(sum(p.area for p in pieces),union.area,places=5)
        self.assertTrue(cover.buffer(1e-6).covers(union))
        # The paired radial endpoints are the four actual outside corners,
        # not the bounding-box corners of an assumed symmetric overhang.
        for m in aprons:
            for xy in m["corners"][2:]:
                self.assertLess(union.distance(Point(xy)),3e-5)
        self.assertTrue(all(max(m["rim"])<=8. for m in caps))
        near,_=allocate_modules(aprons+caps,s,1500)
        self.assertEqual(len([m for m in near if m.get("segmented_end")]),len(segments))
        self.assertTrue(all(m["tris"]==4*len(m["corners"])-4 for m in near if m.get("segmented_end")))
        # Removing the eave assembly by a tight budget must never retain
        # detached segments. All dependencies must survive together.
        lite,_=allocate_modules(aprons+caps,s,100)
        groups={m.get("assembly") for m in lite}
        self.assertTrue(all(set(m.get("requires_assemblies",()))<=groups for m in lite))

    def test_rotated_hip_corner_matches_metric_seam(self):
        import math
        from pcg.massing import build_massing
        from stage35.adler_plan import house_roof_trim
        from shapely.geometry import Point
        angle=.37193827
        ring=[(x*math.cos(angle)-y*math.sin(angle)+.123456789,
               x*math.sin(angle)+y*math.cos(angle)-.987654321)
              for x,y in ((0,0),(12,0),(12,8),(0,8))]
        f,a,l,_=self.make("plastered_hip",ring,2,5.7)
        s=triangulate_roof(build_massing(f,5.7,"hip",2.3).shell)
        aprons,omitted=house_design.roof_aprons(f,l,s,a,"hip",[])
        self.assertFalse(omitted)
        # Reproduce tiny discrepancies across a serialized seam. This is
        # six orders of magnitude smaller than a physical overhang.
        m=aprons[0]
        m["corners"]=[(x+2e-7,y-1e-7) for x,y in m["corners"]]
        caps=unary_union([Polygon(m["corners"]) for m in house_roof_trim(f,s,aprons,"hip",8.)
                          if m["kind"]=="flashing"])
        for m in aprons:
            for xy in m["corners"][2:]:
                self.assertLess(caps.distance(Point(xy)),3e-5)

    def test_downpipes_attach_to_actual_horizontal_eaves(self):
        from stage35.adler_plan import connect_house_downpipes
        f,a,l,front=self.make("gable_cottage",[(0,0),(12,0),(12,8),(0,8)],1,2.85)
        s=triangulate_roof(profile_roof(f,2.85,2.2,"gable"))
        aprons,_=house_design.roof_aprons(f,l,s,a,"gable",[])
        modules=adler.attachments(f,l,front,a,3701,"gable",2.85,False)
        rows=connect_house_downpipes(f,l,modules,aprons,[])
        pipes=[m for m in rows if m["kind"]=="downpipe"]
        self.assertEqual(len(pipes),2)
        for p in pipes:
            c=next(x for x in rows if x["kind"]=="gutter_connector" and x["assembly"]==p["assembly"])
            self.assertEqual(c["facade"],p["facade"])
            self.assertTrue(c["z"]<p["Z"]<c["Z"])
            self.assertGreater(c["d1"],p["d1"])
            self.assertTrue(any(x["facade"]==p["facade"] and abs(x["rim"][2]-x["rim"][3])<.04 for x in aprons))

    def test_modern_short_front_keeps_living_room_glazing_beside_door(self):
        for name in ("cantilever_villa","terrace_house"):
            f=Footprint("fixture",[(0,0),(7.4,0),(7.4,6),(0,6)])
            a=adler.BY_ID[name]
            l,front,_=adler.plan(f,a,2,7.,(),3701)
            fc=next(x for x in l.facades if x.id.endswith(":facade:"+str(front[0])+":"+str(front[1])))
            door=next(o for o in fc.openings if o.role=="door")
            windows=[o for o in fc.openings if o.floor==0 and o.role=="window"]
            self.assertGreaterEqual(len(windows),2)
            self.assertTrue(any(o.u+o.width<door.u for o in windows))
            self.assertTrue(any(o.u>door.u+door.width for o in windows))

    def test_regional_vocabulary_is_stable_and_varies_same_archetype(self):
        f=Footprint("regional",[(0,0),(14,0),(14,10),(0,10)])
        a=adler.BY_ID["plastered_hip"]
        layouts=set();styles=set();rhythms=set()
        for seed in range(32):
            identity=house_design.regional_identity(f.building_id,a,seed)
            self.assertEqual(identity,house_design.regional_identity(f.building_id,a,seed))
            styles.add(identity["style"]);rhythms.add(identity["rhythm"])
            l,_,p=adler.plan(f,a,2,5.8,(),seed)
            layouts.add(tuple((o.floor,round(o.width,3),round(o.height,3)) for fc in l.facades for o in fc.openings))
            for fc in l.facades:
                for o in fc.openings:
                    self.assertGreaterEqual(o.u,0)
                    self.assertLessEqual(o.u+o.width,fc.length+1e-6)
                    self.assertLessEqual(o.z+o.height,l.floor_levels[o.floor+1]+1e-6)
                for i,o in enumerate(fc.openings):
                    for q in fc.openings[i+1:]:
                        self.assertFalse(o.u<q.u+q.width-1e-6 and q.u<o.u+o.width-1e-6 and o.z<q.z+q.height-1e-6 and q.z<o.z+o.height-1e-6)
        self.assertGreaterEqual(len(styles),4)
        self.assertEqual(len(rhythms),4)
        self.assertGreaterEqual(len(layouts),8)

    def test_evolution_is_stable_and_not_observed_renovation(self):
        a=adler.BY_ID["gable_cottage"]
        phases=set();forms=set()
        for seed in range(64):
            i=house_design.regional_identity("history-fixture",a,seed)
            h=house_design.evolution("history-fixture",a,seed,i)
            self.assertEqual(h,house_design.evolution("history-fixture",a,seed,i))
            self.assertEqual(h["source"],"inferred_design_history")
            self.assertTrue(h["allow_roof_renewal"])
            self.assertFalse(house_design.evolution("history-fixture",a,seed,i,{"roof:colour":"red"})["allow_roof_renewal"])
            phases.add(h["phase"]);forms.add(h["roof_form"])
        self.assertEqual(len(phases),4)
        self.assertEqual(forms,{"plain","cross","offset_cross","dormer"})
