"""CPU-only optional semantic key economy for closed balcony assemblies.
No triangle/UV/normal changes and no new shader or material role.
"""
from collections import defaultdict
from copy import deepcopy
from .occupied_export import encode,roundtrip,require

def compact_guard_cards(item):
    result=deepcopy(item);r=result["recipe"];groups=defaultdict(list);parts=[]
    for p in r["plan"]["parts"]:
        if p["kind"]=="balcony_guard_card":
            groups[p["module"].rsplit(":",1)[0]].append(p)
        else:parts.append(p)
    for k,rows in sorted(groups.items()):
        require(len(rows)==3 and {p["module"].rsplit(":",1)[1] for p in rows}=={"0","1","2"},"incomplete balcony guard")
        require(all(p["role"]=="cutout_balcony" and p["family"]=="painted_rail" for p in rows),"guard role drift")
        parts.append(dict(module=k,role="cutout_balcony",kind="balcony_guard_card_union",family="painted_rail",
                          triangles=[t for p in rows for t in p["triangles"]],
                          uv=[u for p in rows for u in p["uv"]]))
    r["plan"]["parts"]=parts
    r["keys"]=sorted((p["module"],p["role"],-1) for p in parts)
    require(len(r["keys"])==len(set(r["keys"])),"guard key alias")
    blob,_=encode(r);a=roundtrip(blob,r)
    require(a["triangles"]==item["audit"]["triangles"],"triangle drift")
    require(a["semantic_keys"]==item["audit"]["semantic_keys"]-2*len(groups),"semantic key economy")
    if not groups:require(blob==item["blob"],"untouched tier drift")
    result.update(blob=blob,audit=a)
    return result
