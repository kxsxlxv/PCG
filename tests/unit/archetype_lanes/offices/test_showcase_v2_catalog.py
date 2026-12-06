from stage35.archetype_lanes.offices.showcase_v2_catalog import specifications,build_catalog,PALETTES
def test_finite_domain_and_cpu_catalog():
    specs=list(specifications())
    assert len(specs)==146
    assert len({s["building_id"] for s,_ in specs})==146
    r=build_catalog()
    assert r["coverage"]["finite"]==128 and r["coverage"]["boundary"]==18
    assert len(r["rows"])==146
    assert all(x["status"]=="CPU_PLAN" or x.get("reason") for x in r["rows"])
    valid=[x for x in r["rows"] if x["status"]=="CPU_PLAN"]
    assert {x["family"] for x in valid}=={"masonry_office","civic_block","modern_ribbon","glass_grid","office_stone_grid","office_glass_pavilion"}
    assert {x["palette_intent"]["glass_palette"] for x in valid}==set(PALETTES)
    assert any(x.get("P20",{}).get("added",0)>0 for x in valid)
    print("A04_SHOWCASE_CPU",r["coverage"])
