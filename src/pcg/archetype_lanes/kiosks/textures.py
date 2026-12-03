"""Original frozen procedural surface images, no owner photo data or branding."""
from PIL import Image,ImageDraw,ImageFilter
from random import Random
from math import sin,pi
from .geometry import MATERIALS
from .merchandise import layout, PROFILES, WIDTH, HEIGHT

def wood(size=512):
    rng=Random(80211)
    im=Image.new("RGB",(size,size));pix=im.load()
    # Six slats per metric repeat; long grain runs along V. No high-contrast noise.
    boards=[rng.uniform(-20,14) for _ in range(6)]
    phases=[rng.uniform(0,2*pi) for _ in range(18)]
    for x in range(size):
        board=min(5,x*6//size);seam=(x*6)%size
        fine=sin(x*.41+phases[x%18])*3.5
        for y in range(size):
            val=boards[board]+fine+6*sin(x*.13+1.5*sin(y*.018))+3*sin(x*.73+sin(y*.01))+rng.uniform(-2,2)
            if seam<12: val-=28
            pix[x,y]=tuple(int(max(0,min(255,c+val))) for c in (154,104,71))
    return im

def clamp(v): return max(0,min(255,round(v)))
def mix(c,d,a):return tuple(clamp(x*(1-a)+y*a) for x,y in zip(c,d))
def shade(c,k):return tuple(clamp(x*k) for x in c)
def display(size=512):
    """One original atlas for Near relief, Lite front and Far proxy.
    Artwork is synthetic non-brand graphic, with fixed product placement.
    """
    W,H=WIDTH,HEIGHT
    rng=Random(8021221)
    im=Image.new("RGB",(W,H));px=im.load()
    for y in range(H):
        yy=y%(H//4);v=.48+.48*min(1,yy/(H//4*.90))
        for x in range(W):
            n=rng.uniform(-2.3,2.3)+2*sin(x*.008)
            px[x,y]=tuple(clamp(k*v+n) for k in (48,43,37))
    d=ImageDraw.Draw(im)
    for row in range(4):
        y=(row+1)*H//4-22
        d.rectangle((0,y+1,W,y+11),fill=(78,72,63))
        d.rectangle((0,y+11,W,y+20),fill=(115,109,94))
        d.line((0,y+11,W,y+11),fill=(160,153,135),width=2)
    glyphs={
        "A":("01110","10001","10001","11111","10001","10001","10001"),
        "C":("01111","10000","10000","10000","10000","10000","01111"),
        "D":("11110","10001","10001","10001","10001","10001","11110"),
        "E":("11111","10000","10000","11110","10000","10000","11111"),
        "I":("111","010","010","010","010","010","111"),
        "J":("00111","00010","00010","00010","10010","10010","01100"),
        "K":("10001","10010","10100","11000","10100","10010","10001"),
        "N":("10001","11001","10101","10011","10001","10001","10001"),
        "O":("01110","10001","10001","10001","10001","10001","01110"),
        "S":("01111","10000","10000","01110","00001","00001","11110"),
        "T":("11111","00100","00100","00100","00100","00100","00100"),
        "U":("10001","10001","10001","10001","10001","10001","01110"),
    }
    def tiny_text(draw,xy,text,color,scale=1):
        x,y=xy
        for letter in text:
            glyph=glyphs[letter]
            for j,line in enumerate(glyph):
                for i,pixel in enumerate(line):
                    if pixel=="1":draw.rectangle((x+i*scale,y+j*scale,x+(i+1)*scale-1,y+(j+1)*scale-1),fill=color)
            x+=(len(glyph[0])+1)*scale
    for q in layout():
        x,y,w,h=q.x,q.bottom,q.width,q.height
        color=mix(q.color,(147,139,127),.12);kind=q.kind
        rr=Random(9917+q.serial)
        mask=Image.new("L",(w,h));md=ImageDraw.Draw(mask)
        shape=PROFILES[kind]
        left=[(round((w-1)*(1-wide)*.5),round((h-1)*(1-t))) for t,wide in shape]
        right=[(round((w-1)*(1+wide)*.5),round((h-1)*(1-t))) for t,wide in reversed(shape)]
        md.polygon(left+right,fill=255)
        p=Image.new("RGB",(w,h));pix=p.load()
        for j in range(h):
            for i in range(w):
                lateral=.78+.23*sin(pi*(i+.5)/w)
                if kind=="box":lateral=.92+.06*sin(i*.13)
                if kind=="bag":lateral+=.065*sin(i*.27+j*.049)+.025*sin(i*.62-j*.16)
                if kind=="bottle" and j<h*.16:base=shade(color,.56)
                elif kind=="bottle" and (j<h*.31 or j>h*.90):base=mix(color,(48,65,69),.44)
                else:base=color
                pix[i,j]=shade(base,lateral+rr.uniform(-.018,.018))
        pd=ImageDraw.Draw(p)
        pad=max(3,w//13);c1=shade(color,.46);c2=mix(color,(241,231,200),.69)
        ly=int(h*(.35 if kind=="bottle" else .12));lh=max(20,int(h*(.48 if kind=="bottle" else .73)))
        bw=w-2*pad
        # Distinct generic package designs: stripes, cream label, colored field,
        # diagonal motif or photographic-like clustered produce shapes.
        if q.style==0:
            pd.rectangle((pad,ly,w-pad,ly+lh),fill=c2)
            pd.rectangle((pad,ly,w-pad,ly+lh//4),fill=c1)
            pd.ellipse((pad+bw*.15,ly+lh*.32,pad+bw*.78,ly+lh*.66),fill=color)
        elif q.style==1:
            pd.rectangle((pad,ly,w-pad,ly+lh),fill=c1)
            pd.polygon([(pad,ly+lh*.49),(w-pad,ly+lh*.18),(w-pad,ly+lh*.38),(pad,ly+lh*.69)],fill=c2)
            pd.ellipse((w*.25,ly+lh*.38,w*.73,ly+lh*.70),fill=color)
        elif q.style==2:
            pd.rounded_rectangle((pad,ly,w-pad,ly+lh),radius=max(2,w//8),fill=c2)
            for _ in range(5):
                xx=rr.uniform(.21,.75)*w;yy=ly+rr.uniform(.34,.66)*lh;r=rr.uniform(.09,.18)*w
                pd.ellipse((xx-r,yy-r,xx+r,yy+r),fill=shade(color,rr.uniform(.66,1.1)))
            pd.rectangle((pad,ly,w-pad,ly+lh*.17),fill=c1)
        elif q.style==3:
            pd.rectangle((pad,ly,w-pad,ly+lh),fill=color)
            pd.rectangle((pad,ly+lh*.18,w-pad,ly+lh*.40),fill=c2)
            for k in range(3):
                pd.line((pad,ly+lh*(.48+k*.06),w-pad,ly+lh*(.48+k*.06)),fill=c1,width=2)
        else:
            pd.rectangle((pad,ly,w-pad,ly+lh),fill=c2)
            pd.polygon([(pad,ly),(w-pad,ly),(w-pad,ly+lh*.54),(pad,ly+lh*.29)],fill=color)
            pd.rectangle((pad+2,ly+lh*.53,w-pad-2,ly+lh*.69),fill=c1)
        # Printed packaging ornament: small typography, illustrations,
        # serial information and realistic highlight/shadow, never source logos.
        title=("TEA","JUICE","SNACK","SODA","OATS")[q.style]
        ink=(240,234,217) if q.style in (1,3) else c1
        title_width=sum(len(glyphs[c][0])+1 for c in title)
        scale=2 if title_width*2<bw-3 else 1
        tiny_text(pd,(max(pad+1,(w-title_width*scale)//2),ly+3),title,ink,scale)
        # Secondary paper ribbon and fine ingredient illustration, rather than
        # large uniformly colored geometric icons.
        oy=ly+int(lh*.50);oh=max(8,int(lh*.22))
        if q.style in (0,2,4):
            fruit=mix(color,(206,177,95),.40)
            for k in range(3):
                cx=pad+bw*(.22+.23*k);cy=oy+oh*.42+rr.uniform(-2,2);r=min(bw*.18,oh*.45)
                pd.ellipse((cx-r,cy-r,cx+r,cy+r),fill=shade(fruit,.75))
                pd.ellipse((cx-r*.78,cy-r*.86,cx+r*.65,cy+r*.62),fill=shade(fruit,1.10+rr.uniform(-.10,.10)))
                pd.ellipse((cx-r*.42,cy-r*.54,cx-r*.1,cy-r*.22),fill=mix(fruit,(251,241,211),.56))
                pd.line((cx,cy-r*.7,cx+r*.3,cy-r*1.1),fill=(71,102,55),width=2)
        else:
            for k in range(5):
                x0=pad+2+k*bw*.15
                pd.line((x0,oy,x0+bw*.10,oy+oh),fill=mix(color,c2,rr.uniform(.30,.60)),width=2)
        for line in range(5):
            yy=ly+int(lh*.77)+line*3
            if yy<h-4:pd.line((pad+2,yy,pad+max(4,int(bw*rr.uniform(.30,.78))),yy),fill=shade(c2,.57),width=1)
        if kind in ("box","bag") and h>90:
            by=h-14;bx=pad+2
            pd.rectangle((bx,by,bx+max(8,bw//3),by+8),fill=(226,222,207))
            for i in range(1,max(8,bw//3),2):
                pd.line((bx+i,by+1,bx+i,by+7),fill=(57,56,51),width=1)
        if kind=="can":
            pd.line((w*.12,3,w*.88,3),fill=(189,184,173),width=3)
            pd.line((w*.12,h-4,w*.88,h-4),fill=(133,129,121),width=3)
        elif kind=="bag":
            pd.line((w*.1,4,w*.9,4),fill=shade(color,1.16),width=2)
            pd.line((w*.12,h-4,w*.88,h-4),fill=shade(color,.55),width=2)
        elif kind=="bottle":
            pd.rectangle((w*.32,0,w*.68,h*.10),fill=shade(color,.71))
        if kind!="box":
            pd.line((max(3,w//8),int(h*.17),max(3,w//8),int(h*.78)),fill=shade(color,1.26),width=2)
        # Shelf contact and small paper price card, no real product artwork.
        d.ellipse((x-3,y-4,x+w+3,y+5),fill=(24,22,19))
        im.paste(p,(x,y-h),mask)
        d.rectangle((x+3,y+12,min(x+w-4,x+36),y+18),fill=(228,223,201))
        d.line((x+6,y+14,min(x+w-7,x+25),y+14),fill=(88,82,72))
    return im.resize((size*2,size),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(.12))

def paint(material,size=256):
    hexcolor=MATERIALS[material][0];base=tuple(int(hexcolor[i:i+2],16) for i in (0,2,4))
    rng=Random(80213+sum(map(ord,material)));im=Image.new("RGB",(size,size));px=im.load()
    old=material.startswith("k02")
    # Baked, fixed face maps. Vertical exterior faces have normalized
    # UVs with gravity-aligned V; contact dirt is localized at the bottom
    # and at actual left/right panel edges. Small trim uses the same family.
    def noise(w,h,blur=0):
        field=Image.new("L",(w,h));field.putdata([rng.randrange(256) for _ in range(w*h)])
        field=field.resize((size,size),Image.Resampling.BICUBIC)
        return field.filter(ImageFilter.GaussianBlur(blur)) if blur else field
    broad=noise(7,5,2).load();detail=noise(24,18,1).load()
    drip=noise(38,5,1).load();speck=noise(110,90,.35).load()
    chips=noise(70,68,.1).load()
    from math import exp
    trim=material.endswith("flashing")
    for x in range(size):
        u=x/(size-1)
        for y in range(size):
            v=y/(size-1)
            cloud=(broad[x,y]-128)/128
            small=(detail[x,y]-128)/128
            streak=(drip[x,y]-128)/128
            grit=(speck[x,y]-128)/128
            side=min(u,1-u);edge=min(side,v,1-v)
            vertical=exp(-side/.075)*(0.55+.45*max(0,cloud))
            contact=v**8*(.6+.6*max(0,small))
            run=max(0,streak+.17)*(.35+.65*v)*(.35+.65*max(0,cloud+.3))
            grime=(19*contact+12*vertical+14*run+5*max(0,cloud)) if old else (8*contact+5*vertical+6*run+2*max(0,cloud))
            if material.endswith("base"):grime*=1.25
            if trim:grime*=.65
            # Sparse small edge chips; never uniform full-length white lines.
            wear=0
            if edge<.038 and chips[x,y]> (184 if old else 220):
                wear=(19 if old else 13)*(1-edge/.038)*(chips[x,y]-160)/95
            delta=rng.uniform(-1.2,1.2)+(cloud*5+small*3.5+grit*2)*(1 if old else .65)-grime+wear
            px[x,y]=tuple(clamp(c+delta+(grime*.19 if i==0 else -grime*.15 if i==2 else 0)) for i,c in enumerate(base))

    return im


def far_glass():
    im=display()
    tint=Image.new("RGB",im.size,(111,130,132))
    # The native R5 matched-camera matrix showed a severe brightness jump
    # from Near/Lite to Far. Retain the same display and lighter glass veil.
    return Image.blend(im,tint,.32).filter(ImageFilter.GaussianBlur(1.2))

