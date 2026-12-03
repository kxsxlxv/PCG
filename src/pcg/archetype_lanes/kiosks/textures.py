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

def display(size=512):
    rng=Random(80212);im=Image.new("RGB",(size*2,size),(54,51,47))
    d=ImageDraw.Draw(im)
    colors=((160,156,139),(150,164,159),(172,140,102),(115,135,147),(168,174,167),(151,111,100),(200,187,153))
    # Generic packaging and shelf price strips; no category-specific product or text.
    for shelf in range(4):
        y0=shelf*size//4+14;y1=(shelf+1)*size//4-16
        x=12
        while x<size*2-22:
            w=rng.randrange(20,54);h=rng.randrange(45,94);c=colors[rng.randrange(len(colors))]
            x1=min(size*2-10,x+w);yy=max(y0,y1-h)
            d.rectangle((x,yy,x1,y1),fill=tuple(max(0,t-36) for t in c))
            d.rectangle((x+2,yy+2,x1-3,y1-4),fill=c)
            d.rectangle((x+4,yy+7,x1-5,min(y1-7,yy+21)),fill=tuple(min(255,t+18) for t in c))
            for j in range(3):
                d.line((x+5,yy+26+j*4,x1-7,yy+26+j*4),fill=(83,78,71),width=1)
            d.rectangle((x+3,y1+3,min(x1-1,x+17),y1+7),fill=(178,176,158))
            x=x1+rng.randrange(3,8)
        d.rectangle((0,y1+9,size*2,y1+14),fill=(92,91,86))
    return im.filter(ImageFilter.GaussianBlur(.4))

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
    return Image.blend(im,tint,.73).filter(ImageFilter.GaussianBlur(1.2))
