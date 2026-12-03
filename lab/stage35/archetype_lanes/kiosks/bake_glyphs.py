"""Optional reproducibility utility. Font not bundled; never overwrite a mask silently."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import zlib
from PIL import ImageFont

SHA = "1b5f2da6f4cadce4c05b9ecebe3a6fcd374eb95ae443605e799f4c3287978939"
ALPHABET = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"

def bake(font_path, output):
    if hashlib.sha256(font_path.read_bytes()).hexdigest() != SHA:
        raise ValueError("not the pinned Liberation Sans Bold font")
    font = ImageFont.truetype(str(font_path),128)
    data = dict(source="Liberation Sans Bold / SIL OFL 1.1",sha256=SHA,px=128,
                space_advance=round(font.getlength(" ")*64),glyphs={})
    for char in ALPHABET:
        mask,(x,y)=font.getmask2(char,mode="L",anchor="ls")
        w,h=mask.size
        data["glyphs"][char]=dict(w=w,h=h,x=x,y=y,advance=round(font.getlength(char)*64),
                              mask=base64.b64encode(zlib.compress(bytes(mask),9)).decode("ascii"))
    with output.open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,separators=(",",":"))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--font",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();bake(a.font,a.output)
