#!/usr/bin/env python3
"""Generate atlas.bin (magic GLYF1) from DejaVu Serif regular + bold.

Build-time tool only: runs on this machine, NOT part of the entry program.
The entry (main.py, pure stdlib) only reads the atlas file at runtime.

Format:
  magic      b"GLYF1"
  u32        num_glyphs
  index[]:   u32 codepoint, u8 weight (0=regular, 1=bold),
             i16 xoff, i16 yoff, u16 w, u16 h, u16 adv, u32 off, u32 len
  data:      raw grayscale bytes, w*h per glyph, concatenated
Coordinates: xoff/yoff are relative to the text anchor (left, ascender-top)
of a 72px em. adv is the advance width at 72px.
"""
import struct
import sys
from PIL import Image, ImageDraw, ImageFont

SIZE = 72
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"

CPS = list(range(32, 127)) + list(range(160, 256)) + [
    0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x20AC, 0x20B9,
]


def build(font_path, weight):
    font = ImageFont.truetype(font_path, SIZE)
    glyphs = []
    for cp in CPS:
        ch = chr(cp)
        if ch == " ":
            adv = int(round(font.getlength(ch)))
            glyphs.append((cp, weight, 0, 0, 0, 0, adv, b""))
            continue
        img = Image.new("L", (160, 160), 0)
        d = ImageDraw.Draw(img)
        d.text((10, 10), ch, font=font, fill=255)
        bbox = img.getbbox()
        if bbox is None:
            adv = int(round(font.getlength(ch)))
            glyphs.append((cp, weight, 0, 0, 0, 0, adv, b""))
            continue
        x0, y0, x1, y1 = bbox
        crop = img.crop(bbox)
        adv = int(round(font.getlength(ch)))
        glyphs.append((cp, weight, x0 - 10, y0 - 10, x1 - x0, y1 - y0, adv,
                       crop.tobytes()))
    return glyphs


def main(out_path):
    all_g = build(REG, 0) + build(BOLD, 1)
    index_fmt = struct.Struct(">IBhhHHHII")
    header = b"GLYF1" + struct.pack(">I", len(all_g))
    index_size = index_fmt.size * len(all_g)
    data_off = len(header) + index_size
    index = bytearray()
    data = bytearray()
    for cp, weight, xoff, yoff, w, h, adv, px in all_g:
        index += index_fmt.pack(cp, weight, xoff, yoff, w, h, adv,
                                data_off + len(data), len(px))
        data += px
    with open(out_path, "wb") as f:
        f.write(header)
        f.write(index)
        f.write(data)
    print(f"wrote {out_path}: {len(all_g)} glyphs, {len(header)+len(index)+len(data)} bytes")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "atlas.bin")
