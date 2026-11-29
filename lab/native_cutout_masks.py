"""Shared Stage17/antenna masks, standalone native runtime DDS + Blender PNG."""
from pathlib import Path
import argparse, json, struct, hashlib, sys
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'src'))
from native_geometry_helpers import N,GRID,SIZE,TYPES

RGB={"roof":(70,73,75),"balcony":(65,49,42),"lattice":(85,89,92)}

def pattern(kind,n,editor_recovery=False):
    # Original analytic repeatable masks. Supersample to retain thin strokes
    # at base resolution; vertical axis is clamped, horizontal axis repeats.
    s=n*4
    x,y=np.meshgrid((np.arange(s)+.5)/s,1-(np.arange(s)+.5)/s)
    def periodic(u):return np.abs((u+.5)%1-.5)
    if kind=="roof":
        post=.041 if editor_recovery else .018
        rail=.032 if editor_recovery else .020
        m=(periodic(x)<post/2.4)|(np.abs(y-.53)<rail)|(np.abs(y-.974)<rail)
    elif kind=="balcony":
        m=(periodic(3*x+.12*np.sin(2*np.pi*y))<.055)|(y<.045)|(y>.955)
    else:
        m=(periodic(x)<.035)|(periodic(x+4*y)<.035)|(periodic(x-4*y)<.035)|(periodic(4*y)<.035)
    a=m.reshape(n,4,n,4).mean(axis=(1,3))
    rgba=np.empty((n,n,4),np.uint8);rgba[:,:,:3]=RGB[kind]
    rgba[:,:,3]=np.rint(255*a).astype(np.uint8)
    return rgba

def mip_chain(rgba,correct):
    # Coverage-preservation experiment: global scalar per mip chosen by
    # bisection; algorithm class described by Castano / DirectXTex.
    # Unscaled box-filter pyramid is shared by both lanes. Do not feed
    # rescaled alpha into the next level. Quantization limits tiny levels.
    target=float((rgba[:,:,3]>=128).mean())
    a=rgba[:,:,3].astype(float)/255
    rows=[rgba.copy()];metrics=[dict(size=len(a),coverage=target,scale=1.)]
    while len(a)>1:
        n=len(a)//2;a=a.reshape(n,2,n,2).mean(axis=(1,3))
        def cov(k):return float((np.rint(np.clip(a*k,0,1)*255)>=128).mean())
        lo,hi=0.,64.
        for _ in range(24):
            mid=(lo+hi)/2
            if cov(mid)<target:lo=mid
            else:hi=mid
        k=min((1.,lo,hi),key=lambda q:(abs(cov(q)-target),abs(q-1))) if correct else 1.
        t=np.empty((n,n,4),np.uint8);t[:,:,:3]=rgba[0,0,:3]
        t[:,:,3]=np.rint(np.clip(a*k,0,1)*255).astype(np.uint8)
        rows.append(t);metrics.append(dict(size=n,coverage=cov(k),scale=k))
    return rows,metrics


def atlas(editor_recovery=False):
    out=Image.new("RGBA",(SIZE,SIZE),(116,117,115,0))
    for k,(name,w,h) in enumerate(TYPES):
        scale=3;im=Image.new("RGBA",(N*scale,N*scale),(120,120,117,0));d=ImageDraw.Draw(im)
        def line(points,width,color):
            # Preserve fine highlight widths, enlarge structural steel silhouettes.
            gain=1.65 if editor_recovery and k<4 and width>1.5 else 1.
            d.line([(round(x*scale),round(y*scale)) for x,y in points],fill=color,width=max(1,round(width*scale*gain)))
        steel=(126,130,130,255);dark=(66,69,67,255);bright=(190,194,191,255)
        if k<4:
            line([(127,248),(127,17 if k==1 else 40)],4,dark)
            line([(126,248),(126,18 if k==1 else 40)],1.2,bright)
            if k in (0,3):
                line([(32,88),(224,64)],4,steel)
                for j in range(7):
                    x=43+j*25;y=87-j*3
                    l=43-j*3
                    line([(x-8,y-l),(x+8,y+l)],3.3,steel)
                    line([(x-8,y-l),(x+8,y+l)],.85,bright)
                if k==3:
                    line([(35,143),(218,130)],3.5,dark)
                    for j in range(5):
                        x=52+j*37;y=141-j*3
                        line([(x-5,y-23),(x+6,y+23)],3,steel)
            elif k==1:
                line([(57,84),(198,84)],3,steel)
                line([(127,54),(127,15)],2.8,bright)
                for x in (74,179):line([(127,107),(x,84)],2,dark)
            else:
                pts=[(127+53*np.cos(j*2*np.pi/24),83+40*np.sin(j*2*np.pi/24)) for j in range(25)]
                line(pts,4,steel);line([(127,123),(127,44)],3,dark)
            line([(127,201),(109,245)],2.8,dark)
        else:
            # Offset reflector with baked concave gradient, rolled rim and
            # feed arm. Wall bracket reaches the left edge of the card.
            line([(7,162),(43,162),(80,140)],8,dark)
            line([(7,158),(43,158),(80,137)],2.2,steel)
            a=np.asarray(im).copy()
            yy,xx=np.mgrid[0:N*scale,0:N*scale]/scale
            # Oblique elliptical reflector rather than an icon circle.
            ang=(-.24 if k%2==0 else -.10)
            dx=xx-145;dy=yy-121
            X=dx*np.cos(ang)+dy*np.sin(ang);Y=-dx*np.sin(ang)+dy*np.cos(ang)
            rx=(80,67,78,62)[k-4];ry=(99,98,94,83)[k-4]
            rr=np.sqrt((X/rx)**2+(Y/ry)**2)
            inside=rr<=1
            base=np.array([(211,213,208),(138,146,147),(193,187,172),(224,224,219)][k-4],float)
            tint=.88+.16*(Y/ry)+.07*np.cos(np.minimum(rr,1)*np.pi)-.13*np.exp(-((rr-.96)/.045)**2)
            if k==6:tint-=.08*(.5+.5*np.sin(xx*.19+yy*.08))*np.clip(Y/ry+.4,0,1)
            rgb=np.uint8(np.clip(base[None,None,:]*tint[:,:,None],0,255))
            a[inside,:3]=rgb[inside];a[inside,3]=255
            im=Image.fromarray(a);d=ImageDraw.Draw(im)
            line([(142,193),(213,175),(226,146)],7,dark)
            line([(142,190),(213,172),(226,144)],2.8,bright)
            line([(216,144),(238,139)],12,(116,120,119,255))
            line([(219,140),(233,137)],2.4,(186,189,184,255))
        im=im.resize((N,N),Image.Resampling.LANCZOS)
        out.paste(im,((k%GRID)*N,(k//GRID)*N))
    a=np.asarray(out).copy()
    # RGB padding for filtering at alpha edges. Work separately per tile.
    for k in range(len(TYPES)):
        i,j=divmod(k,GRID);q=a[i*N:(i+1)*N,j*N:(j+1)*N]
        valid=q[:,:,3]>=128
        # The color of transparent padding is neutral metal, not black.
        q[~valid,:3]=np.median(q[valid,:3],axis=0).astype(np.uint8)
        assert .005<valid.mean()<.65
    return a



def dds(path,rows):
    # Legacy uncompressed BGRA8 DDS with an explicit mip chain.
    # Native UV uses V down; invert source rows to retain the exported V-up layout.
    n=len(rows[0]);flags=0x1|0x2|0x4|0x8|0x1000|0x20000
    header=[124,flags,n,n,n*4,0,len(rows)]+[0]*11+[32,0x41,0,32,0xff0000,0xff00,0xff,0xff000000,0x1000|0x8|0x400000,0,0,0,0]
    assert len(header)==31
    path.write_bytes(b'DDS '+struct.pack('<31I',*header)+b''.join(np.ascontiguousarray(q[::-1,:,[2,1,0,3]]).tobytes() for q in rows))
    np.testing.assert_array_equal(np.asarray(Image.open(path).convert("RGBA")),rows[0][::-1])

def antenna_mips(a,editor_recovery=False):
    if editor_recovery:
        # Preserve coverage independently per atlas cell, not a global multiplier
        # that lets a filled dish dominate a very thin rooftop antenna.
        pyramids={}
        for k in range(len(TYPES)):
            y,x=divmod(k,GRID)
            pyramids[k]=mip_chain(a[y*N:(y+1)*N,x*N:(x+1)*N],True)[0]
        rows=[a]
        for level in range(1,len(next(iter(pyramids.values())))):
            s=N>>level;q=np.zeros((GRID*s,GRID*s,4),np.uint8)
            q[:,:,:3]=[116,117,115]
            for k,levels in pyramids.items():
                y,x=divmod(k,GRID);q[y*s:(y+1)*s,x*s:(x+1)*s]=levels[level]
            rows.append(q)
        while len(rows[-1])>1:
            n=len(rows[-1])//2
            rows.append(np.asarray(Image.fromarray(rows[-1]).resize((n,n),Image.Resampling.BOX)).copy())
        return rows
    rows=[a]
    while len(rows[-1])>1:
        n=len(rows[-1])//2
        q=np.asarray(Image.fromarray(rows[-1]).resize((n,n),Image.Resampling.BOX)).copy()
        rows.append(q)
    return rows

def main(out,editor_recovery=False):
    out.mkdir(parents=True,exist_ok=True)
    stats={}
    for kind in ("roof","balcony","antenna"):
        base=atlas(editor_recovery) if kind=="antenna" else pattern(kind,512,editor_recovery)
        rows=antenna_mips(base,editor_recovery) if kind=="antenna" else mip_chain(base,True)[0]
        png=out/("pcg_cutout_"+kind+".png");Image.fromarray(base).save(png)
        path=out/("pcg_cutout_"+kind+".dds");dds(path,rows)
        stats[kind]=dict(size=len(base),mips=len(rows),coverage=float((base[:,:,3]>=128).mean()),
                         dds_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        assert 0<stats[kind]["coverage"]<1
    (out/"cutout_masks.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--editor-recovery",action="store_true");a=p.parse_args();main(a.out,a.editor_recovery)
