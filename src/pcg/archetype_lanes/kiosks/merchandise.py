"""Frozen, label-independent product layout shared by mesh and atlas."""
from dataclasses import dataclass
from random import Random

WIDTH, HEIGHT = 2048, 1024
COLORS=((215,203,161),(218,181,62),(163,57,46),(67,129,83),(43,104,155),
        (191,137,75),(222,216,201),(150,72,94),(105,151,164),(113,77,49),
        (224,140,85),(92,113,56),(181,186,192),(53,75,112))
# bottom-to-top normalized height and width. Half-width relative to silhouette.
PROFILES={
    "box": ((0,1),(1,1)),
    "can": ((0,.87),(.10,1),(.91,1),(1,.87)),
    "bottle": ((0,1),(.68,1),(.83,.38),(1,.38)),
    "bag": ((0,.80),(.16,1),(.86,.83),(1,.91)),
}
@dataclass(frozen=True)
class Item:
    bay: int
    row: int
    x: int
    bottom: int
    width: int
    height: int
    kind: str
    color: tuple
    style: int
    depth: float
    setback: float
    serial: int

def layout():
    rng=Random(8021217)
    items=[]
    for bay in range(2):
        for row in range(4):
            # Dense but irregular groups of different packaging silhouettes.
            specs=[]
            for group in range(6):
                kind=rng.choice(("box","box","can","bottle","bottle","bag"))
                w=rng.randint(59,89) if kind in ("box","bag") else rng.randint(40,63)
                h=rng.randint(112,201) if kind in ("box","bag") else rng.randint(82,126) if kind=="can" else rng.randint(145,211)
                color=rng.choice(COLORS);style=rng.randrange(5);n=1 if group in (1,4) else 2
                for j in range(n):
                    specs.append((kind,w,h,color,style))
            span=WIDTH//2;gap=7
            scale=(span-30-gap*(len(specs)-1))/sum(q[1] for q in specs)
            x=bay*span+15
            for kind,w,h,color,style in specs:
                w=round(w*scale)
                items.append(Item(bay,row,x,(row+1)*HEIGHT//4-22,w,h,kind,color,style,
                                  round(rng.uniform(.041,.084),3),round(rng.uniform(.057,.094),3),len(items)))
                x+=w+gap
    return tuple(items)
