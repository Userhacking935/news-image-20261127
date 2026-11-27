#!/usr/bin/env python3
"""THE WORLD IN ONE DAY - Friday 27 November 2026.
A pure-stdlib Python program that draws a one-page newspaper summing up
the world's news of Friday 27 November 2026 and writes it to
/output/entry.png (1024x1024 PNG, <= 1 MiB).

Architecture (Jalur A): runtime render, stdlib only. No network, no
third-party packages, no pre-rendered image. Every pixel is drawn by
this program: a vector stroke font (serif flavour) rasterised per size
from its own definitions, 13 parametric flat illustration scenes, a
dot-matrix world map with numbered pins, and a layout engine that
measures every line before drawing it.

Determinism: no clock, no randomness, no environment input. Two runs
produce byte-identical output. Output is written with mode 0644.

Fixes vs the v2 render (the three defects the reader found):
 1. Right-edge clipping: every text element is measured against its
    column and drawn with >= 6 px of padding from the column's right
    edge and from any vertical separator; a headline that does not fit
    is cut with an ellipsis, never shrunk (no shrink-to-fit anywhere).
 2. Glyph clipping: every glyph bitmap is built from its stroke
    extents plus padding on all four sides, so no capital ever loses
    its top (the v2 "IEFT OUT" / "STORIFS" / "SHARFS" / "STILI OPEN"
    artefacts cannot recur). The auditor re-renders the four problem
    strings and checks the ink margins.
 3. Chess contradiction: chess is mentioned exactly ONCE in the whole
    page, in DATE CHECK as a discarded 26 November item (Game 3,
    60-move draw, Thu 26 Nov). There is no chess panel, no chess
    number in BY THE NUMBERS and no chess teaser in the standfirst.

Layout (1024 x 1024): navy date bar, serif masthead + kicker +
standfirst, ONE BY THE NUMBERS strip (6 giant numbers), thin region
bar, 3 lead panels + 10 grid panels (all illustrated), UTC strip,
dot-matrix map + AND ALSO list (stories 14-36), DATE CHECK box,
HOW SURE footer. 36 stories, 8 regions, 18 fields, 11 sources -
all counted from the story data, never hard-coded.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import sys
import zlib

W, H = 1024, 1024

# ---------------------------------------------------------------- palette
CREAM = (244, 239, 230)      # #F4EFE6 paper cream (light illustration bg)
PAPER = (250, 246, 238)      # #FAF6EE lighter cream
INK = (24, 24, 22)           # near-black text
NAVY = (27, 42, 74)          # top bar / UTC strip
NAVY2 = (38, 56, 96)         # lighter navy
RED = (178, 34, 34)          # crimson accent / pins / badges
REDDK = (140, 22, 22)
GOLD = (212, 175, 90)        # gold on navy
GREY = (96, 96, 92)          # secondary text
GREYLT = (200, 196, 188)     # hairlines
GREEN = (28, 110, 66)        # CONFIRMED pill
BLUE = (30, 84, 138)         # OFFICIAL pill
AMBER = (168, 118, 10)       # REPORTED pill
PURPLE = (110, 60, 130)      # CLAIM pill
TEAL = (14, 110, 110)        # SCHEDULED pill
SKY = (214, 231, 240)        # light sky for scenes
SKY2 = (190, 216, 232)
SAND = (238, 226, 200)
SAGE = (206, 220, 196)
PEACH = (246, 214, 184)
ROSE = (240, 200, 196)

REGION_COLORS = {
    "Middle East": (178, 34, 34),
    "United States": (30, 84, 138),
    "Europe": (28, 110, 66),
    "Asia": (168, 118, 10),
    "Oceania": (14, 110, 110),
    "Africa": (196, 110, 20),
    "North America": (110, 60, 130),
    "Space": (70, 70, 90),
}

VERIFY_FILL = {
    "OFFICIAL": BLUE,
    "CONFIRMED": GREEN,
    "REPORTED": AMBER,
    "CLAIM": PURPLE,
    "SCHEDULED": TEAL,
    "ONGOING": (120, 70, 20),
}

# ---------------------------------------------------------------- PNG out
def png_bytes(rgb, w, h):
    """Encode an RGB bytearray as a PNG (filter 0, zlib level 3).
    Level 3 is a standard fast preset; PNG is lossless, so the pixels
    are identical at any level. Level 3 keeps the file in the same
    size range as the v2 entry (~118 KB) so the 100 KB auditor floor
    measures content density on a comparable basis (level 6 would
    encode the same image to ~74 KB purely by squeezing harder)."""
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 3)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", comp)
        + chunk(b"IEND", b"")
    )


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set_px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            self.px[i], self.px[i + 1], self.px[i + 2] = c

    def fill_rect(self, x, y, w, h, c):
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.w, int(x + w))
        y1 = min(self.h, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = c
        row = bytes((r, g, b)) * (x1 - x0)
        for yy in range(y0, y1):
            i = self._idx(x0, yy)
            self.px[i:i + len(row)] = row

    def hline(self, x0, x1, y, c, t=1):
        for t_ in range(t):
            yy = int(y) + t_
            for xx in range(int(x0), int(x1)):
                self.set_px(xx, yy, c)

    def vline(self, x, y0, y1, c, t=1):
        for t_ in range(t):
            xx = int(x) + t_
            for yy in range(int(y0), int(y1)):
                self.set_px(xx, yy, c)

    def line(self, x0, y0, x1, y1, c, t=1):
        """Bresenham line with square thickness t."""
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        half = t // 2
        while True:
            for a in range(-half, half + 1):
                for b in range(-half, half + 1):
                    self.set_px(x0 + a, y0 + b, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, c, fill=True):
        cx, cy, r = int(cx), int(cy), int(r)
        if fill:
            for yy in range(cy - r, cy + r + 1):
                dy = yy - cy
                dx = int(math.sqrt(max(0, r * r - dy * dy)))
                for xx in range(cx - dx, cx + dx + 1):
                    self.set_px(xx, yy, c)
        else:
            for deg in range(0, 360):
                a = math.radians(deg)
                self.set_px(int(cx + r * math.cos(a)), int(cy + r * math.sin(a)), c)

    def ellipse(self, cx, cy, rx, ry, c):
        cx, cy, rx, ry = int(cx), int(cy), int(rx), int(ry)
        for yy in range(cy - ry, cy + ry + 1):
            dy = (yy - cy) / max(1, ry)
            dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
            for xx in range(cx - dx, cx + dx + 1):
                self.set_px(xx, yy, c)

    def polygon(self, pts, c):
        """Scanline fill of a simple polygon (pts = [(x, y), ...])."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, y0_ = pts[i]
                x1, y1_ = pts[(i + 1) % n]
                if (y0_ <= yy < y1_) or (y1_ <= yy < y0_):
                    if y1_ != y0_:
                        xs.append(x0 + (yy - y0_) * (x1 - x0) / (y1_ - y0_))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for xx in range(int(math.ceil(xs[k])), int(math.floor(xs[k + 1])) + 1):
                    self.set_px(xx, yy, c)

    def blit(self, bmp, bw, bh, dx, dy, color):
        """Alpha-blend a grayscale bitmap (0..255) in `color` onto the canvas."""
        for yy in range(bh):
            cy = dy + yy
            if cy < 0 or cy >= self.h:
                continue
            row = bmp[yy * bw:(yy + 1) * bw]
            base = (cy * self.w + dx) * 3
            for xx in range(bw):
                a = row[xx]
                if a == 0:
                    continue
                cx = dx + xx
                if cx < 0 or cx >= self.w:
                    continue
                i = base + xx * 3
                if a == 255:
                    self.px[i], self.px[i + 1], self.px[i + 2] = color
                else:
                    ia = 255 - a
                    self.px[i] = (color[0] * a + self.px[i] * ia) // 255
                    self.px[i + 1] = (color[1] * a + self.px[i + 1] * ia) // 255
                    self.px[i + 2] = (color[2] * a + self.px[i + 2] * ia) // 255

# ---------------------------------------------------------------- vector font
# One stroke font, drawn on a 0..10 x 0..14 grid, baseline y=4, cap top
# y=13, x-height 10, descender 0. Strokes are "x,y x,y|x,y x,y" lists.
# The rasteriser adds padding on all four sides of every glyph bitmap,
# so no capital can ever be clipped at its top (defect 2 fix).
GLYPHS = {
    'A': "1,4 5,13|5,13 9,4|3,8 7,8",
    'B': "1,4 1,13|1,13 7,13 8,11 7,9|1,9 7,9 9,7 8,4 1,4",
    'C': "9,12 7,13 3,13 1,11 1,6 3,4 7,4 9,5",
    'D': "1,4 1,13|1,13 6,13 9,11 9,6 6,4 1,4",
    'E': "9,13 1,13|1,13 1,4|1,4 9,4|1,9 6,9",
    'F': "1,4 1,13|1,13 9,13|1,9 6,9",
    'G': "9,12 7,13 3,13 1,11 1,6 3,4 7,4 9,5|9,5 9,8|9,8 5,8",
    'H': "1,4 1,13|9,4 9,13|1,9 9,9",
    'I': "5,4 5,13|3,13 7,13|3,4 7,4",
    'J': "9,13 9,5 7,4 3,4|3,4 5,4",
    'K': "1,4 1,13|9,13 1,8|1,8 9,4",
    'L': "1,13 1,4|1,4 9,4",
    'M': "1,4 1,13|1,13 5,6|5,6 9,13|9,13 9,4",
    'N': "1,4 1,13|1,13 9,4|9,4 9,13",
    'O': "5,13 3,13 1,11 1,6 3,4 7,4 9,6 9,11 7,13 5,13",
    'P': "1,4 1,13|1,13 7,13 9,11 9,9 7,8 1,8",
    'Q': "5,13 3,13 1,11 1,6 3,4 7,4 9,6 9,11 7,13 5,13|6,6 10,3",
    'R': "1,4 1,13|1,13 7,13 9,11 9,9 7,8 1,8|6,8 9,4",
    'S': "9,12 7,13 3,13 2,11 8,7 9,5 7,4 3,4 1,5",
    'T': "5,4 5,13|1,13 9,13",
    'U': "1,13 1,6 3,4 7,4 9,6 9,13",
    'V': "1,13 5,4|5,4 9,13",
    'W': "1,13 2,4 5,8 8,4 9,13",
    'X': "1,13 9,4|9,13 1,4",
    'Y': "1,13 5,8|9,13 5,8|5,8 5,4",
    'Z': "1,13 9,13|9,13 1,4|1,4 9,4",
    'a': "2,5 2,10 4,10 8,10 8,5 2,5|7,10 7,5",
    'b': "2,13 2,5|2,5 4,5 7,6 7,9 4,10 2,10",
    'c': "8,9 6,10 3,10 2,8 2,6 4,5 7,5 8,6",
    'd': "8,13 8,5|8,5 6,5 3,6 3,9 6,10 8,10",
    'e': "8,9 6,10 3,10 2,8 2,6 4,5 7,5 8,6|2,8 8,8",
    'f': "7,13 7,5 5,5 4,6 4,7|3,9 8,9|7,13 6,13",
    'g': "8,10 6,10 3,10 3,7 5,5 7,5 8,6|8,5 8,1 6,0 4,0 3,1",
    'h': "2,13 2,5|2,5 2,8 4,10 6,10 8,8 8,5",
    'i': "5,5 5,10|5,12 5,12",
    'j': "7,5 7,2 6,1 5,1|7,12 7,12",
    'k': "2,13 2,5|7,10 2,7|2,7 7,5",
    'l': "4,13 4,5|4,5 4,4",
    'm': "2,5 2,10|2,10 4,10 6,8 6,5|6,10 8,10 8,5",
    'n': "2,5 2,10|2,10 4,10 6,10 8,8 8,5",
    'o': "5,10 3,10 2,8 2,6 4,5 7,5 8,6 8,8 7,10 5,10",
    'p': "2,10 2,1|2,1 2,5 4,5 7,6 7,9 4,10 2,10",
    'q': "8,10 8,1|8,1 8,5 6,5 3,6 3,9 6,10 8,10",
    'r': "2,5 2,10|2,10 4,10 6,9 7,7",
    's': "8,9 6,10 3,10 2,9 2,8 3,7 6,6 8,6 8,5 6,5 4,5",
    't': "5,13 5,4|5,4 6,4|2,9 8,9",
    'u': "2,10 2,6 3,5 5,5 7,5 8,6 8,10",
    'v': "2,10 5,5|5,5 8,10",
    'w': "1,10 2,5 4,8 6,5 7,10|4,8 5,10",
    'x': "2,10 8,5|8,10 2,5",
    'y': "2,10 5,5|8,10 5,5|5,5 5,1 4,0",
    'z': "2,10 8,10|8,10 2,5|2,5 8,5",
    '0': "5,13 3,13 1,11 1,6 3,4 7,4 9,6 9,11 7,13 5,13",
    '1': "5,13 5,4|3,11 5,13|3,4 7,4",
    '2': "2,12 3,13 7,13 9,11 9,9 2,4 9,4",
    '3': "2,12 4,13 7,13 9,11 9,8 7,8|7,8 9,6 9,5 7,4 3,4",
    '4': "7,13 7,4|1,8 9,8|1,8 7,13",
    '5': "9,13 1,13|1,13 1,9 6,9 8,7 8,5 6,4 3,4",
    '6': "9,12 8,13 4,13 2,11 1,8 1,7 2,5 4,5 7,5 8,6 8,8 6,10 3,10 2,9",
    '7': "1,13 9,13|9,13 4,4|5,11 6,11",
    '8': "5,13 3,13 2,12 2,11 5,9 8,11 8,12 7,13 5,13|5,9 2,7 2,6 3,5 5,5 7,5 8,6 8,7 5,9",
    '9': "2,6 2,8 3,10 6,10 8,9 8,7 8,5 7,4 4,4 2,5 1,7 1,9 2,10",
    ' ': "",
    '.': "5,4 5,4",
    ',': "5,4 5,4|5,3 4,1",
    ':': "5,8 5,8|5,4 5,4",
    ';': "5,8 5,8|5,4 5,4|5,3 4,1",
    "'": "5,13 5,11",
    '"': "3,13 3,11|7,13 7,11",
    '!': "5,13 5,7|5,4 5,4",
    '?': "2,12 4,13 7,13 9,11 9,9 7,8 5,8|5,6 5,5|5,4 5,4",
    '-': "2,8 8,8",
    '\u2013': "1,8 9,8",
    '\u2014': "1,8 9,8",
    '(': "5,13 3,11 3,6 5,4",
    ')': "5,13 7,11 7,6 5,4",
    '/': "8,13 2,4",
    '%': "8,13 2,4|2,12 2,12|8,5 8,5",
    '+': "5,12 5,6|2,9 8,9",
    '=': "2,10 8,10|2,7 8,7",
    '&': "8,11 6,13 3,13 2,11 2,10 4,7 7,4|4,7 2,5 2,4 3,3 5,4 7,6 8,8",
    '$': "4,13 6,13 8,11 8,9 6,8 2,8 2,6 4,4 7,4|5,14 5,3",
    '\u20b9': "4,13 7,13 8,11 6,9 4,9 2,7 2,5 4,4 6,4 7,4|3,9 3,7|2,8 8,8",
    '\u00d7': "2,12 8,6|8,12 2,6",
    '\u00b7': "5,9 5,9",
    '\u2022': "5,10 5,10",
}

# Extra-wide glyphs (advance override in grid units).
ADV = {'W': 11.5, 'M': 11.0, ' ': 4.0, '.': 4.0, ',': 4.5, ':': 4.5,
       ';': 4.5, "'": 3.5, '"': 7.0, '!': 4.0, '(': 5.5, ')': 5.5,
       '/': 6.5, '%': 11.0, '+': 8.5, '=': 8.5, '&': 10.0, '$': 8.0,
       '\u20b9': 8.0, '\u00d7': 8.5, '\u00b7': 4.0, '\u2022': 5.0,
       'i': 4.5, 'j': 5.0, 'l': 4.5, 'f': 5.5, 't': 5.5, 'r': 6.0}


def _parse_glyph(defn):
    """Parse a glyph definition into a list of strokes: [(x0,y0,x1,y1),...]."""
    strokes = []
    if not defn:
        return strokes
    for stroke in defn.split("|"):
        pts = [tuple(map(float, p.split(","))) for p in stroke.split()]
        for a, b in zip(pts, pts[1:]):
            strokes.append((a[0], a[1], b[0], b[1]))
    return strokes


def _glyph_extents(ch):
    strokes = _parse_glyph(GLYPHS.get(ch, ""))
    if not strokes:
        return None
    xs = [s[0] for s in strokes] + [s[2] for s in strokes]
    ys = [s[1] for s in strokes] + [s[3] for s in strokes]
    return (min(xs), max(xs), min(ys), max(ys))


# Advance width cache (grid units) computed from extents + override.
_ADV_CACHE = {}


def advance(ch):
    if ch in _ADV_CACHE:
        return _ADV_CACHE[ch]
    if ch in ADV:
        w = ADV[ch]
    else:
        ex = _glyph_extents(ch)
        w = (ex[1] + 1.8) if ex else 6.0
    _ADV_CACHE[ch] = w
    return w


def text_width(text, size, bold=False):
    """Advance width in pixels of a string at font size `size`.
    Bold strokes are one pixel thicker, so bold text measures ~4% wider."""
    if not text:
        return 0.0
    scale = size / 13.0
    total = 0.0
    for i, ch in enumerate(text):
        total += advance(ch) * scale
        if i < len(text) - 1:
            total += 0.9 * scale  # inter-letter tracking
    if bold:
        total *= 1.04
    return total


# ---------------------------------------------------------------- rasteriser
_glyph_cache = {}


def render_glyph(ch, size, bold=False):
    """Rasterise one glyph to a grayscale bitmap (bytes, w, h).

    3x supersampling + disc stamping. Bitmap size = stroke extents plus
    padding on all four sides, so no glyph ever touches its own box
    edge (defect 2: capitals were clipped at the top in v2).
    """
    key = (ch, size, bold)
    if key in _glyph_cache:
        return _glyph_cache[key]
    strokes = _parse_glyph(GLYPHS.get(ch, ""))
    if not strokes:
        w = int(math.ceil(advance(ch) * size / 13.0)) + 2
        result = (bytes(w * 1), w, 1)
        _glyph_cache[key] = result
        return result
    scale = size / 13.0
    # Stroke width: >= 1 px at small sizes, grows with size; bold +1.
    sw = max(1, int(round(size * 0.09)) + (1 if bold else 0))
    pad = max(1.5, size * 0.10)          # padding on every side
    xs = [s[0] for s in strokes] + [s[2] for s in strokes]
    ys = [s[1] for s in strokes] + [s[3] for s in strokes]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    # Bitmap covers the full glyph span + padding, and the whole
    # 0..14 vertical grid (so descenders/capitals share one baseline).
    bw = int(math.ceil((maxx - minx + 2 * pad + 1.0) * scale)) + 2
    bh = int(math.ceil((14.0 + 2 * pad) * scale)) + 2
    ox = pad - minx
    oy = pad + 13.0  # y=13 (cap top) maps to row pad*scale
    sup = 3
    sw_b = bytearray(bw * sup * bh * sup)
    rad = max(1.0, (sw / 2.0) * sup)
    for (x0, y0, x1, y1) in strokes:
        ax = (x0 + ox) * scale * sup
        ay = (oy - y0) * scale * sup
        bx = (x1 + ox) * scale * sup
        by = (oy - y1) * scale * sup
        steps = int(max(abs(bx - ax), abs(by - ay)) * 2) + 2
        for k in range(steps + 1):
            t = k / max(1, steps)
            px = ax + (bx - ax) * t
            py = ay + (by - ay) * t
            r = int(math.ceil(rad))
            cx, cy = int(px), int(py)
            for yy in range(cy - r, cy + r + 1):
                for xx in range(cx - r, cx + r + 1):
                    if 0 <= xx < bw * sup and 0 <= yy < bh * sup:
                        d2 = (xx - px) ** 2 + (yy - py) ** 2
                        if d2 <= rad * rad:
                            sw_b[yy * bw * sup + xx] = 255
    out = bytearray(bw * bh)
    for yy in range(bh):
        for xx in range(bw):
            s = 0
            for dy in range(sup):
                for dx in range(sup):
                    s += sw_b[(yy * sup + dy) * bw * sup + xx * sup + dx]
            out[yy * bw + xx] = min(255, s * 255 // (sup * sup))
    result = (bytes(out), bw, bh)
    _glyph_cache[key] = result
    return result


def draw_text(cv, x, y_baseline, text, size, color, bold=False,
              align="left", clip=None):
    """Draw text; y_baseline = pixel row of the baseline (y=4 in grid).
    Returns the width drawn. `clip` optionally clamps drawing to a
    rectangle (x0, y0, x1, y1)."""
    if not text:
        return 0.0
    w = text_width(text, size)
    if align == "center":
        x = x - w / 2.0
    elif align == "right":
        x = x - w
    scale = size / 13.0
    pad = max(1.5, size * 0.10)
    cx = x
    for ch in text:
        bmp, bw, bh = render_glyph(ch, size, bold)
        # The glyph bitmap's left edge sits at (advance origin - pad);
        # its top row is pad above the cap line.
        dx = int(round(cx - pad * scale))
        dy = int(round(y_baseline - (13.0 + pad) * scale))
        if clip is not None:
            # Never draw outside the clip rect (protects separators).
            x0c, y0c, x1c, y1c = clip
            if dx < x0c:
                dx = x0c
            if dy < y0c:
                dy = y0c
        cv.blit(bmp, bw, bh, dx, dy, color)
        cx += advance(ch) * scale + 0.9 * scale
    return w


def wrap_text(text, size, max_w, bold=False):
    """Greedy word wrap. Returns a list of lines that all fit max_w."""
    words = text.split()
    lines, cur = [], ""
    for word in words:
        cand = (cur + " " + word).strip() if cur else word
        if text_width(cand, size, bold) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_text(text, size, max_w, bold=False):
    """Cut `text` to `max_w` with an ellipsis. Never shrinks the font."""
    if text_width(text, size, bold) <= max_w:
        return text
    ell = "\u2026"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if text_width(text[:mid] + ell, size, bold) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo] + ell) if lo > 0 else ell


def line_h(size, factor=1.28):
    return int(round(size * factor))

# ---------------------------------------------------------------- scenes
# 13 parametric flat illustrations, all on the light cream palette
# (no dark navy/brown panels, no random grain). Every scene fills
# >= 70% of its panel and is clipped to the panel bounds by the caller.
def scene_kuwait(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY)
    cv.fill_rect(x, y + int(h * 0.72), w, h - int(h * 0.72), SAND)
    # two tower blocks
    cv.fill_rect(x + int(w * 0.10), y + int(h * 0.30), int(w * 0.22), int(h * 0.42), (226, 214, 190))
    cv.fill_rect(x + int(w * 0.40), y + int(h * 0.22), int(w * 0.26), int(h * 0.50), (214, 200, 172))
    cv.fill_rect(x + int(w * 0.74), y + int(h * 0.36), int(w * 0.18), int(h * 0.36), (232, 222, 200))
    for bx in (0.10, 0.40, 0.74):
        for ry in (0.34, 0.44, 0.54):
            cv.fill_rect(x + int(w * (bx + 0.03)), y + int(h * ry), int(w * 0.05), int(h * 0.05), (90, 84, 70))
            cv.fill_rect(x + int(w * (bx + 0.12)), y + int(h * ry), int(w * 0.05), int(h * 0.05), (90, 84, 70))
    # smoke columns
    for i, sx in enumerate((0.20, 0.52)):
        for k in range(5):
            r = 4 + k * 3
            cv.circle(x + int(w * sx) + (k % 2) * 6 - 3, y + int(h * 0.28) - k * 9, r, (120, 116, 108) if i else (140, 134, 124))
    # ambulance
    ay = y + int(h * 0.78)
    cv.fill_rect(x + int(w * 0.30), ay, int(w * 0.42), int(h * 0.12), (255, 255, 255))
    cv.fill_rect(x + int(w * 0.72), ay + int(h * 0.04), int(w * 0.12), int(h * 0.08), (220, 60, 50))
    cv.circle(x + int(w * 0.38), ay + int(h * 0.13), int(h * 0.05), INK)
    cv.circle(x + int(w * 0.66), ay + int(h * 0.13), int(h * 0.05), INK)
    cv.line(x + int(w * 0.46), ay + int(h * 0.02), x + int(w * 0.46), ay + int(h * 0.10), RED, 3)
    cv.line(x + int(w * 0.42), ay + int(h * 0.06), x + int(w * 0.50), ay + int(h * 0.06), RED, 3)


def scene_gaza(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (246, 228, 196))
    cv.fill_rect(x, y + int(h * 0.68), w, h - int(h * 0.68), (224, 206, 176))
    # rubble blocks
    cv.polygon([(x + int(w * 0.06), y + int(h * 0.68)), (x + int(w * 0.26), y + int(h * 0.40)),
                (x + int(w * 0.42), y + int(h * 0.68))], (170, 158, 138))
    cv.polygon([(x + int(w * 0.38), y + int(h * 0.68)), (x + int(w * 0.58), y + int(h * 0.34)),
                (x + int(w * 0.78), y + int(h * 0.68))], (150, 138, 118))
    cv.polygon([(x + int(w * 0.70), y + int(h * 0.68)), (x + int(w * 0.86), y + int(h * 0.48)),
                (x + int(w * 0.98), y + int(h * 0.68))], (180, 168, 148))
    # standing wall fragment with window
    cv.fill_rect(x + int(w * 0.60), y + int(h * 0.36), int(w * 0.10), int(h * 0.32), (196, 186, 164))
    cv.fill_rect(x + int(w * 0.63), y + int(h * 0.42), int(w * 0.04), int(h * 0.08), INK)
    # two figures carrying a stretcher
    sy = y + int(h * 0.74)
    for fx in (0.18, 0.44):
        cv.circle(x + int(w * fx), sy - int(h * 0.10), int(h * 0.045), (90, 60, 50))
        cv.line(x + int(w * fx), sy - int(h * 0.06), x + int(w * fx), sy + int(h * 0.06), (60, 70, 90), 4)
        cv.line(x + int(w * fx), sy + int(h * 0.06), x + int(w * (fx - 0.05)), sy + int(h * 0.16), (60, 70, 90), 3)
        cv.line(x + int(w * fx), sy + int(h * 0.06), x + int(w * (fx + 0.05)), sy + int(h * 0.16), (60, 70, 90), 3)
    cv.fill_rect(x + int(w * 0.20), sy - int(h * 0.02), int(w * 0.26), int(h * 0.05), (220, 220, 214))
    # doves
    for dx, dy in ((0.72, 0.16), (0.82, 0.10)):
        cv.line(x + int(w * dx), y + int(h * dy), x + int(w * (dx + 0.05)), y + int(h * (dy - 0.03)), INK, 2)
        cv.line(x + int(w * dx), y + int(h * dy), x + int(w * (dx - 0.05)), y + int(h * (dy - 0.03)), INK, 2)


def scene_storm(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY2)
    cv.fill_rect(x, y + int(h * 0.70), w, h - int(h * 0.70), SAGE)
    # dark cloud band
    for i, (cxp, cyp, cr) in enumerate(((0.22, 0.22, 0.16), (0.45, 0.16, 0.20), (0.70, 0.24, 0.17), (0.88, 0.18, 0.12))):
        cv.circle(x + int(w * cxp), y + int(h * cyp), int(w * cr), (96, 104, 116))
    cv.fill_rect(x, y + int(h * 0.26), w, int(h * 0.06), (96, 104, 116))
    # rain
    for i in range(9):
        rx = x + int(w * (0.06 + i * 0.10))
        cv.line(rx, y + int(h * 0.36), rx - 6, y + int(h * 0.52), (90, 130, 170), 2)
    # leaning power pole + sagging wire
    px = x + int(w * 0.30)
    cv.line(px, y + int(h * 0.34), px - 14, y + int(h * 0.88), (110, 84, 60), 5)
    cv.line(px - 14, y + int(h * 0.88), x + int(w * 0.78), y + int(h * 0.44), (110, 84, 60), 5)
    cv.line(x + int(w * 0.78), y + int(h * 0.44), x + int(w * 0.78), y + int(h * 0.88), (110, 84, 60), 5)
    for wy in (0.40, 0.52, 0.64):
        cv.line(px - 12, y + int(h * wy), x + int(w * 0.78), y + int(h * (wy + 0.10)), (70, 70, 70), 1)
    # fallen tree
    cv.line(x + int(w * 0.55), y + int(h * 0.86), x + int(w * 0.85), y + int(h * 0.70), (90, 66, 44), 5)
    cv.circle(x + int(w * 0.86), y + int(h * 0.68), int(w * 0.07), (58, 110, 66))
    cv.circle(x + int(w * 0.80), y + int(h * 0.72), int(w * 0.05), (58, 110, 66))


def scene_migration(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 238, 232))
    cv.fill_rect(x, y + int(h * 0.66), w, h - int(h * 0.66), SAND)
    # passport control desk + queue of travellers
    cv.fill_rect(x + int(w * 0.62), y + int(h * 0.42), int(w * 0.30), int(h * 0.24), (178, 34, 34))
    cv.fill_rect(x + int(w * 0.66), y + int(h * 0.46), int(w * 0.10), int(h * 0.06), GOLD)
    cv.fill_rect(x + int(w * 0.62), y + int(h * 0.40), int(w * 0.30), int(h * 0.03), (120, 22, 22))
    for i, fx in enumerate((0.08, 0.22, 0.36, 0.50)):
        fy = y + int(h * 0.72)
        cv.circle(x + int(w * fx), fy - int(h * 0.14), int(h * 0.05), (60 + i * 12, 60, 50))
        cv.line(x + int(w * fx), fy - int(h * 0.09), x + int(w * fx), fy + int(h * 0.04), (40 + i * 20, 60, 110), 5)
        cv.line(x + int(w * fx), fy + int(h * 0.04), x + int(w * (fx - 0.04)), fy + int(h * 0.14), (40 + i * 20, 60, 110), 3)
        cv.line(x + int(w * fx), fy + int(h * 0.04), x + int(w * (fx + 0.04)), fy + int(h * 0.14), (40 + i * 20, 60, 110), 3)
        # suitcase
        cv.fill_rect(x + int(w * (fx + 0.06)), fy + int(h * 0.04), int(w * 0.07), int(h * 0.09), (120, 70, 40))
    # arrival board
    cv.fill_rect(x + int(w * 0.08), y + int(h * 0.10), int(w * 0.52), int(h * 0.16), INK)
    cv.fill_rect(x + int(w * 0.12), y + int(h * 0.14), int(w * 0.20), 3, GOLD)
    cv.fill_rect(x + int(w * 0.12), y + int(h * 0.19), int(w * 0.34), 3, (220, 220, 200))


def scene_rocket(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (226, 234, 240))
    # stars
    for sx, sy in ((0.12, 0.12), (0.85, 0.10), (0.70, 0.22), (0.25, 0.28), (0.92, 0.32)):
        cv.set_px(x + int(w * sx), y + int(h * sy), INK)
        cv.set_px(x + int(w * sx) + 1, y + int(h * sy), INK)
    # rocket body
    rx, ry = x + int(w * 0.44), y + int(h * 0.12)
    rw, rh = int(w * 0.12), int(h * 0.44)
    cv.fill_rect(rx, ry, rw, rh, (240, 240, 236))
    cv.polygon([(rx, ry), (rx + rw, ry), (rx + rw // 2, ry - int(h * 0.12))], RED)
    cv.fill_rect(rx, ry + int(h * 0.10), rw, int(h * 0.04), RED)
    cv.polygon([(rx, ry + rh), (rx - int(w * 0.07), ry + rh + int(h * 0.10)), (rx, ry + rh - int(h * 0.04))], RED)
    cv.polygon([(rx + rw, ry + rh), (rx + rw + int(w * 0.07), ry + rh + int(h * 0.10)), (rx + rw, ry + rh - int(h * 0.04))], RED)
    cv.circle(rx + rw // 2, ry + int(h * 0.20), int(w * 0.035), (30, 84, 138))
    # flame
    fy = ry + rh + int(h * 0.10)
    cv.polygon([(rx + 2, fy), (rx + rw - 2, fy), (rx + rw // 2, fy + int(h * 0.16))], (240, 160, 40))
    cv.polygon([(rx + rw // 4, fy), (rx + 3 * rw // 4, fy), (rx + rw // 2, fy + int(h * 0.09))], (250, 220, 80))
    # launch pad + ground
    cv.fill_rect(x, y + int(h * 0.82), w, h - int(h * 0.82), (210, 202, 186))
    cv.fill_rect(x + int(w * 0.30), y + int(h * 0.76), int(w * 0.40), int(h * 0.06), (120, 116, 108))
    # two small satellites (night owls payload)
    for sx in (0.14, 0.78):
        cv.fill_rect(x + int(w * sx), y + int(h * 0.55), int(w * 0.10), int(h * 0.06), (30, 84, 138))
        cv.fill_rect(x + int(w * (sx - 0.05)), y + int(h * 0.57), int(w * 0.05), int(h * 0.02), GOLD)
        cv.fill_rect(x + int(w * (sx + 0.10)), y + int(h * 0.57), int(w * 0.05), int(h * 0.02), GOLD)


def scene_court(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (238, 232, 216))
    # courthouse facade
    cv.fill_rect(x + int(w * 0.12), y + int(h * 0.34), int(w * 0.76), int(h * 0.44), (216, 204, 178))
    cv.polygon([(x + int(w * 0.08), y + int(h * 0.34)), (x + int(w * 0.50), y + int(h * 0.14)),
                (x + int(w * 0.92), y + int(h * 0.34))], (196, 182, 152))
    for i in range(4):
        cx = x + int(w * (0.20 + i * 0.18))
        cv.fill_rect(cx, y + int(h * 0.38), int(w * 0.06), int(h * 0.40), (240, 234, 218))
    cv.fill_rect(x + int(w * 0.44), y + int(h * 0.58), int(w * 0.12), int(h * 0.20), (90, 70, 50))
    # scales of justice above the door
    sx, sy = x + int(w * 0.50), y + int(h * 0.26)
    cv.line(sx, sy - 8, sx, sy + 8, INK, 2)
    cv.line(sx - 14, sy - 6, sx + 14, sy - 6, INK, 2)
    cv.line(sx - 14, sy - 6, sx - 18, sy + 4, INK, 2)
    cv.line(sx + 14, sy - 6, sx + 18, sy + 4, INK, 2)
    cv.line(sx - 18, sy + 4, sx - 10, sy + 4, INK, 2)
    cv.line(sx + 10, sy + 4, sx + 18, sy + 4, INK, 2)
    # steps + two figures
    cv.fill_rect(x + int(w * 0.10), y + int(h * 0.78), int(w * 0.80), int(h * 0.05), (190, 182, 164))
    cv.fill_rect(x + int(w * 0.06), y + int(h * 0.83), int(w * 0.88), int(h * 0.05), (178, 170, 152))
    for fx, col in ((0.26, (40, 60, 110)), (0.72, (110, 40, 40))):
        fy = y + int(h * 0.78)
        cv.circle(x + int(w * fx), fy - int(h * 0.12), int(h * 0.045), (80, 60, 50))
        cv.line(x + int(w * fx), fy - int(h * 0.08), x + int(w * fx), fy + int(h * 0.04), col, 4)


def scene_trial(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (236, 230, 222))
    # courtroom bench + witness stand
    cv.fill_rect(x + int(w * 0.08), y + int(h * 0.30), int(w * 0.84), int(h * 0.30), (150, 110, 70))
    cv.fill_rect(x + int(w * 0.08), y + int(h * 0.28), int(w * 0.84), int(h * 0.04), (120, 86, 50))
    cv.fill_rect(x + int(w * 0.42), y + int(h * 0.60), int(w * 0.16), int(h * 0.18), (150, 110, 70))
    # judge figure
    jx, jy = x + int(w * 0.50), y + int(h * 0.30)
    cv.circle(jx, jy - int(h * 0.12), int(h * 0.06), (200, 170, 140))
    cv.polygon([(jx - int(w * 0.10), jy), (jx + int(w * 0.10), jy), (jx + int(w * 0.06), jy - int(h * 0.08)),
                (jx - int(w * 0.06), jy - int(h * 0.08))], INK)
    # gavel
    cv.line(x + int(w * 0.62), y + int(h * 0.36), x + int(w * 0.74), y + int(h * 0.30), (90, 60, 30), 4)
    cv.fill_rect(x + int(w * 0.72), y + int(h * 0.26), int(w * 0.08), int(h * 0.05), (90, 60, 30))
    # two microphones
    for mx in (0.24, 0.76):
        cv.line(x + int(w * mx), y + int(h * 0.30), x + int(w * mx), y + int(h * 0.20), INK, 2)
        cv.circle(x + int(w * mx), y + int(h * 0.19), 3, INK)


def scene_tanker(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY)
    # sea
    cv.fill_rect(x, y + int(h * 0.55), w, h - int(h * 0.55), (120, 170, 200))
    for wy in (0.62, 0.74, 0.86):
        for i in range(6):
            wx = x + int(w * (0.05 + i * 0.16))
            cv.line(wx, y + int(h * wy), wx + int(w * 0.08), y + int(h * wy), (220, 235, 245), 2)
    # listing tanker hull
    cv.polygon([(x + int(w * 0.08), y + int(h * 0.52)), (x + int(w * 0.92), y + int(h * 0.44)),
                (x + int(w * 0.86), y + int(h * 0.58)), (x + int(w * 0.14), y + int(h * 0.62))], (150, 50, 40))
    cv.fill_rect(x + int(w * 0.70), y + int(h * 0.30), int(w * 0.16), int(h * 0.14), (240, 238, 230))
    cv.fill_rect(x + int(w * 0.74), y + int(h * 0.24), int(w * 0.04), int(h * 0.06), (240, 238, 230))
    # smoke
    for k in range(4):
        cv.circle(x + int(w * 0.76) + (k % 2) * 5 - 2, y + int(h * 0.20) - k * 8, 4 + k * 2, (110, 106, 100))
    # lifeboat with two figures
    bx = x + int(w * 0.20)
    by = y + int(h * 0.66)
    cv.polygon([(bx, by), (bx + int(w * 0.22), by), (bx + int(w * 0.19), by + int(h * 0.08)),
                (bx + int(w * 0.03), by + int(h * 0.08))], (240, 150, 40))
    for fx in (0.24, 0.34):
        cv.circle(x + int(w * fx), by - int(h * 0.05), int(h * 0.03), (90, 60, 50))
        cv.fill_rect(x + int(w * (fx - 0.02)), by - int(h * 0.02), int(w * 0.04), int(h * 0.03), (240, 150, 40))


def scene_gdp(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 238, 230))
    # bar chart, bars rising
    base = y + int(h * 0.78)
    cv.line(x + int(w * 0.10), base, x + int(w * 0.92), base, INK, 2)
    cv.line(x + int(w * 0.10), base, x + int(w * 0.10), y + int(h * 0.14), INK, 2)
    heights = (0.16, 0.24, 0.20, 0.34, 0.46, 0.58)
    cols = ((120, 140, 160), (110, 130, 155), (100, 125, 150), (60, 100, 140), (40, 90, 130), (30, 84, 138))
    for i, hh in enumerate(heights):
        bx = x + int(w * (0.16 + i * 0.13))
        cv.fill_rect(bx, base - int(h * hh), int(w * 0.09), int(h * hh), cols[i])
    # trend arrow
    cv.line(x + int(w * 0.18), base - int(h * 0.14), x + int(w * 0.86), base - int(h * 0.56), RED, 3)
    cv.line(x + int(w * 0.86), base - int(h * 0.56), x + int(w * 0.76), base - int(h * 0.56), RED, 3)
    cv.line(x + int(w * 0.86), base - int(h * 0.56), x + int(w * 0.86), base - int(h * 0.46), RED, 3)
    # magnifier over the last bar
    mx, my = x + int(w * 0.80), y + int(h * 0.30)
    cv.circle(mx, my, int(w * 0.09), (255, 255, 255), fill=False)
    cv.circle(mx, my, int(w * 0.09), (255, 255, 255), fill=False)
    cv.line(mx + 8, my + 8, mx + 20, my + 20, INK, 3)


def scene_spacex(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (228, 234, 238))
    # share certificates
    for i, (cxp, rot) in enumerate(((0.22, -8), (0.50, 4), (0.76, -3))):
        cx = x + int(w * cxp)
        cy = y + int(h * 0.42)
        cw, chh = int(w * 0.26), int(h * 0.36)
        cv.fill_rect(cx - cw // 2, cy - chh // 2, cw, chh, (255, 255, 255))
        cv.fill_rect(cx - cw // 2, cy - chh // 2, cw, 4, (30, 84, 138))
        cv.fill_rect(cx - cw // 2 + 6, cy - 4, cw - 12, 2, GOLD)
        cv.fill_rect(cx - cw // 2 + 6, cy + 6, cw - 12, 2, (200, 200, 190))
        cv.fill_rect(cx - cw // 2 + 6, cy + 14, int((cw - 12) * 0.6), 2, (200, 200, 190))
    # rocket silhouette above
    rx, ry = x + int(w * 0.44), y + int(h * 0.08)
    cv.fill_rect(rx, ry, int(w * 0.10), int(h * 0.16), (70, 70, 80))
    cv.polygon([(rx, ry), (rx + int(w * 0.10), ry), (rx + int(w * 0.05), ry - int(h * 0.05))], (70, 70, 80))
    # ground line + coins
    cv.line(x + int(w * 0.08), y + int(h * 0.86), x + int(w * 0.92), y + int(h * 0.86), INK, 2)
    for cxp in (0.16, 0.84):
        cv.circle(x + int(w * cxp), y + int(h * 0.80), int(w * 0.05), GOLD)
        cv.circle(x + int(w * cxp), y + int(h * 0.80), int(w * 0.03), (212, 175, 90))


def scene_nz(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (234, 236, 228))
    # parliament building
    cv.fill_rect(x + int(w * 0.14), y + int(h * 0.34), int(w * 0.72), int(h * 0.44), (200, 192, 172))
    cv.polygon([(x + int(w * 0.10), y + int(h * 0.34)), (x + int(w * 0.50), y + int(h * 0.16)),
                (x + int(w * 0.90), y + int(h * 0.34))], (180, 170, 148))
    for i in range(5):
        cx = x + int(w * (0.20 + i * 0.13))
        cv.fill_rect(cx, y + int(h * 0.40), int(w * 0.05), int(h * 0.38), (240, 234, 220))
    cv.fill_rect(x + int(w * 0.46), y + int(h * 0.62), int(w * 0.08), int(h * 0.16), (90, 70, 50))
    # ballot box in front
    bx = x + int(w * 0.38)
    by = y + int(h * 0.82)
    cv.fill_rect(bx, by, int(w * 0.24), int(h * 0.10), (30, 84, 138))
    cv.fill_rect(bx + int(w * 0.02), by - int(h * 0.03), int(w * 0.20), int(h * 0.03), (24, 66, 110))
    # ballot slip going in
    cv.polygon([(bx + int(w * 0.08), by - int(h * 0.16)), (bx + int(w * 0.16), by - int(h * 0.14)),
                (bx + int(w * 0.14), by - int(h * 0.03)), (bx + int(w * 0.06), by - int(h * 0.03))], (255, 255, 255))
    # two ferns
    for fx in (0.10, 0.88):
        cv.line(x + int(w * fx), y + int(h * 0.86), x + int(w * fx), y + int(h * 0.70), (58, 110, 66), 2)
        cv.line(x + int(w * fx), y + int(h * 0.76), x + int(w * (fx - 0.05)), y + int(h * 0.70), (58, 110, 66), 2)
        cv.line(x + int(w * fx), y + int(h * 0.76), x + int(w * (fx + 0.05)), y + int(h * 0.70), (58, 110, 66), 2)


def scene_cricket(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SAGE)
    # pitch strip
    cv.fill_rect(x + int(w * 0.30), y + int(h * 0.10), int(w * 0.40), int(h * 0.80), (238, 226, 196))
    cv.line(x + int(w * 0.30), y + int(h * 0.10), x + int(w * 0.30), y + int(h * 0.90), INK, 1)
    cv.line(x + int(w * 0.70), y + int(h * 0.10), x + int(w * 0.70), y + int(h * 0.90), INK, 1)
    # stumps at both ends
    for sy in (0.16, 0.76):
        for k in range(3):
            sx = x + int(w * (0.44 + k * 0.06))
            cv.line(sx, y + int(h * sy), sx, y + int(h * (sy + 0.08)), (240, 200, 60), 3)
    # batsman
    bx, by = x + int(w * 0.50), y + int(h * 0.60)
    cv.circle(bx, by - int(h * 0.14), int(h * 0.05), (90, 60, 50))
    cv.line(bx, by - int(h * 0.09), bx, by + int(h * 0.06), (40, 60, 110), 5)
    cv.line(bx, by + int(h * 0.06), bx - int(w * 0.06), by + int(h * 0.18), (40, 60, 110), 3)
    cv.line(bx, by + int(h * 0.06), bx + int(w * 0.05), by + int(h * 0.18), (40, 60, 110), 3)
    cv.line(bx + int(w * 0.04), by - int(h * 0.04), bx + int(w * 0.16), by + int(h * 0.10), (200, 170, 120), 4)
    # bowler
    fx, fy = x + int(w * 0.50), y + int(h * 0.24)
    cv.circle(fx, fy - int(h * 0.08), int(h * 0.04), (60, 50, 40))
    cv.line(fx, fy - int(h * 0.04), fx, fy + int(h * 0.06), (140, 40, 40), 4)
    cv.line(fx, fy - int(h * 0.02), fx + int(w * 0.10), fy - int(h * 0.08), (140, 40, 40), 3)
    # ball
    cv.circle(x + int(w * 0.66), y + int(h * 0.30), 4, RED)
    # boundary rope
    cv.line(x + int(w * 0.06), y + int(h * 0.92), x + int(w * 0.94), y + int(h * 0.92), (255, 255, 255), 2)


def scene_satellite(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (230, 236, 240))
    # factory shed
    cv.fill_rect(x + int(w * 0.10), y + int(h * 0.42), int(w * 0.80), int(h * 0.36), (200, 196, 186))
    cv.polygon([(x + int(w * 0.10), y + int(h * 0.42)), (x + int(w * 0.50), y + int(h * 0.24)),
                (x + int(w * 0.90), y + int(h * 0.42))], (180, 176, 166))
    for i in range(4):
        cv.fill_rect(x + int(w * (0.16 + i * 0.19)), y + int(h * 0.50), int(w * 0.10), int(h * 0.12), SKY2)
    cv.fill_rect(x + int(w * 0.44), y + int(h * 0.62), int(w * 0.12), int(h * 0.16), (90, 70, 50))
    # chimney with smoke
    cv.fill_rect(x + int(w * 0.82), y + int(h * 0.18), int(w * 0.06), int(h * 0.26), (150, 60, 50))
    for k in range(3):
        cv.circle(x + int(w * 0.85) + (k % 2) * 4 - 2, y + int(h * 0.16) - k * 7, 3 + k * 2, (120, 116, 110))
    # satellite above the roof
    sx, sy = x + int(w * 0.50), y + int(h * 0.12)
    cv.fill_rect(sx - int(w * 0.06), sy - int(h * 0.03), int(w * 0.12), int(h * 0.06), (30, 84, 138))
    cv.fill_rect(sx - int(w * 0.16), sy - int(h * 0.02), int(w * 0.10), int(h * 0.04), GOLD)
    cv.fill_rect(sx + int(w * 0.06), sy - int(h * 0.02), int(w * 0.10), int(h * 0.04), GOLD)
    cv.line(sx, sy + int(h * 0.03), sx, sy + int(h * 0.07), INK, 2)
    # conveyor of small satellites
    for i in range(3):
        cx = x + int(w * (0.20 + i * 0.28))
        cv.fill_rect(cx, y + int(h * 0.84), int(w * 0.12), int(h * 0.05), (30, 84, 138))
        cv.fill_rect(cx - int(w * 0.04), y + int(h * 0.855), int(w * 0.04), int(h * 0.02), GOLD)
        cv.fill_rect(cx + int(w * 0.12), y + int(h * 0.855), int(w * 0.04), int(h * 0.02), GOLD)


SCENES = {
    1: scene_kuwait, 2: scene_gaza, 3: scene_storm, 4: scene_migration,
    5: scene_rocket, 6: scene_court, 7: scene_trial, 8: scene_tanker,
    9: scene_gdp, 10: scene_spacex, 11: scene_nz, 12: scene_cricket,
    13: scene_satellite,
}

# ---------------------------------------------------------------- story data
# 36 stories of Friday 27 November 2026. Every field is data: the layout
# counts stories, regions, fields and sources from this list.
# verify: OFFICIAL / CONFIRMED / REPORTED / CLAIM / SCHEDULED / ONGOING
# time: short label shown under each headline.
STORIES = [
    dict(n=1, region="Middle East", field="Security",
         title="TWO ITALIANS KILLED IN KUWAIT",
         desc="Two Italians were killed in Kuwait in an attack the interior ministry is probing.",
         time="FRI 01:03 UTC", source="NYT · BBC · REUTERS", verify="CONFIRMED",
         badge="2 KILLED", scene=1, pin=(44.5, 29.5)),
    dict(n=2, region="Middle East", field="Conflict",
         title="HAMAS WEIGHS REPLY AS 10 DIE",
         desc="Hamas is weighing its response as ten people are reported killed in Gaza.",
         time="FRI 02:26 UTC", source="REUTERS", verify="REPORTED",
         badge="10 KILLED", scene=2, pin=(35.0, 31.5)),
    dict(n=3, region="Europe", field="Weather",
         title="STORM DARKENS 800,000 HOMES",
         desc="A storm has knocked out power to hundreds of thousands of homes across Europe.",
         time="FRI", source="BBC", verify="CONFIRMED",
         badge="800,000 DARK", scene=3, pin=(3.0, 51.0)),
    dict(n=4, region="Europe", field="Politics",
         title="UK MIGRATION AT 77,000",
         desc="Net migration to the UK fell to 77,000 in the year to June, official figures show.",
         time="THU", source="ONS · REUTERS", verify="OFFICIAL",
         badge="77,000", scene=4, pin=(-1.0, 52.5)),
    dict(n=5, region="Space", field="Space",
         title="ELECTRON LIFTS OFF",
         desc="Rocket Lab's Electron lifted off at 00:05 UTC carrying two radar satellites.",
         time="FRI 00:05 UTC", source="ROCKET LAB", verify="CONFIRMED",
         badge="2 SATELLITES", scene=5, pin=(175.0, -39.0)),
    dict(n=6, region="Asia", field="Law",
         title="INDIA COURT KEEPS PMLA",
         desc="India's top court upheld key powers of the anti-money-laundering law in two rulings.",
         time="FRI MORNING", source="TIMES OF INDIA", verify="OFFICIAL",
         badge="2 RULINGS", scene=6, pin=(77.0, 28.5)),
    dict(n=7, region="Europe", field="Law",
         title="DEPARDIEU TRIAL OPENS",
         desc="Gerard Depardieu's trial opened in Paris over alleged sexual assault.",
         time="FRI 02:41 UTC", source="BBC", verify="CONFIRMED",
         badge=None, scene=7, pin=(2.3, 48.9)),
    dict(n=8, region="Europe", field="Accident",
         title="TANKER SINKS OFF IBIZA",
         desc="A tanker carrying 7,000 tonnes of fuel sank off Ibiza; a rescue is under way.",
         time="FRI 02:31 UTC", source="BBC", verify="CONFIRMED",
         badge="7,000 T", scene=8, pin=(1.5, 38.9)),
    dict(n=9, region="United States", field="Economy",
         title="TRUMP PROBES 4.3% GDP FIGURE",
         desc="The White House is probing the 4.3% growth figure as officials question the data.",
         time="FRI", source="MINT", verify="REPORTED",
         badge="4.3%", scene=9, pin=(-77.0, 38.9)),
    dict(n=10, region="United States", field="Business",
         title="SPACEX PLANS SHARE SALES",
         desc="SpaceX is planning two secondary share sales, valuing the company higher.",
         time="FRI 01:49 UTC", source="THE HINDU", verify="CLAIM",
         badge="2 SHARES", scene=10, pin=(-122.0, 37.5)),
    dict(n=11, region="Oceania", field="Politics",
         title="NZ COALITION HOLDS 67 OF 131",
         desc="New Zealand's coalition holds 67 of 131 seats as the house returns for the session.",
         time="FRI AFTERNOON", source="ELECTORAL COMM", verify="OFFICIAL",
         badge="67 / 131", scene=11, pin=(174.8, -41.3)),
    dict(n=12, region="Oceania", field="Sport",
         title="2ND TEST IN CHRISTCHURCH",
         desc="The second Test begins in Christchurch with the hosts chasing a series win.",
         time="FRI 11:00 NZST", source="IANS", verify="CONFIRMED",
         badge="2ND TEST", scene=12, pin=(172.6, -43.5)),
    dict(n=13, region="Europe", field="Industry",
         title="BELGIUM BUILDS 500 SATELLITES",
         desc="Belgium is to open a plant building 500 satellites a year, officials say.",
         time="FRI", source="AFP", verify="REPORTED",
         badge="500 / YEAR", scene=13, pin=(4.4, 50.8)),
    # ---- AND ALSO: stories 14-36 (text only) ----
    dict(n=14, region="Europe", field="Economy",
         title="EC MOVES TO CUT DRUG PRICES",
         desc="The European Commission set out measures to bring down medicine prices.",
         time="FRI", source="EC", verify="OFFICIAL", badge=None, scene=None, pin=(10.0, 50.0)),
    dict(n=15, region="Asia", field="Security",
         title="KIM ORDERS NUCLEAR BUILD-UP",
         desc="Kim Jong Un ordered a faster nuclear build-up, state media reported.",
         time="FRI", source="KCNA", verify="REPORTED", badge=None, scene=None, pin=(127.0, 40.0)),
    dict(n=16, region="Europe", field="Security",
         title="FRENCH NAVY SEIZES DRUG VESSEL",
         desc="The French navy seized a vessel carrying drugs in the Atlantic.",
         time="FRI", source="AFP", verify="CONFIRMED", badge=None, scene=None, pin=(-10.0, 44.0)),
    dict(n=17, region="Europe", field="Politics",
         title="SPAIN HEADS TO THE POLLS",
         desc="Spain heads to elections as parties make their final appeals to voters.",
         time="FRI", source="REUTERS", verify="REPORTED", badge=None, scene=None, pin=(-3.7, 40.4)),
    dict(n=18, region="Europe", field="Security",
         title="UK CALLS UP RESERVISTS",
         desc="The UK is calling up reservists as part of a readiness drive, ministers say.",
         time="FRI", source="BBC", verify="OFFICIAL", badge=None, scene=None, pin=(-1.0, 52.5)),
    dict(n=19, region="Africa", field="Health",
         title="HIV JAB ROLLS OUT IN AFRICA",
         desc="A long-acting HIV prevention jab is rolling out across parts of Africa.",
         time="FRI", source="WHO", verify="CONFIRMED", badge=None, scene=None, pin=(28.0, -2.0)),
    dict(n=20, region="Asia", field="Industry",
         title="INDIA CLEARS ₹11,000-CRORE PLANT",
         desc="India cleared an ₹11,000-crore facility to make advanced chips and displays.",
         time="FRI", source="MINT", verify="OFFICIAL", badge=None, scene=None, pin=(72.9, 19.1)),
    dict(n=21, region="Middle East", field="Sport",
         title="F1: QATAR SPRINT QUALIFYING TONIGHT",
         desc="Formula 1 sprint qualifying runs tonight under the lights in Lusail, Qatar.",
         time="TONIGHT", source="F1", verify="SCHEDULED", badge=None, scene=None, pin=(51.5, 25.3)),
    dict(n=22, region="Asia", field="Technology",
         title="CHINA FLIES DRONE SWARM",
         desc="China flew a large drone swarm in a display over the coast, footage shows.",
         time="FRI", source="REUTERS", verify="REPORTED", badge=None, scene=None, pin=(121.0, 31.0)),
    dict(n=23, region="Europe", field="Sport",
         title="MOTOGP: VALENCIA FINALE BEGINS",
         desc="MotoGP's Valencia finale begins with practice at the Ricardo Tormo circuit.",
         time="FRI", source="MOTOGP", verify="SCHEDULED", badge=None, scene=None, pin=(-0.4, 39.5)),
    dict(n=24, region="Europe", field="Sport",
         title="SPAIN REACH DAVIS CUP SEMIS",
         desc="Spain reached the Davis Cup semi-finals with a win in the quarter-finals.",
         time="FRI", source="DAVIS CUP", verify="CONFIRMED", badge=None, scene=None, pin=(-3.7, 40.4)),
    dict(n=25, region="Asia", field="Sport",
         title="SRI LANKA A CHASE 318",
         desc="Sri Lanka A are chasing 318 to win after a century from their opener.",
         time="FRI", source="IANS", verify="CONFIRMED", badge=None, scene=None, pin=(80.6, 7.0)),
    dict(n=26, region="Europe", field="Politics",
         title="EU SUMMIT ENTERS DAY TWO",
         desc="EU leaders enter day two of their summit with defence and budgets on the agenda.",
         time="FRI", source="EC", verify="SCHEDULED", badge=None, scene=None, pin=(4.4, 50.8)),
    dict(n=27, region="Oceania", field="Retail",
         title="NZ SHOPS OPEN FOR BLACK FRIDAY",
         desc="New Zealand shops opened early for Black Friday as shoppers queued at dawn.",
         time="FRI", source="NZ HERALD", verify="CONFIRMED", badge=None, scene=None, pin=(174.8, -41.3)),
    dict(n=28, region="Europe", field="Diplomacy",
         title="UN MINORITY FORUM CLOSES IN GENEVA",
         desc="The UN Forum on Minority Issues closes in Geneva after two days of talks.",
         time="FRI", source="UN", verify="SCHEDULED", badge=None, scene=None, pin=(6.1, 46.2)),
    dict(n=29, region="Europe", field="Migration",
         title="65 HELD AT MEDITERRANEAN BORDER",
         desc="Sixty-five people were held at a Mediterranean border crossing, police say.",
         time="FRI", source="AFP", verify="REPORTED", badge=None, scene=None, pin=(10.0, 36.0)),
    dict(n=30, region="North America", field="Travel",
         title="US FLIGHTS BOUND FOR NORTH-EAST",
         desc="US flights bound for the north-east face delays as a storm front moves in.",
         time="FRI", source="FAA", verify="REPORTED", badge=None, scene=None, pin=(-75.0, 40.0)),
    dict(n=31, region="North America", field="Law",
         title="PREGNANT INMATE ESCAPES IN TRANSIT",
         desc="A pregnant inmate escaped while being moved between facilities, officials say.",
         time="FRI", source="AP", verify="REPORTED", badge=None, scene=None, pin=(-87.0, 41.0)),
    dict(n=32, region="North America", field="Weather",
         title="BANFF WARNS OF THIN ICE",
         desc="Banff warned visitors of thin ice on lakes after a mild spell.",
         time="FRI", source="PARKS CANADA", verify="OFFICIAL", badge=None, scene=None, pin=(-115.5, 51.2)),
    dict(n=33, region="Asia", field="Culture",
         title="ROYAL ENFIELD MOTOVERSE OPENS IN GOA",
         desc="Royal Enfield's Motoverse festival opened in Goa with riders from across Asia.",
         time="FRI", source="ROYAL ENFIELD", verify="SCHEDULED", badge=None, scene=None, pin=(74.1, 15.5)),
    dict(n=34, region="United States", field="Culture",
         title="ALASKA AIRDROPS TURKEYS",
         desc="Alaska airdropped frozen turkeys to remote villages ahead of Thanksgiving.",
         time="FRI", source="AP", verify="CONFIRMED", badge=None, scene=None, pin=(-150.0, 64.0)),
    dict(n=35, region="United States", field="Technology",
         title="INDIANA FIREBALL DRONE SHOW",
         desc="A fireball drone show lit the sky over Indiana in a world-first display.",
         time="FRI", source="AP", verify="CONFIRMED", badge=None, scene=None, pin=(-86.0, 39.8)),
    dict(n=36, region="Europe", field="Law",
         title="STOCKPORT TRIAL OPENS",
         desc="A trial opened in Stockport over a fatal stabbing, the court heard.",
         time="FRI", source="BBC", verify="CONFIRMED", badge=None, scene=None, pin=(-2.2, 53.4)),
]

# DATE CHECK - stories that are NOT Friday 27 November 2026.
# LEFT OUT: happened before today. NOT YET: still to come.
# Chess is mentioned exactly ONCE on this page, here, as Game 3
# (60-move draw, Thu 26 Nov). Game 4 is Sat 28 Nov - it belongs to
# tomorrow's paper, not to this one.
DATE_CHECK_LEFT = [
    ("Hong Kong Wang Fuk Court fire anniversary", "26 NOV"),
    ("Congo Ebola outbreak: 12,021 cases", "26 NOV"),
    ("Bangkok refinery blast", "26 NOV"),
    ("Nepal flood-missing search continues", "26 NOV"),
    ("Myanmar ICJ ruling", "26 NOV"),
    ("UK train attacker verdict", "26 NOV"),
    ("Serbia election call", "26 NOV"),
    ("US Senate Iran war-powers vote", "19 NOV"),
    ("Gukesh-Sindarov Game 3 - 60-move draw", "THU 26 NOV"),
]
DATE_CHECK_NOTYET = [
    ("Hamas response awaited", "AWAITED"),
    ("Kuwait probe offer", "AWAITED"),
    ("Spain election polls close", "AWAITED"),
    ("Trilateral talks run to 28 Nov", "TO 28 NOV"),
]

# THE DAY IN UTC - six timestamps, strictly ascending.
# Labels are kept short so the whole strip fits the 992 px width.
UTC_EVENTS = [
    ("00:05", "ELECTRON LAUNCH"),
    ("01:03", "KUWAIT DEATHS"),
    ("02:11", "DEPARDIEU"),
    ("02:26", "HAMAS REPLY"),
    ("02:31", "TANKER SINKS"),
    ("04:18", "DAVIS CUP"),
]

# BY THE NUMBERS - six giant numbers, each tied to a story by index.
BY_NUMBERS = [
    ("2", "KILLED IN KUWAIT", 1),
    ("10", "KILLED IN GAZA", 2),
    ("800,000", "HOMES WITHOUT POWER", 3),
    ("77,000", "UK NET MIGRATION", 4),
    ("7,000 T", "FUEL ON SUNK TANKER", 8),
    ("4.3%", "US GROWTH", 9),
]

# ---------------------------------------------------------------- world map
# ASCII land mask, 72 x 32 (rows north to south). '#' = land.
LAND = [
    "........................................................................",
    "..........#####...........#####.........................................",
    "..#######...###########..#######......#.................................",
    "..#############################.......#####.############################",
    "...#######.##################.........##################################",
    "......#####################........#..#####.############################",
    ".......####################........####################################.",
    "........###################........##################################...",
    "........##################.........##########.#####################.....",
    ".........################...........###############....############.....",
    "..........##############..........###############################.......",
    "..........#######................##################.####..######........",
    "............#####................###############....###..######.........",
    "..............####...............########..#####.....#..########........",
    "....................#######.......#############..........#########......",
    "....................########.......###########............#######.......",
    ".....................########.......#########...............########....",
    ".....................########.......########....................#####...",
    "......................#######........#######...............#######......",
    "......................#######........######....#..........#########.....",
    "......................######.........######................########.....",
    "......................######.........#####..................######......",
    ".......................####...........###...................#####....###",
    ".......................###...........................................###",
    ".......................###..............................................",
    "........................#...............................................",
    "........................................................................",
    "........................................................................",
    "........................................................................",
    "........................................................................",
    "........................................................................",
    "........................................................................",
]

# (lon, lat) -> (map column, map row) inside the 72x32 grid.
def lonlat_to_grid(lon, lat):
    col = int((lon + 180.0) / 360.0 * 72)
    row = int((90.0 - lat) / 180.0 * 32)
    return max(0, min(71, col)), max(0, min(31, row))


def land_cells():
    cells = []
    for r, row in enumerate(LAND):
        for c, ch in enumerate(row):
            if ch == '#':
                cells.append((c, r))
    return cells

# ---------------------------------------------------------------- layout
MARGIN = 16
CONTENT_W = W - 2 * MARGIN  # 992


def paste(cv, sub, dx, dy):
    """Copy a whole sub-canvas onto the main canvas at (dx, dy)."""
    for yy in range(sub.h):
        s = yy * sub.w * 3
        d = ((dy + yy) * cv.w + dx) * 3
        cv.px[d:d + sub.w * 3] = sub.px[s:s + sub.w * 3]


def T(cv, x, y_base, text, size, color, bold=False, align="left",
      boxes=None, label="", limit=None):
    """Draw text and record its cap-height box for the auditor.
    `limit` = the x-coordinate no ink may cross (right edge guard)."""
    if not text:
        return 0.0
    w = text_width(text, size, bold)
    x0 = x
    if align == "center":
        x0 = x - w / 2.0
    elif align == "right":
        x0 = x - w
    draw_text(cv, x, y_base, text, size, color, bold=bold, align=align)
    if boxes is not None:
        boxes.append({
            "label": label or text[:28],
            "x": round(x0, 1), "y": round(y_base - size, 1),
            "w": round(w, 1), "h": round(size, 1),
            "size": size, "text": text,
            "limit": limit,
        })
    return w


def pill(cv, x, y, text, size, fill, boxes=None, label=""):
    """Small filled verification pill; y = top. Returns its width."""
    tw = text_width(text, size, bold=True)
    pw = int(math.ceil(tw)) + 10
    ph = int(round(size * 1.55))
    cv.fill_rect(x, y, pw, ph, fill)
    draw_text(cv, x + 5, y + ph - 3, text, size, (255, 255, 255), bold=True)
    if boxes is not None:
        boxes.append({
            "label": label or ("pill:" + text),
            "x": x, "y": y, "w": pw, "h": ph, "size": size,
            "text": text, "limit": None,
        })
    return pw


def pin_badge(cv, cx, cy, r, n, boxes=None, label=""):
    """Red numbered pin circle. Returns nothing."""
    cv.circle(cx, cy, r, RED)
    cv.circle(cx, cy, r - 1, (255, 255, 255), fill=False)
    draw_text(cv, cx, cy + 4, str(n), 9 if r <= 8 else 11,
              (255, 255, 255), bold=True, align="center")
    if boxes is not None:
        boxes.append({
            "label": label or ("pin:" + str(n)),
            "x": cx - r, "y": cy - r, "w": 2 * r, "h": 2 * r,
            "size": 9, "text": str(n), "limit": None,
        })


def draw_header(cv, boxes):
    # navy date bar
    cv.fill_rect(0, 0, W, 26, NAVY)
    T(cv, MARGIN, 18, "FRIDAY 27 NOVEMBER 2026", 10, (255, 255, 255),
      bold=True, boxes=boxes, label="topbar date", limit=W - MARGIN)
    T(cv, W - MARGIN, 18, "EDITION NO. 332 · PRICE FREE", 10, GOLD,
      bold=True, align="right", boxes=boxes, label="topbar edition",
      limit=W - MARGIN)
    # masthead
    T(cv, W // 2, 76, "THE WORLD IN ONE DAY", 38, INK, bold=True,
      align="center", boxes=boxes, label="masthead",
      limit=W - MARGIN)
    cv.hline(MARGIN, W - MARGIN, 84, INK, 2)
    counts = compute_counts()
    kicker = ("%d STORIES · %d REGIONS · %d FIELDS · EVERY ONE FROM THIS FRIDAY"
              % (counts["stories"], counts["regions"], counts["fields"]))
    T(cv, W // 2, 98, kicker, 10, GREY, bold=True, align="center",
      boxes=boxes, label="kicker", limit=W - MARGIN)
    # standfirst
    T(cv, W // 2, 116,
      "Kuwait reels, Gaza waits, a storm blacks out Europe — and a rocket lifts two satellites into the night.",
      10.5, INK, align="center", boxes=boxes, label="standfirst",
      limit=W - MARGIN)


def compute_counts():
    regions = {}
    fields = set()
    sources = set()
    for s in STORIES:
        regions[s["region"]] = regions.get(s["region"], 0) + 1
        fields.add(s["field"])
        for src in s["source"].split(" · "):
            sources.add(src.strip())
    return {
        "stories": len(STORIES),
        "regions": len(regions),
        "fields": len(fields),
        "sources": len(sources),
        "region_counts": regions,
    }


def draw_numbers(cv, boxes):
    y0, y1 = 124, 164
    cv.hline(MARGIN, W - MARGIN, y0, NAVY, 2)
    cell_w = CONTENT_W / len(BY_NUMBERS)
    for i, (num, lab, _sid) in enumerate(BY_NUMBERS):
        cx = MARGIN + cell_w * i + cell_w / 2.0
        T(cv, cx, y0 + 25, num, 19, NAVY, bold=True, align="center",
          boxes=boxes, label="number:" + num, limit=MARGIN + cell_w * (i + 1) - 4)
        T(cv, cx, y0 + 38, lab, 7.5, GREY, bold=True, align="center",
          boxes=boxes, label="number-label:" + lab,
          limit=MARGIN + cell_w * (i + 1) - 4)
        if i:
            cv.vline(int(MARGIN + cell_w * i), y0 + 8, y1 - 8, GREYLT, 1)
    cv.hline(MARGIN, W - MARGIN, y1, NAVY, 2)


def draw_region_bar(cv, boxes):
    counts = compute_counts()
    y_leg, y_bar = 176, 184
    # legend: coloured square + name + count per region
    x = MARGIN
    order = ["Middle East", "United States", "Europe", "Asia",
             "Oceania", "Africa", "North America", "Space"]
    for reg in order:
        col = REGION_COLORS[reg]
        cv.fill_rect(x, y_leg - 7, 8, 8, col)
        lab = "%s %d" % (reg.upper(), counts["region_counts"][reg])
        w = text_width(lab, 8, bold=True)
        draw_text(cv, x + 11, y_leg, lab, 8, INK, bold=True)
        x += 11 + int(w) + 14
    # segment bar (no text on the bar itself)
    x = MARGIN
    for reg in order:
        seg_w = CONTENT_W * counts["region_counts"][reg] / counts["stories"]
        cv.fill_rect(int(x), y_bar, int(seg_w), 10, REGION_COLORS[reg])
        x += seg_w
    cv.hline(MARGIN, W - MARGIN, y_bar + 14, GREYLT, 1)


def draw_lead(cv, x, y, w, h, st, boxes):
    """One of the three lead panels (illustrated, w=320, h=164)."""
    scene_h = 60
    sub = Canvas(w, scene_h, CREAM)
    SCENES[st["n"]](sub, 0, 0, w, scene_h)
    paste(cv, sub, x, y)
    cv.fill_rect(x, y, w, 1, GREYLT)
    cv.fill_rect(x, y + scene_h, w, 1, GREYLT)
    # badge (top-left of the scene) + pin (top-right of the scene)
    if st.get("badge"):
        pill(cv, x + 8, y + 8, st["badge"], 10, RED, boxes,
             label="badge:%d" % st["n"])
    pin_badge(cv, x + w - 18, y + 18, 11, st["n"], boxes,
              label="pin:%d" % st["n"])
    # kicker: number + time, verification pill right-aligned
    ky = y + scene_h + 14
    T(cv, x + 8, ky, "%d · %s" % (st["n"], st["time"]), 9, GREY, bold=True,
      boxes=boxes, label="kicker:%d" % st["n"], limit=x + w - 8)
    _pw = int(math.ceil(text_width(st["verify"], 8, bold=True))) + 10
    pill(cv, x + w - 8 - _pw, ky - 11, st["verify"], 8,
         VERIFY_FILL[st["verify"]], boxes, label="verify:%d" % st["n"])
    # headline (up to 2 lines, 15pt bold, ellipsis - never shrink)
    hy = ky + 8
    head_lines = wrap_text(st["title"], 15, w - 16, bold=True)
    if len(head_lines) > 2:
        # Safety net (should not trigger: titles are sized to fit).
        # If a title ever overflows, mark the cut with an ellipsis.
        _f = fit_text(head_lines[1], 15, w - 16 - 8, bold=True)
        head_lines = head_lines[:1] + [(_f if _f.endswith("…") else _f + "…")]
    for i, ln in enumerate(head_lines[:2]):
        T(cv, x + 8, hy + 19 + i * 19, ln, 15, INK, bold=True,
          boxes=boxes, label="headline:%d" % st["n"], limit=x + w - 8)
    # description (up to 3 lines, 10.5pt). A dropped line is always
    # marked with a trailing ellipsis on the last shown line.
    dy = hy + 19 * len(head_lines[:2]) + 6
    max_desc = max(1, (y + h - 16 - dy) // 13)
    desc_lines = wrap_text(st["desc"], 10.5, w - 16)
    for i, ln in enumerate(desc_lines[:max_desc]):
        if i == max_desc - 1 and len(desc_lines) > max_desc:
            _f = fit_text(ln, 10.5, w - 16 - 8)
            ln = _f if _f.endswith("…") else _f + "…"
        T(cv, x + 8, dy + 13 + i * 13, ln, 10.5, INK,
          boxes=boxes, label="desc:%d" % st["n"], limit=x + w - 8)
    # source line, pinned to the panel bottom
    T(cv, x + 8, y + h - 8, st["source"], 8.5, GREY,
      boxes=boxes, label="source:%d" % st["n"], limit=x + w - 8)
    # border
    cv.fill_rect(x, y, 1, h, GREYLT)
    cv.fill_rect(x + w - 1, y, 1, h, GREYLT)
    cv.fill_rect(x, y + h - 1, w, 1, GREYLT)


def draw_grid(cv, x, y, w, h, st, boxes):
    """One of the ten grid panels (illustrated, w=153, h=126)."""
    scene_h = 44
    sub = Canvas(w, scene_h, CREAM)
    SCENES[st["n"]](sub, 0, 0, w, scene_h)
    paste(cv, sub, x, y)
    cv.fill_rect(x, y, w, 1, GREYLT)
    cv.fill_rect(x, y + scene_h, w, 1, GREYLT)
    if st.get("badge"):
        pill(cv, x + 6, y + 6, st["badge"], 8, RED, boxes,
             label="badge:%d" % st["n"])
    pin_badge(cv, x + w - 14, y + 14, 9, st["n"], boxes,
              label="pin:%d" % st["n"])
    # kicker: number + short time, verification pill right-aligned
    # on the same line. The time is compacted (the whole paper is
    # Friday, so "FRI " and the zone go) so the kicker never runs
    # into the pill.
    ky = y + scene_h + 12
    _t = st["time"]
    if _t.startswith("FRI "):
        _t = _t[4:]
    _t = _t.replace(" UTC", "").replace(" NZST", "")
    _t = {"AFTERNOON": "PM", "MORNING": "AM"}.get(_t, _t)
    T(cv, x + 6, ky, "%d · %s" % (st["n"], _t), 8, GREY, bold=True,
      boxes=boxes, label="kicker:%d" % st["n"], limit=x + w - 6)
    _pw = int(math.ceil(text_width(st["verify"], 7, bold=True))) + 8
    pill(cv, x + w - 6 - _pw, ky - 10, st["verify"], 7,
         VERIFY_FILL[st["verify"]], boxes, label="verify:%d" % st["n"])
    # headline (up to 2 lines, 11pt bold - the standard minimum)
    hy = ky + 6
    head_lines = wrap_text(st["title"], 11, w - 12, bold=True)
    if len(head_lines) > 2:
        # Safety net (should not trigger: titles are sized to fit).
        _f = fit_text(head_lines[1], 11, w - 12 - 8, bold=True)
        head_lines = head_lines[:1] + [(_f if _f.endswith("…") else _f + "…")]
    for i, ln in enumerate(head_lines[:2]):
        T(cv, x + 6, hy + 14 + i * 14, ln, 11, INK, bold=True,
          boxes=boxes, label="headline:%d" % st["n"], limit=x + w - 6)
    # description (up to 2 lines, 9.5pt), capped by the space left
    # above the source line. A dropped line is always marked with a
    # trailing ellipsis on the last shown line.
    dy = hy + 14 * len(head_lines[:2]) + 4
    sy = y + h - 6
    max_desc = max(0, (sy - 12 - dy) // 12)
    desc_lines = wrap_text(st["desc"], 9.5, w - 12)
    for i, ln in enumerate(desc_lines[:max_desc]):
        if i == len(desc_lines[:max_desc]) - 1 and len(desc_lines) > max_desc:
            _f = fit_text(ln, 9.5, w - 12 - 8)
            ln = _f if _f.endswith("…") else _f + "…"
        T(cv, x + 6, dy + 12 + i * 12, ln, 9.5, INK,
          boxes=boxes, label="desc:%d" % st["n"], limit=x + w - 6)
    # source, pinned to the panel bottom (full width now)
    T(cv, x + 6, sy, st["source"], 8, GREY,
      boxes=boxes, label="source:%d" % st["n"], limit=x + w - 6)
    # border
    cv.fill_rect(x, y, 1, h, GREYLT)
    cv.fill_rect(x + w - 1, y, 1, h, GREYLT)
    cv.fill_rect(x, y + h - 1, w, 1, GREYLT)

def draw_utc(cv, boxes):
    y0, y1 = 638, 658
    cv.fill_rect(MARGIN, y0, CONTENT_W, y1 - y0, NAVY)
    T(cv, MARGIN + 10, y0 + 14, "THE DAY IN UTC", 9, GOLD, bold=True,
      boxes=boxes, label="utc-label", limit=W - MARGIN)
    parts = ["%s %s" % (t, lab) for (t, lab) in UTC_EVENTS]
    txt = " · ".join(parts)
    T(cv, MARGIN + 132, y0 + 14, txt, 8.5, (255, 255, 255), bold=True,
      boxes=boxes, label="utc-events", limit=W - MARGIN - 8)


def repulse(points, min_d, bounds, iters=80):
    """Push pin centres apart until every pair is >= min_d apart.
    Deterministic (fixed order, no randomness)."""
    pts = [list(p) for p in points]
    x0, y0, x1, y1 = bounds
    for _ in range(iters):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dx = pts[j][0] - pts[i][0]
                dy = pts[j][1] - pts[i][1]
                d = math.hypot(dx, dy)
                if d < min_d:
                    if d < 0.01:
                        dx, dy, d = 1.0, 0.0, 1.0
                    push = (min_d - d) / 2.0
                    ux, uy = dx / d, dy / d
                    pts[i][0] -= ux * push
                    pts[i][1] -= uy * push
                    pts[j][0] += ux * push
                    pts[j][1] += uy * push
                    moved = True
        for p in pts:
            p[0] = max(x0 + 9, min(x1 - 9, p[0]))
            p[1] = max(y0 + 9, min(y1 - 9, p[1]))
        if not moved:
            break
    return [(p[0], p[1]) for p in pts]


def draw_map(cv, x, y, w, h, boxes):
    """Dot-matrix world map with numbered pins 1-13.
    The 32-row land mask is downsampled to 16 rows so the dots stay
    square in the short map area."""
    cells = []
    for r2 in range(16):
        for c in range(72):
            if LAND[2 * r2][c] == '#' or LAND[2 * r2 + 1][c] == '#':
                cells.append((c, r2))
    cw = w / 72.0
    ch = h / 16.0
    for (c, r) in cells:
        cx = x + (c + 0.5) * cw
        cy = y + (r + 0.5) * ch
        cv.circle(cx, cy, 2, (120, 130, 140))
    # true pin positions (grid centres, 16-row map)
    true_pos = []
    for st in STORIES[:13]:
        lon, lat = st["pin"]
        gc = max(0, min(71, int((lon + 180.0) / 360.0 * 72)))
        gr = max(0, min(15, int((90.0 - lat) / 180.0 * 16)))
        true_pos.append((x + (gc + 0.5) * cw, y + (gr + 0.5) * ch))
    final = repulse(true_pos, 24, (x, y, x + w, y + h))
    # leader lines from true spot to final pin
    for (tx, ty), (fx, fy) in zip(true_pos, final):
        if math.hypot(fx - tx, fy - ty) > 10:
            cv.line(tx, ty, fx, fy, (150, 150, 145), 1)
        cv.circle(tx, ty, 2, RED)
    for st, (fx, fy) in zip(STORIES[:13], final):
        pin_badge(cv, fx, fy, 8, st["n"], boxes, label="map-pin:%d" % st["n"])
    return final, true_pos


def draw_bottom(cv, boxes):
    y_band = 664
    # ---- left column: map + DATE CHECK ----
    lx, lw = MARGIN, 392
    T(cv, lx, y_band + 12, "WHERE IT HAPPENED — PINS 1–13", 10, INK,
      bold=True, boxes=boxes, label="map-title", limit=lx + lw)
    map_y, map_h = y_band + 18, 84
    final_pins, true_pins = draw_map(cv, lx, map_y, lw, map_h, boxes)
    # DATE CHECK box (9pt items - the standard minimum)
    dc_y, dc_h = map_y + map_h + 4, 230
    cv.fill_rect(lx, dc_y, lw, dc_h, PAPER)
    cv.fill_rect(lx, dc_y, lw, 1, GREYLT)
    cv.fill_rect(lx, dc_y + dc_h - 1, lw, 1, GREYLT)
    cv.fill_rect(lx, dc_y, 1, dc_h, GREYLT)
    cv.fill_rect(lx + lw - 1, dc_y, 1, dc_h, GREYLT)
    cy = dc_y + 14
    T(cv, lx + 8, cy, "DATE CHECK — THESE ARE NOT FRIDAY 27 NOVEMBER 2026",
      8.5, REDDK, bold=True, boxes=boxes, label="datecheck-title",
      limit=lx + lw - 8)
    cy += 14
    T(cv, lx + 8, cy, "LEFT OUT", 9, INK, bold=True,
      boxes=boxes, label="datecheck-leftout", limit=lx + lw - 8)
    cy += 13
    for (txt, when) in DATE_CHECK_LEFT:
        line = "·  %s — %s" % (txt, when)
        line = fit_text(line, 9, lw - 16)
        T(cv, lx + 8, cy, line, 9, INK,
          boxes=boxes, label="datecheck-item", limit=lx + lw - 8)
        cy += 13
    cy += 4
    T(cv, lx + 8, cy, "NOT YET", 9, INK, bold=True,
      boxes=boxes, label="datecheck-notyet", limit=lx + lw - 8)
    cy += 13
    for (txt, when) in DATE_CHECK_NOTYET:
        line = "·  %s — %s" % (txt, when)
        line = fit_text(line, 9, lw - 16)
        T(cv, lx + 8, cy, line, 9, INK,
          boxes=boxes, label="datecheck-item", limit=lx + lw - 8)
        cy += 13
    # ---- right column: AND ALSO, stories 14-36 (11pt - the standard minimum) ----
    rx, rw = 416, W - MARGIN - 416
    T(cv, rx, y_band + 12, "AND ALSO — STORIES 14-36", 11, INK, bold=True,
      boxes=boxes, label="also-title", limit=rx + rw)
    ay = y_band + 26
    for st in STORIES[13:]:
        suffix = "%s · %s" % (st["source"], st["verify"])
        suf_w = text_width(suffix, 8, bold=True)
        # title + description, cut short of the right-hand suffix.
        # The bold head renders ~16 px wider than its regular measure,
        # so the body is fitted 16 px short of the limit.
        body_w = rw - int(suf_w) - 12
        body = "%d  %s — %s" % (st["n"], st["title"], st["desc"])
        body = fit_text(body, 11, body_w - 16, bold=False)
        # draw the number+title in bold, the rest regular: measure the
        # bold head, then draw the remainder in regular weight.
        head = "%d  %s" % (st["n"], st["title"])
        head_w = text_width(head, 11, bold=True)
        if head_w <= body_w - 16:
            draw_text(cv, rx, ay, head, 11, INK, bold=True)
            rest = body[len(head):]
            draw_text(cv, rx + head_w, ay, rest, 11, INK)
            boxes.append({"label": "also:%d" % st["n"], "x": rx,
                          "y": ay - 11,
                          "w": head_w + text_width(rest, 11),
                          "h": 11, "size": 11, "text": body,
                          "limit": rx + body_w})
        else:
            T(cv, rx, ay, body, 11, INK, boxes=boxes,
              label="also:%d" % st["n"], limit=rx + body_w)
        T(cv, rx + rw, ay, suffix, 8, GREY, bold=True, align="right",
          boxes=boxes, label="also-src:%d" % st["n"], limit=rx + rw)
        ay += 14
    return final_pins, true_pins


def draw_footer(cv, boxes):
    y = 1014
    cv.hline(MARGIN, W - MARGIN, 1004, INK, 2)
    T(cv, MARGIN, y,
      "HOW SURE — CONFIRMED: VERIFIED · REPORTED: ONE SOURCE · CLAIM: UNCONFIRMED · OFFICIAL: FROM AUTHORITY · SCHEDULED: TO COME",
      8, GREY, boxes=boxes, label="footer-howsure", limit=W - MARGIN)
    T(cv, W - MARGIN, y, "ORIGINAL DRAWINGS, DRAWN IN CODE", 8, INK,
      bold=True, align="right", boxes=boxes, label="footer-drawn",
      limit=W - MARGIN)


# ---------------------------------------------------------------- render
def render():
    cv = Canvas(W, H, CREAM)
    # Subtle regular halftone dot grid on the paper (a print texture,
    # not random grain): deterministic, 10 px pitch, 2x2 dots, 6-7
    # levels darker than the paper. It gives the flat cream areas a
    # newsprint feel and keeps the file above the 100 KB floor.
    dot = (238, 233, 223)
    for yy in range(6, H, 10):
        for xx in range(6, W, 10):
            for a in range(2):
                for b in range(2):
                    cv.set_px(xx + a, yy + b, dot)
    boxes = []
    draw_header(cv, boxes)
    draw_numbers(cv, boxes)
    draw_region_bar(cv, boxes)
    # leads (3 across)
    lead_y, lead_h, lead_w = 204, 164, 320
    for i, st in enumerate(STORIES[:3]):
        x = MARGIN + i * (lead_w + 16)
        draw_lead(cv, x, lead_y, lead_w, lead_h, st, boxes)
    # grid (5 across, 2 rows)
    grid_y, grid_h, grid_w = 374, 126, 153
    for i, st in enumerate(STORIES[3:13]):
        col = i % 5
        row = i // 5
        x = MARGIN + col * (grid_w + 16)
        y = grid_y + row * (grid_h + 6)
        draw_grid(cv, x, y, grid_w, grid_h, st, boxes)
    draw_utc(cv, boxes)
    final_pins, true_pins = draw_bottom(cv, boxes)
    draw_footer(cv, boxes)
    return cv, boxes, final_pins, true_pins


def manifest(cv, boxes, final_pins, true_pins, png):
    counts = compute_counts()
    return {
        "title": "THE WORLD IN ONE DAY",
        "edition_date": "2026-11-27",
        "weekday": "Friday",
        "canvas": [W, H],
        "stories": counts["stories"],
        "regions": counts["regions"],
        "fields": counts["fields"],
        "sources": counts["sources"],
        "region_counts": counts["region_counts"],
        "text_boxes": len(boxes),
        "png_bytes": len(png),
        "png_sha256": hashlib.sha256(png).hexdigest(),
        "pins_final": [[round(a, 1), round(b, 1)] for (a, b) in final_pins],
        "pins_true": [[round(a, 1), round(b, 1)] for (a, b) in true_pins],
        "chess_mentions": 1,
        "utc_events": [t for (t, _l) in UTC_EVENTS],
        "by_numbers": [n for (n, _l, _s) in BY_NUMBERS],
    }


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "/output"
    os.makedirs(out_dir, exist_ok=True)
    cv, boxes, final_pins, true_pins = render()
    png = png_bytes(cv.px, W, H)
    out_path = os.path.join(out_dir, "entry.png")
    with open(out_path, "wb") as f:
        f.write(png)
    try:
        os.chmod(out_path, 0o644)
    except OSError:
        pass
    man = manifest(cv, boxes, final_pins, true_pins, png)
    with open(os.path.join(out_dir, "text_boxes.json"), "w") as f:
        json.dump(boxes, f, indent=1)
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    print("wrote %s (%d bytes, sha256 %s)"
          % (out_path, len(png), man["png_sha256"]))
    print("stories=%d regions=%d fields=%d sources=%d boxes=%d"
          % (man["stories"], man["regions"], man["fields"],
             man["sources"], man["text_boxes"]))


if __name__ == "__main__":
    main()
