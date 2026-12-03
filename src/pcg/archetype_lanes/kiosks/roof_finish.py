"""Fixed full-roof PBR bake; original procedural artwork, not photo copying.

One UV per roof (0..1), detail in physical scale. Albedo is sRGB;
surface RGB is tangent-space normal in texture (right/down) axes, A roughness.
The drain/patch/roll layout is an inferred, plausible fixed reconstruction.
"""
from math import sqrt, exp
from random import Random
from PIL import Image, ImageDraw, ImageFilter

SIZE=(1024,768)

def _noise(rng,size,w,h,blur=0):
    im=Image.new("L",(w,h));im.putdata([rng.randrange(256) for _ in range(w*h)])
    im=im.resize(size,Image.Resampling.BICUBIC)
    return im.filter(ImageFilter.GaussianBlur(blur)) if blur else im

def _clip(x):return max(0,min(255,round(x)))

def bake(family,size=SIZE):
    if family not in ("K01","K02"):raise ValueError("roof family")
    old=family=="K02";w,h=size
    # Width and depth in metres, same bounds as the mesh's normalized UV.
    wm,hm=(3.64,2.44) if old else (3.85,2.83)
    r=Random(801274 if old else 801145)
    large=_noise(r,size,8,6,8).load()
    medium=_noise(r,size,34,24,1.3).load()
    fine=_noise(r,size,240,176,.45).load()
    grain=_noise(r,size,w,h,0).load()
    # Roll boundaries follow the Y direction; staggered end laps.
    seams=(.24,.50,.76) if old else (.25,.5,.75)
    ends=(.37,.61,.44,.68) if old else (.43,.64,.49,.68)
    roll_tone=(-3,5,-6,3) if old else (-3,2,-1,1)
    patch=Image.new("L",size);d=ImageDraw.Draw(patch)
    def polygon(coords,value):d.polygon([(round(x*w),round(y*h)) for x,y in coords],fill=value)
    if old:
        polygon(((.12,.17),(.37,.16),(.375,.33),(.145,.345)),172)
        polygon(((.61,.59),(.85,.60),(.86,.81),(.63,.815)),240)
        polygon(((.42,.09),(.51,.086),(.525,.19),(.43,.20)),111)
    else:
        # Factory penetration reinforcement around rear drain, no repairs.
        polygon(((.69,.025),(.81,.025),(.82,.115),(.68,.115)),145)
    patch_edge=patch.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(5)).load()
    patch=patch.load()
    albedo=Image.new("RGB",size);ap=albedo.load()
    height=Image.new("L",size);hp=height.load()
    rough=Image.new("L",size);rp=rough.load()
    drain_x=.214 if old else .75 # atlas V=0 at rear, geometry y positive
    base=(73,71,68) if old else (76,79,80)
    for y in range(h):
        v=(y+.5)/h
        for x in range(w):
            u=(x+.5)/w
            l=(large[x,y]-128)/128
            m=(medium[x,y]-128)/128
            n=(fine[x,y]-128)/128
            g=(grain[x,y]-128)/128
            edge=min(u*wm,(1-u)*wm,v*hm,(1-v)*hm)
            roll=sum(u>s for s in seams)
            seam=min([abs(u-s)*wm for s in seams]+[abs(v-ends[roll])*hm])
            lap=exp(-((seam/.014)**2))
            tar=exp(-((seam/.0065)**2))
            dry=max(0,l+.12)
            # Filth collects at perimeter and low rear corners, with dark
            # runoff from joints, not an even repeated grunge stencil.
            edge_dirt=exp(-edge/(.10 if old else .065))*(.55+.45*max(0,m))
            pool=exp(-(((u-drain_x)/(.14 if old else .095))**2+((v-.055)/(.14 if old else .09))**2))
            corner=exp(-((u*wm/.38)**2+(v*hm/.37)**2)) + exp(-(((1-u)*wm/.48)**2+(v*hm/.40)**2))
            grime=(11 if old else 5)*edge_dirt+(13 if old else 7)*pool+(6 if old else 2)*corner
            # A few dry sun-bleached islands; subdued mineral/granule texture.
            p=patch[x,y]/255;pe=patch_edge[x,y]/255
            delta=(10 if old else 5)*l+(5 if old else 3)*m+(8 if old else 6)*n+4*g+roll_tone[roll]
            delta+=dry*(8 if old else 3)-grime-8*tar+3*lap+(p*7 if old else -p*4)-pe*10
            # A metal drip edge is baked as a narrow band to preserve the
            # top silhouette/color in Far, where physical flashing is absent.
            band=.055 if old else .045
            if edge<band:
                rgb=(104,101,94) if old else (112,121,125)
                vv=delta*.45-5*edge_dirt
                ap[x,y]=tuple(_clip(c+vv) for c in rgb)
            else:
                ap[x,y]=tuple(_clip(c+delta+(grime*.13 if i==0 else -grime*.10 if i==2 else 0)) for i,c in enumerate(base))
            # 8mm full encoded height; rolled laps, repaired seams, mineral grit.
            hp[x,y]=_clip(110+14*l+9*m+17*n+9*g+63*lap+10*p+24*pe)
            rp[x,y]=_clip((217 if old else 199)+12*l+13*n+8*g-24*pool+9*edge_dirt+10*pe)
            if edge<band:rp[x,y]=_clip((174 if old else 133)+10*m+5*n)
    # Central differences in metres, down-Y texture convention. No sRGB.
    surface=Image.new("RGBA",size);sp=surface.load()
    hs=.008/255
    for y in range(h):
        ym=max(0,y-1);yp=min(h-1,y+1)
        for x in range(w):
            xm=max(0,x-1);xp=min(w-1,x+1)
            nx=-(hp[xp,y]-hp[xm,y])*hs/max((xp-xm)*wm/w,1e-8)
            ny=-(hp[x,yp]-hp[x,ym])*hs/max((yp-ym)*hm/h,1e-8)
            q=1/sqrt(nx*nx+ny*ny+1)
            sp[x,y]=(_clip((nx*q*.5+.5)*255),_clip((ny*q*.5+.5)*255),_clip((q*.5+.5)*255),rp[x,y])
    return albedo,surface
