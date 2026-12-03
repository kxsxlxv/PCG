"""Bounded Cyrillic glyph texture generator. No OS font dependency at runtime.

Pinned 128px coverage masks derived from audited Liberation Sans Bold OFL font.
The original TTF stays outside the repository. Only raster masks are bundled.
"""
import base64
from functools import lru_cache
import json
from pathlib import Path
import unicodedata
import zlib
from PIL import Image

SIGNS = ("ПРЕССА", "ХЛЕБ", "МОРОЖЕНОЕ", "ОВОЩИ И ФРУКТЫ")
SIZE = (1024, 96)
PADDING = (36,8)
MAX_LENGTH = 24

@lru_cache(maxsize=1)
def glyphs():
    return json.loads(Path(__file__).with_name("kiosk_glyph_masks.json").read_text(encoding="utf8"))

def canonical_text(text):
    if not isinstance(text,str): raise ValueError("sign must be Unicode text")
    text=unicodedata.normalize("NFC",text).upper()
    # Explicit whitespace policy: regular spaces only; collapse repeated spaces.
    if any(c not in glyphs()["glyphs"] and c!=" " for c in text):
        raise ValueError("unsupported sign glyph")
    text=" ".join(text.split())
    if not text or len(text)>MAX_LENGTH: raise ValueError("empty or excessively long sign")
    return text

def sign_mask(text):
    text=canonical_text(text)
    data=glyphs()
    cursor=0;placements=[]
    for c in text:
        if c==" ":cursor+=data["space_advance"]/64;continue
        g=data["glyphs"][c]
        placements.append((round(cursor)+g["x"],g["y"],g))
        cursor+=g["advance"]/64+1.5
    minx=min(x for x,y,g in placements);maxx=max(x+g["w"] for x,y,g in placements)
    miny=min(y for x,y,g in placements);maxy=max(y+g["h"] for x,y,g in placements)
    width=maxx-minx;height=maxy-miny
    raw=Image.new("L",(width,height))
    for x,y,g in placements:
        im=Image.frombytes("L",(g["w"],g["h"]),zlib.decompress(base64.b64decode(g["mask"],validate=True)))
        # Glyph bounding boxes can overlap; max preserves coverage.
        from PIL import ImageChops
        rect=(x-minx,y-miny,x-minx+g["w"],y-miny+g["h"])
        raw.paste(ImageChops.lighter(raw.crop(rect),im),rect)
    raw=raw.crop(raw.getbbox())
    width,height=raw.size
    W,H=SIZE;px,py=PADDING
    scale=min((W-2*px)/width,(H-2*py)/height)
    if scale*height<40:raise ValueError("sign cannot fit legibly")
    w=max(1,round(width*scale));h=max(1,round(height*scale))
    scaled=raw.resize((w,h),Image.Resampling.LANCZOS)
    out=Image.new("L",SIZE)
    scaled=scaled.crop(scaled.getbbox())
    w,h=scaled.size
    out.paste(scaled,((W-w)//2,(H-h)//2))
    return out

def sign_rgba(text):
    alpha=sign_mask(text)
    # White RGB even outside coverage avoids black filtering fringes.
    im=Image.new("RGBA",SIZE,(244,242,232,255));im.putalpha(alpha)
    return im

def mip_chain(text):
    """Offline reference mip chain. Alpha is linear coverage; RGB stays fixed."""
    im=sign_rgba(text)
    yield im
    while im.size!=(1,1):
        size=tuple(max(1,x//2) for x in im.size)
        a=im.getchannel("A").resize(size,Image.Resampling.BOX)
        im=Image.new("RGBA",size,(244,242,232,255));im.putalpha(a)
        yield im
