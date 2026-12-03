"""Audit archived real retail cases at plan level, not mesh/render acceptance."""
import argparse
import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, box
from pcg import adler
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design


def audit(case):
    fp=Footprint(case['building_id'],**case['footprint'])
    a=adler.BY_ID[case['archetype']]
    party=tuple(map(tuple,case['party_edges']))
    obs=[Polygon(o['exterior'],o['holes']) for o in case['obstacles']]
    args=(fp,a,case['floors'],case['eave_m'],party,case['seed'])
    p,front,_=design.plan(*args)
    old,_,_=adler.plan(*args)
    margs=(fp,p,front,a,case['seed'],case['roof'],case['eave_m'],case['observed_height'],obs)
    mods=design.attachments(*margs)
    assert p.digest()==design.plan(*args)[0].digest()
    assert mods==design.attachments(*margs)
    assert fp.digest()==p.footprint_digest
    assert len(mods)==len({m['id'] for m in mods})
    assert p.floor_levels[-1]==case['eave_m']
    faces={fc.id:fc for fc in p.facades}
    for fc in p.facades:
        assert not fc.openings or not (fc.party or fc.courtyard)
        rects=[]
        for o in fc.openings:
            assert 0<=o.u<o.u+o.width<=fc.length+1e-8
            assert 0<=o.z<o.z+o.height<=case['eave_m']+1e-8
            rects.append(box(o.u,o.z,o.u+o.width,o.z+o.height))
        assert all(x.intersection(y).area<=1e-7 for x,y in combinations(rects,2))
    placed=[]
    for m in mods:
        assert 0<=m['z']<m['Z']
        if case['observed_height']:
            assert m['Z']<=case['top_m']+1e-8
        if 'corners' in m:
            q=Polygon(m['corners'])
            if m['kind']=='retail_parapet':
                assert fp.polygon().covers(q)
            else:
                assert fp.polygon().buffer(-.35).covers(q)
        else:
            fc=faces[m['facade']]
            assert not (fc.party or fc.courtyard)
            q=Polygon([fc.point(u,0,-v)[:2] for u,v in ((m['u'],0),(m['U'],0),(m['U'],m['d1']),(m['u'],m['d1']))])
            assert q.intersection(fp.polygon()).area<=1e-6
            assert all(q.intersection(o).area<=1e-6 for o in obs)
            r=box(m['u'],m['z'],m['U'],m['Z'])
            assert all(r.intersection(box(o.u,o.z,o.u+o.width,o.z+o.height)).area<=1e-7 for o in fc.openings)
        assert q.is_valid and q.area>0
        for other,z,Z in placed:
            assert m['z']>=Z-1e-6 or m['Z']<=z+1e-6 or q.intersection(other).area<=1e-6
        placed.append((q,m['z'],m['Z']))
    assert case['roof']=='flat', 'estimate only supports flat shells'
    cap=len(constrained_delaunay_triangles(fp.polygon()).geoms)
    shell=2*cap+2*sum(len(r) for r in (fp.exterior,*fp.holes))
    estimate={'near':shell+12*len(mods),'lite':shell+12*sum(not m['secondary'] for m in mods),'far':shell}
    assert estimate['near']<=2200 and estimate['far']<=300
    def opening_stats(layout):
        openings=[o for fc in layout.facades for o in fc.openings]
        return {'count':len(openings),'area_m2':round(sum(o.width*o.height for o in openings if o.role=='window'),2)}
    return {'id':fp.building_id,'archetype':a.id,'floors':case['floors'],'area_m2':round(fp.polygon().area,2),'observed_height':case['observed_height'],'observed_roof':case['observed_roof'],'baseline_openings':opening_stats(old),'new_openings':opening_stats(p),'modules':dict(Counter(m['kind'] for m in mods)),'triangle_estimate':estimate,'layout_digest':p.digest()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases',type=Path)
    args=parser.parse_args()
    raw=args.cases.read_bytes()
    rows=[audit(c) for c in json.loads(raw) if c['use']=='retail']
    assert rows and len({r['id'] for r in rows})==len(rows)
    print(json.dumps({'source_sha256':hashlib.sha256(raw).hexdigest(),'scope':'plan only; not mesh oracle or native CI','rows':rows},indent=2))


if __name__=='__main__':
    main()
