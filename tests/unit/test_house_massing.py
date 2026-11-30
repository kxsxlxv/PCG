import unittest
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from stage35.house_massing import stepped,appearance,attic_glazing,roof_dormer,cross_gable
from stage35.adler_plan import profile_roof,triangulate_roof

class HouseMassingTests(unittest.TestCase):
    def test_real_setback_roof_partition_and_door(self):
        for name in ("terrace_house","cantilever_villa"):
            f=Footprint("fixture",[(0,0),(14,0),(14,8),(10,8),(10,11),(0,11)])
            s,l,front,profiles,mods,omitted,m=stepped(f,adler.BY_ID[name],3,9.,(),3701,[])
            roof=[Polygon([s.vertices[i][:2] for i in x.vertices]) for x in s.surfaces if x.role=="roof"]
            union=unary_union(roof)
            self.assertAlmostEqual(union.symmetric_difference(f.polygon()).area,0.,places=6)
            self.assertAlmostEqual(sum(x.area for x in roof),union.area,places=6)
            self.assertEqual(max(v[2] for v in s.vertices),9.)
            self.assertLess(m["upper_area_m2"],m["ground_area_m2"]*.82)
            self.assertTrue(any(o.id in m["terrace_access"] and o.floor==2 and o.role in ("door","balcony_door") for fc in l.facades for o in fc.openings))
            self.assertEqual(len([x for x in mods if x["kind"]=="terrace_guard"]),len(f.exterior))
    def test_attic_requires_real_headroom(self):
        f=Footprint("fixture",[(0,0),(12,0),(12,8),(0,8)])
        a=adler.BY_ID["gable_cottage"]
        l,_,_=adler.plan(f,a,1,2.85,(),3701)
        s=triangulate_roof(profile_roof(f,2.85,2.6,"gable"))
        updated,rows=attic_glazing(f,l,s,"gable",2.85,5.45,{}, {})
        self.assertTrue(rows)
        self.assertEqual(updated.floor_levels[-1],5.45)
        self.assertTrue(any(o.floor==1 and o.role=="window" for fc in updated.facades for o in fc.openings))
        self.assertFalse(attic_glazing(f,l,s,"mansard",2.2,3.,{}, {})[1])
    def test_observed_roof_color_precedence_and_stability(self):
        spec=dict(building_id="fixture",seed=3701,roof="gable",geo={"observations_osm":{"roof:colour":"#457891"}})
        self.assertEqual(appearance(spec)["source"],"OSM")
        self.assertEqual(appearance(spec)["srgb"],[69/255,120/255,145/255])
        spec["geo"]["observations_osm"]={}
        self.assertEqual(appearance(spec),appearance(spec))
        self.assertEqual(appearance(spec)["source"],"regional_design_prior")

    def test_inferred_blue_and_green_roof_pigments_are_not_near_black(self):
        spec=dict(building_id="fixture",seed=0,roof="gable",geo={"observations_osm":{}})
        found=set()
        for seed in range(256):
            spec["seed"]=seed
            result=appearance(spec)
            if result["palette"] not in {"blue","green"}:continue
            found.add(result["palette"])
            rgb=result["srgb"]
            self.assertGreater(min(rgb),.40)
            self.assertGreater(sum(rgb)/3,.45)
            self.assertEqual(result["source"],"regional_design_prior")
        self.assertEqual(found,{"blue","green"})

    def test_dormer_replaces_roof_patch_and_preserves_projection(self):
        f=Footprint("fixture",[(0,0),(12,0),(12,8),(0,8)])
        a=adler.BY_ID["gable_cottage"]
        l,_,p=adler.plan(f,a,1,2.85,(),3701)
        s=triangulate_roof(profile_roof(f,2.85,2.6,"gable"))
        spec=dict(archetype=a.id,geo={"observations_osm":{"roof:levels":"1"}})
        shell,layout,profiles,record=roof_dormer(f,l,s,"gable",2.85,5.45,spec,p)
        self.assertIsNotNone(record)
        self.assertEqual(record["style"],"cross_gable")
        self.assertEqual(len(record["corners"]),5)
        self.assertEqual(len([x for x in shell.surfaces if ":dormer:roof:" in x.id]),4)
        roofs=[Polygon([shell.vertices[i][:2] for i in x.vertices]) for x in shell.surfaces if x.role=="roof"]
        self.assertAlmostEqual(unary_union(roofs).symmetric_difference(f.polygon()).area,0.,places=6)
        self.assertAlmostEqual(sum(q.area for q in roofs),f.polygon().area,places=6)
        self.assertLessEqual(max(v[2] for v in shell.vertices),5.45+1e-6)
        self.assertTrue(any(o.id==record["window"] for fc in layout.facades for o in fc.openings))
        spec["geo"]["observations_osm"]["roof:levels"]="0"
        self.assertIsNone(roof_dormer(f,l,s,"gable",2.85,5.45,spec,p)[3])

    def test_occupied_cantilever_has_positive_area_beyond_lower_wall(self):
        f=Footprint("fixture",[(0,0),(12,0),(12,10),(0,10)])
        s,l,front,p,mods,omitted,m=stepped(f,adler.BY_ID["cantilever_villa"],2,7.,(),3701,[])
        c=m["cantilever"]
        self.assertIsNotNone(c)
        self.assertGreater(c["occupied_cantilever_area_m2"],2.)
        self.assertAlmostEqual(Polygon(m["upper_ring"]).difference(Polygon(c["lower_ring"])).area,c["occupied_cantilever_area_m2"],places=6)
        self.assertTrue(any(x.role=="soffit" for x in s.surfaces))
        base=[Polygon([s.vertices[i][:2] for i in x.vertices]) for x in s.surfaces if x.role=="base"]
        self.assertAlmostEqual(unary_union(base).symmetric_difference(f.polygon()).area,0.,places=6)

    def test_transverse_gable_reaches_facade_and_keeps_roof_union(self):
        f=Footprint("fixture",[(0,0),(14,0),(14,9),(0,9)])
        a=adler.BY_ID["gable_cottage"]
        l,_,p=adler.plan(f,a,2,5.7,(),3701)
        s=triangulate_roof(profile_roof(f,5.7,2.7,"gable"))
        shell,m=cross_gable(f,l,s,"gable",5.7,8.4,dict(archetype=a.id,geo={"observations_osm":{}}),p)
        self.assertIsNotNone(m)
        roofs=[Polygon([shell.vertices[i][:2] for i in x.vertices]) for x in shell.surfaces if x.role=="roof"]
        self.assertAlmostEqual(unary_union(roofs).symmetric_difference(f.polygon()).area,0.,places=5)
        self.assertAlmostEqual(sum(q.area for q in roofs),f.polygon().area,places=5)
        self.assertAlmostEqual(max(v[2] for v in shell.vertices),8.4)
        wall_id=m["facade"].replace(":facade:",":wall:")
        self.assertEqual(len(next(x for x in shell.surfaces if x.id==wall_id).vertices),3)
        self.assertEqual(len(next(x for x in shell.surfaces if x.id==wall_id+":body").vertices),4)
        l2,_=attic_glazing(f,l,shell,"gable",5.7,8.4,{},p)
        self.assertTrue(any(o.floor==2 for fc in l2.facades if fc.id==m["facade"] for o in fc.openings))
    def test_terrace_wing_is_occupied_and_inside_ground_envelope(self):
        f=Footprint("fixture",[(0,0),(14,0),(14,10),(0,10)])
        s,l,front,p,mods,omitted,m=stepped(f,adler.BY_ID["terrace_house"],3,9.,(),3701,[])
        self.assertIsNotNone(m["wing"])
        self.assertGreater(m["wing"]["area_m2"],2.)
        self.assertTrue(f.polygon().buffer(1e-7).covers(Polygon(m["wing"]["ring"])))
        self.assertTrue(Polygon(m["upper_ring"]).buffer(1e-7).covers(Polygon(m["wing"]["ring"])))

    def test_occupied_annex_partitions_roof_and_preserves_crest(self):
        from stage35.house_massing import annex_house
        f=Footprint("annex-fixture",[(0,0),(14,0),(14,10),(0,10)])
        a=adler.BY_ID["plastered_hip"]
        result=annex_house(f,a,2,5.8,8.1,(),3701,[])
        self.assertIsNotNone(result)
        shell,layout,_,_,modules,_,m=result
        roofs=[Polygon([shell.vertices[i][:2] for i in s.vertices]) for s in shell.surfaces if s.role=="roof"]
        self.assertAlmostEqual(unary_union(roofs).symmetric_difference(f.polygon()).area,0.,places=5)
        self.assertAlmostEqual(sum(q.area for q in roofs),f.polygon().area,places=5)
        self.assertAlmostEqual(max(v[2] for v in shell.vertices),8.1)
        self.assertGreaterEqual(m["area_m2"],10)
        self.assertTrue(any(x["id"].endswith(":annex_eave") for x in modules))
        self.assertGreaterEqual(m["drain_count"],1)
        self.assertEqual(sum(x["kind"]=="downpipe" for x in modules),sum(x["kind"]=="gutter_connector" for x in modules))
        self.assertTrue(any(o.floor==1 for fc in layout.facades for o in fc.openings))
        self.assertIsNone(annex_house(f,a,2,5.8,8.1,((0,0),),3701,[]))

    def test_existing_annex_glazing_conversion_keeps_footprint(self):
        from stage35.house_massing import annex_house
        f=Footprint("veranda-fixture",[(0,0),(14,0),(14,10),(0,10)])
        a=adler.BY_ID["plastered_hip"]
        result=annex_house(f,a,2,5.8,8.1,(),3701,[],{"phase":"partial_renewal"})
        self.assertIsNotNone(result)
        shell,layout,_,_,_,_,m=result
        g=m["glazed_veranda"]
        self.assertIsNotNone(g)
        windows=[o for fc in layout.facades if fc.id==g["facade"] for o in fc.openings if o.id in g["openings"]]
        self.assertGreaterEqual(len(windows),2)
        self.assertTrue(all(o.z+o.height<=m["lower_top_m"]-m["roof_rise_m"]-.10 for o in windows))
        base=[Polygon([shell.vertices[i][:2] for i in s.vertices]) for s in shell.surfaces if s.role=="base"]
        self.assertAlmostEqual(unary_union(base).symmetric_difference(f.polygon()).area,0.,places=5)

    def test_occupied_bay_has_separate_roof_and_glazing(self):
        from stage35.house_massing import annex_house
        f=Footprint("bay-fixture",[(0,0),(16,0),(16,12),(0,12)])
        a=adler.BY_ID["plastered_hip"]
        result=annex_house(f,a,2,5.8,8.1,(),3701,[],{"phase":"partial_renewal"})
        self.assertIsNotNone(result)
        shell,layout,_,_,_,_,m=result
        bay=m["occupied_bay"]
        self.assertIsNotNone(bay)
        patch=Polygon(bay["ring"])
        self.assertGreaterEqual(patch.area,2.1)
        self.assertTrue(f.polygon().buffer(1e-7).covers(patch))
        roofs=[Polygon([shell.vertices[i][:2] for i in s.vertices]) for s in shell.surfaces if s.role=="roof"]
        self.assertAlmostEqual(unary_union(roofs).symmetric_difference(f.polygon()).area,0.,places=5)
        self.assertAlmostEqual(sum(q.area for q in roofs),f.polygon().area,places=5)
        self.assertTrue(any(o.floor==1 for fc in layout.facades if fc.id in bay["facades"] for o in fc.openings))
