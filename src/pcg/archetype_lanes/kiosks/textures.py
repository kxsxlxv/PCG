"""Original frozen procedural surface images, no owner photo data or branding."""
from PIL import Image,ImageDraw,ImageFilter
from random import Random
from math import sin,pi
from .geometry import MATERIALS

def wood(size=512):
    rng=Random(80211)
    im=Image.new("RGB",(size,size));pix=im.load()
    # Six slats per metric repeat; long grain runs along V. No high-contrast noise.
    boards=[rng.uniform(-12,9) for _ in range(6)]
    phases=[rng.uniform(0,2*pi) for _ in range(18)]
    for x in range(size):
        board=min(5,x*6//size);seam=(x*6)%size
        fine=sin(x*.41+phases[x%18])*2
        for y in range(size):
            val=boards[board]+fine+3*sin(x*.13+1.5*sin(y*.018))+rng.uniform(-2,2)
            if seam<9: val-=18
            pix[x,y]=tuple(int(max(0,min(255,c+val))) for c in (134,91,64))
    return im

def clamp(v): return max(0,min(255,round(v)))
def mix(c,d,a):return tuple(clamp(x*(1-a)+y*a) for x,y in zip(c,d))
def shade(c,k):return tuple(clamp(x*k) for x in c)
def display(size=512):
    rng=Random(80212);scale=2;W,H=size*2*scale,size*scale
    im=Image.new("RGB",(W,H));px=im.load()
    for y in range(H):
        yy=y%(H//4);v=.55+.4*min(1,yy/(H//4*.90))
        for x in range(W):
            val=rng.uniform(-1.8,1.8)+1.4*sin(x*.008)
            px[x,y]=tuple(clamp(k*v+val) for k in (46,42,37))
    d=ImageDraw.Draw(im)
    colors=((209,205,175),(224,192,82),(158,55,41),(63,125,76),(43,100,145),(192,137,73),(215,205,189),(152,72,94),(107,149,164),(121,73,41))
    for shelf in range(4):
        y=(shelf+1)*H//4-26
        # Slight shelf depth: rear surface, front fascia, paper price tags.
        d.rectangle((0,y+4,W,y+14),fill=(85,79,70))
        d.rectangle((0,y+15,W,y+21),fill=(113,109,97))
        d.line((0,y+15,W,y+15),fill=(151,146,131),width=2)
        x=13
        while x<W-28:
            kind=rng.choice(("box","box","bottle","bottle","bag","can"))
            w=rng.randrange(35,85);h=rng.randrange(95,190)
            if kind=="can":h=rng.randrange(72,117);w=rng.randrange(34,53)
            if kind=="bottle":w=rng.randrange(26,48);h=rng.randrange(120,191)
            if kind=="bag":w=rng.randrange(48,98);h=rng.randrange(85,164)
            c=rng.choice(colors)
            n=rng.choice((1,1,2,2,3))
            for k in range(n):
                if x+w>W-10:break
                y0=y-h; x1=x+w
                # Contact shadow and slight vertical shading on product.
                d.ellipse((x-4,y-6,x1+7,y+4),fill=(23,22,20))
                mask=Image.new("L",(w,h));m=ImageDraw.Draw(mask)
                if kind=="bottle":
                    nw=max(8,w//3); cap=h//10; body=h//4
                    m.polygon([(w//2-nw//2,cap),(w//2+nw//2,cap),(w//2+nw//2,body//2),(w-2,body),(w-2,h-3),(2,h-3),(2,body),(w//2-nw//2,body//2)],fill=255)
                    m.rounded_rectangle((w//2-nw//2,0,w//2+nw//2,cap+2),radius=2,fill=255)
                elif kind=="bag":
                    m.polygon([(2,3),(w-3,0),(w-8,h//7),(w-1,h-9),(w-6,h-1),(4,h-1),(0,h-10),(6,h//6)],fill=255)
                elif kind=="can":m.rounded_rectangle((1,1,w-2,h-2),radius=6,fill=255)
                else:m.rectangle((0,0,w-1,h-1),fill=255)
                p=Image.new("RGB",(w,h));a=p.load()
                for iy in range(h):
                    for ix in range(w):
                        edge=0.68+.35*sin(pi*ix/max(1,w-1))
                        if kind=="box":edge=.96 if ix>w*.16 else .69
                        if kind=="bag":edge+=.06*sin(ix*.3+iy*.055)
                        if kind=="bottle" and iy<h*.11:base=shade(c,.52)
                        elif kind=="bottle" and (iy<h*.37 or iy>h*.89):base=mix(c,(54,66,64),.5)
                        else:base=c
                        a[ix,iy]=shade(base,edge+.015*rng.uniform(-1,1))
                pd=ImageDraw.Draw(p)
                if kind=="can":
                    pd.ellipse((1,1,w-2,9),fill=(156,151,141));pd.rectangle((2,h-6,w-3,h-2),fill=(122,119,112))
                # Label graphics, tiny lines and block markings rather than logos.
                ly=int(h*(.42 if kind=="bottle" else .16));lh=max(21,int(h*.42))
                contrast=mix(c,(242,230,198),.64);dark=shade(c,.4)
                pad=max(4,w//9);pw=w-2*pad
                pd.rectangle((pad,ly,pad+pw,ly+lh),fill=contrast)
                pd.rectangle((pad,ly,pad+pw,ly+max(4,lh//5)),fill=dark)
                pd.ellipse((pad+pw*.15,ly+lh*.31,pad+pw*.66,ly+lh*.71),fill=mix(c,contrast,.23))
                for j in range(3):
                    start=pad+int(pw*.12);end=start+int(pw*rng.uniform(.36,.78))
                    pd.line((start,ly+int(lh*.75)+j*3,end,ly+int(lh*.75)+j*3),fill=shade(contrast,.56),width=1)
                if kind=="bag":pd.line((3,5,w-4,5),fill=shade(c,1.15),width=2)
                # Thin specular seam on plastic/foil, not a baked glass reflection.
                if kind in ("bottle","can","bag"):pd.line((max(3,w//8),int(h*.17),max(3,w//8),int(h*.79)),fill=shade(c,1.25),width=2)
                im.paste(p,(x,y0),mask)
                d.rectangle((x+3,y+16,min(x+w-3,x+26),y+20),fill=(221,217,199))
                x+=w+rng.randrange(3,9)
            x+=rng.randrange(3,15)
    return im.resize((size*2,size),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(.12))

def paint(material,size=256):
    hexcolor=MATERIALS[material][0];base=tuple(int(hexcolor[i:i+2],16) for i in (0,2,4))
    rng=Random(80213+sum(map(ord,material)));im=Image.new("RGB",(size,size));px=im.load()
    for x in range(size):
        streak=sin(x*.16)+.5*sin(x*.043)
        for y in range(size):
            delta=rng.uniform(-2,2)+streak*(1.8 if material.startswith("k02") else .7)
            px[x,y]=tuple(round(max(0,min(255,c+delta))) for c in base)
    return im


def far_glass():
    im=display()
    tint=Image.new("RGB",im.size,(68,83,87))
    # The native R5 matched-camera matrix showed a severe brightness jump
    # from Near/Lite to Far. Retain the same display and lighter glass veil.
    return Image.blend(im,tint,.25).filter(ImageFilter.GaussianBlur(1.2))
