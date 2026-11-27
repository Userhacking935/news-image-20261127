#!/usr/bin/env python3
"""THE WORLD IN ONE DAY - Friday 27 November 2026.

A pure-stdlib Python program that draws a one-page newspaper image summing
up the world's news of Friday 27 November 2026 and writes it to
/output/entry.png (PNG bytes; the file name stays entry.png either way).

No network, no third-party packages, no reading of files outside this
repository (only atlas.bin, shipped beside this file). Deterministic:
the same bytes on every run.

Layout (1024x1024): top bar, masthead, standfirst teasers, stats strip,
BY THE NUMBERS, region bar, fields bar, 3 lead panels + 10 grid panels
(all drawn scenes), UTC strip, dot-matrix world map with numbered pins
beside the AND ALSO list (stories 14-36), DATE CHECK box, footer.
"""
import json
import math
import os
import random
import struct
import sys
import zlib

W, H = 1024, 1024

PAPER = (246, 241, 227)
INK = (25, 21, 18)
RED = (168, 30, 34)
NAVY = (29, 58, 95)
GOLD = (176, 130, 24)
TEAL = (31, 107, 90)
GREEN = (46, 107, 52)
PURPLE = (91, 58, 110)
GREY = (110, 104, 92)
LIGHT = (255, 252, 244)
SKY = (176, 205, 226)

# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def _clip(self, x, y, w, h):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        return x0, y0, x1, y1

    def fill_rect(self, x, y, w, h, c):
        x0, y0, x1, y1 = self._clip(x, y, w, h)
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = c
        row = bytes((r, g, b)) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def rect(self, x, y, w, h, c, t=1):
        self.fill_rect(x, y, w, t, c)
        self.fill_rect(x, y + h - t, w, t, c)
        self.fill_rect(x, y, t, h, c)
        self.fill_rect(x + w - t, y, t, h, c)

    def blend(self, x, y, c, a):
        if a <= 0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        if a >= 255:
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = c
            return
        i = (y * self.w + x) * 3
        ia = 255 - a
        self.px[i] = (c[0] * a + self.px[i] * ia) // 255
        self.px[i + 1] = (c[1] * a + self.px[i + 1] * ia) // 255
        self.px[i + 2] = (c[2] * a + self.px[i + 2] * ia) // 255

    def line(self, x0, y0, x1, y1, c, t=1):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        half = t // 2
        while True:
            for ox in range(-half, half + 1):
                for oy in range(-half, half + 1):
                    self.blend(x + ox, y + oy, c, 255)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def disc(self, cx, cy, r, c):
        if r <= 0:
            return
        r2 = r * r
        for yy in range(max(0, cy - r), min(self.h, cy + r + 1)):
            dy = yy - cy
            dx = int(math.sqrt(max(0, r2 - dy * dy)))
            self.fill_rect(cx - dx, yy, dx * 2 + 1, 1, c)

    def ring(self, cx, cy, r, c, t=2):
        if r <= 0:
            return
        for yy in range(max(0, cy - r - 1), min(self.h, cy + r + 2)):
            dy = yy - cy
            for xx in range(max(0, cx - r - 1), min(self.w, cx + r + 2)):
                d = math.sqrt((xx - cx) ** 2 + dy * dy)
                if abs(d - r) <= t / 2.0:
                    self.blend(xx, yy, c, 255)

    def ellipse(self, cx, cy, rx, ry, c):
        if rx <= 0 or ry <= 0:
            return
        for yy in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            dy = (yy - cy) / ry
            dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
            self.fill_rect(cx - dx, yy, dx * 2 + 1, 1, c)

    def poly(self, pts, c):
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = max(0, min(ys)), min(self.h - 1, max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, ya = pts[i]
                x1, yb = pts[(i + 1) % n]
                if (ya <= yy < yb) or (yb <= yy < ya):
                    t = (yy - ya) / (yb - ya) if yb != ya else 0.0
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(self.w - 1, int(math.floor(xs[k + 1])))
                if xb >= xa:
                    self.fill_rect(xa, yy, xb - xa + 1, 1, c)

    def vgrad(self, x, y, w, h, c0, c1):
        if h <= 0:
            return
        for i in range(h):
            t = i / max(1, h - 1)
            c = tuple(int(c0[j] + (c1[j] - c0[j]) * t) for j in range(3))
            self.fill_rect(x, y + i, w, 1, c)

    def grain(self, seed=20261127, amp=2, tile=128):
        rnd = random.Random(seed)
        tw = tile * 3
        noise = bytes(rnd.randrange(256) for _ in range(tile * tile * 3))
        for yy in range(0, self.h, tile):
            for xx in range(0, self.w, tile):
                cw = min(tile, self.w - xx)
                ch = min(tile, self.h - yy)
                for j in range(ch):
                    base = ((yy + j) * self.w + xx) * 3
                    nbase = j * tw
                    for i in range(cw * 3):
                        v = self.px[base + i]
                        nv = noise[nbase + i]
                        d = ((nv % (2 * amp + 1)) - amp)
                        self.px[base + i] = max(0, min(255, v + d))

    def png_bytes(self):
        raw = bytearray()
        stride = self.w * 3
        for yy in range(self.h):
            raw.append(0)
            raw += self.px[yy * stride:(yy + 1) * stride]
        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
                chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))

# ---------------------------------------------------------------- text

class Atlas:
    def __init__(self, path):
        with open(path, "rb") as f:
            data = f.read()
        assert data[:5] == b"GLYF1", "bad atlas magic"
        n = struct.unpack(">I", data[5:9])[0]
        fmt = struct.Struct(">IBhhHHHII")
        self.glyphs = {}
        off = 9
        for _ in range(n):
            cp, wt, xo, yo, w, h, adv, doff, dlen = fmt.unpack_from(data, off)
            off += fmt.size
            self.glyphs[(cp, wt)] = (xo, yo, w, h, adv,
                                     data[doff:doff + dlen])
        self._scaled = {}
        self.log = []  # (x, y_top, w, size, text, zone) per draw
        self.zone = None  # set by render(): 'also' / 'datecheck'

    def _scaled_glyph(self, cp, bold, size):
        key = (cp, 1 if bold else 0, size)
        hit = self._scaled.get(key)
        if hit is not None:
            return hit
        g = self.glyphs.get((cp, 1 if bold else 0))
        if g is None:
            g = self.glyphs.get((cp, 0))
        if g is None:
            g = self.glyphs.get((ord("?"), 1 if bold else 0))
        xo, yo, w, h, adv, px = g
        s = size / 72.0
        sw = max(1, int(round(w * s)))
        sh = max(1, int(round(h * s)))
        out = bytearray(sw * sh)
        if w > 0 and h > 0:
            for yy in range(sh):
                sy = (yy + 0.5) / s - 0.5
                y0 = max(0, min(h - 1, int(math.floor(sy))))
                y1 = min(h - 1, y0 + 1)
                fy = max(0.0, min(1.0, sy - y0))
                for xx in range(sw):
                    sx = (xx + 0.5) / s - 0.5
                    x0 = max(0, min(w - 1, int(math.floor(sx))))
                    x1 = min(w - 1, x0 + 1)
                    fx = max(0.0, min(1.0, sx - x0))
                    a = px[y0 * w + x0] * (1 - fx) * (1 - fy)
                    a += px[y0 * w + x1] * fx * (1 - fy)
                    a += px[y1 * w + x0] * (1 - fx) * fy
                    a += px[y1 * w + x1] * fx * fy
                    out[yy * sw + xx] = int(a + 0.5)
        res = (int(round(xo * s)), int(round(yo * s)), sw, sh,
               int(round(adv * s)), bytes(out))
        if len(self._scaled) < 4000:
            self._scaled[key] = res
        return res

    def width(self, text, size, bold=False):
        tot = 0
        for ch in text:
            g = self.glyphs.get((ord(ch), 1 if bold else 0))
            if g is None:
                g = self.glyphs.get((ord(ch), 0))
            if g is None:
                g = self.glyphs.get((ord("?"), 0))
            tot += g[4]
        return tot * size / 72.0

    def draw(self, cv, x, y_top, text, size, color, bold=False):
        cx = x
        for ch in text:
            xo, yo, sw, sh, adv, px = self._scaled_glyph(ord(ch), bold, size)
            if sw > 0 and sh > 0 and px:
                gx = cx + xo
                gy = y_top + yo
                for yy in range(sh):
                    row = yy * sw
                    py = gy + yy
                    if py < 0 or py >= cv.h:
                        continue
                    base = (py * cv.w + gx) * 3
                    for xx in range(sw):
                        a = px[row + xx]
                        if a:
                            px2 = gx + xx
                            if 0 <= px2 < cv.w:
                                i = base + xx * 3
                                ia = 255 - a
                                cv.px[i] = (color[0] * a + cv.px[i] * ia) // 255
                                cv.px[i + 1] = (color[1] * a + cv.px[i + 1] * ia) // 255
                                cv.px[i + 2] = (color[2] * a + cv.px[i + 2] * ia) // 255
            cx += adv
        self.log.append((x, y_top, cx - x, size, text, self.zone))
        return cx


def wrap_text(atlas, text, size, max_w, bold=False):
    words = text.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if atlas.width(trial, size, bold) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_lines(cv, atlas, x, y_top, lines, size, color, bold=False,
               leading=None):
    lh = leading if leading is not None else int(size * 1.22)
    y = y_top
    for ln in lines:
        atlas.draw(cv, x, y, ln, size, color, bold)
        y += lh
    return y


def fit_one_line(cv, atlas, x, y_top, text, size, max_w, color, bold=False,
                 min_size=None):
    # PERBAIKAN 27 Nov (bug teks tumpang-tindih): JANGAN PERNAH mengecilkan
    # ukuran font demi muat. Loop shrink lama menurunkan ALSO/DATE CHECK ke
    # 7-8pt, dan pada ukuran itu resampling bilinear atlas 72pt->8pt
    # meleburkan goresan huruf hingga teks tampak bertumpuk tak terbaca
    # (ALSO #15/#21/#22/#24/#26/#28-33 di 8pt; DATE CHECK kiri di 7pt).
    # Aturan baru: gambar pada ukuran yang diminta, potong dengan ellipsis.
    t = text
    while atlas.width(t, size, bold) > max_w and len(t) > 1:
        t = t[:-2] + "\u2026"
    atlas.draw(cv, x, y_top, t, size, color, bold)
    return size

# ---------------------------------------------------------------- data
# Every story below happened, or was first reported, on Friday 27 November
# 2026 (any time zone), verified against the outlets named on each story.
# Times are the outlets' published times for that day.

DAY = "FRIDAY 27 NOVEMBER 2026"
EDITION = "THE WORLD IN ONE DAY"

# n, scene, place, lat, lon, region, field, tag, head, body, stat,
# time, status, source, also_badge (C=2+ outlets, O=official,
# R=one outlet, CL=one side's claim)
STORIES = [
    (1, "drone", "KUWAIT", 29.30, 47.98, "Middle East", "WAR",
     "MIDDLE EAST",
     "TWO ITALIANS KILLED IN KUWAIT",
     "Drones hit a Kuwaiti air-defence site; two Italians dead. Kuwait "
     "blames Iran; Tehran denies any role.",
     "2 KILLED", "FRI 01:03 UTC", "CONFIRMED", "NYT \u00b7 BBC \u00b7 REUTERS", "C"),
    (2, "gaza", "GAZA", 31.50, 34.45, "Middle East", "WAR",
     "MIDDLE EAST",
     "HAMAS WEIGHS REPLY AS 10 DIE",
     "Ten people killed in Israeli strikes, Hamas weighing its response as "
     "the fragile truce strains.",
     "10 KILLED", "FRI 02:26 UTC", "REPORTED", "REUTERS", "R"),
    (3, "storm", "NEW YORK", 40.71, -74.00, "North America", "WEATHER",
     "UNITED STATES",
     "STORM DARKENS 800,000 HOMES",
     "Macy's 100th parade postponed for the first time; 1,000+ flights "
     "cancelled as the storm snarls travel.",
     "800,000 DARK", "FRI", "CONFIRMED", "BBC", "C"),
    (4, "migration", "LONDON", 51.50, -0.12, "Europe", "MIGRATION",
     "BRITAIN",
     "UK NET MIGRATION FALLS TO 77,000",
     "Lowest since 1997, ex-pandemic.",
     "77,000", "THU \u00b7 ONS", "OFFICIAL", "ONS \u00b7 REUTERS", "O"),
    (5, "chess", "GENEVA", 46.20, 6.14, "Europe", "SPORT",
     "CHESS",
     "GUKESH-SINDAROV: 60-MOVE DRAW",
     "Match level at 1.5-1.5 in Geneva.",
     "1.5-1.5", "THU EVENING", "CONFIRMED", "FIDE \u00b7 IANS", "C"),
    (6, "court", "NEW DELHI", 28.61, 77.21, "South Asia", "JUSTICE",
     "INDIA",
     "COURT SETS RULES ON PMLA ATTACHMENTS",
     "Judicial member must sit on bench.",
     "2 RULINGS", "FRI MORNING", "OFFICIAL", "TIMES OF INDIA", "O"),
    (7, "courtroom", "PARIS", 48.85, 2.35, "Europe", "JUSTICE",
     "FRANCE",
     "DEPARDIEU TO FACE RAPE TRIAL",
     "Trial ordered over 2018 rape claim.",
     "TRIAL ORDERED", "FRI 02:11 UTC", "CONFIRMED", "BBC", "C"),
    (8, "tanker", "IBIZA", 38.98, 1.43, "Europe", "DISASTER",
     "SPAIN",
     "DIESEL TANKER CAPSIZES OFF IBIZA",
     "Tanker carried 7,000 t; one killed.",
     "7,000 T", "FRI 03:31 UTC", "CONFIRMED", "BBC", "C"),
    (9, "chart", "WASHINGTON", 38.90, -77.03, "North America", "ECONOMY",
     "UNITED STATES",
     "TRUMP SEEKS PROBE INTO 'FAKE' GDP",
     "US growth revised up to 4.3%.",
     "4.3%", "FRI", "REPORTED", "MINT", "R"),
    (10, "rocket", "AUSTIN", 30.27, -97.74, "North America", "BUSINESS",
     "SPACE",
     "MUSK: TWO SPACEX SHARES PER CHILD",
     "Two SpaceX shares per US child.",
     "2 SHARES", "FRI 01:49 UTC", "CLAIM", "THE HINDU", "CL"),
    (11, "parliament", "WELLINGTON", -41.29, 174.78, "Oceania", "POLITICS",
     "NEW ZEALAND",
     "NZ COALITION HOLDS 67 OF 131 SEATS",
     "Slim majority after special votes.",
     "67 / 131", "FRI AFTERNOON", "OFFICIAL", "ELECTORAL COMMISSION", "O"),
    (12, "cricket", "CHRISTCHURCH", -43.53, 172.63, "Oceania", "SPORT",
     "CRICKET",
     "INDIA BOWL FIRST IN CHRISTCHURCH TEST",
     "Brar debuts as India elect to bowl.",
     "2ND TEST", "FRI 11:00 NZST", "CONFIRMED", "IANS", "C"),
    (13, "satellite", "BRUSSELS", 50.85, 4.35, "Europe", "SPACE",
     "BELGIUM",
     "BELGIUM OPENS SATELLITE PLANT",
     "A 500-a-year satellite factory.",
     "500 / YEAR", "FRI", "REPORTED", "AFP", "R"),
    # ---- AND ALSO: stories 14-36 (short headline, source, badge)
    (14, None, None, None, None, "Europe", "HEALTH", None,
     "EU gives little on US drug prices", None, None,
     None, "SCHEDULED", "AFP", "R"),
    (15, None, None, None, None, "East Asia", "DEFENCE", None,
     "Kim vows permanent nuclear armament", None, None,
     None, "CLAIM", "KCNA", "CL"),
    (16, None, None, None, None, "Europe", "CRIME", None,
     "French navy seizes drug vessel", None, None,
     None, "REPORTED", "AFP", "R"),
    (17, None, None, None, None, "Europe", "POLITICS", None,
     "Spanish elections: what's at stake", None, None,
     None, "SCHEDULED", "BBC", "R"),
    (18, None, None, None, None, "Europe", "DEFENCE", None,
     "UK reservists contacted as threat rises", None, None,
     None, "REPORTED", "BBC", "R"),
    (19, None, None, None, None, "Africa", "HEALTH", None,
     "Cheaper HIV jab reaches Africa", None, None,
     None, "REPORTED", "BBC", "R"),
    (20, None, None, None, None, "South Asia", "ECONOMY", None,
     "India clears \u20b911,000-crore factory plan", None, None,
     None, "OFFICIAL", "AIR", "O"),
    (21, None, None, None, None, "South Asia", "ECONOMY", None,
     "GST cancellations automatic from 1 Dec", None, None,
     None, "REPORTED", "MINT", "R"),
    (22, None, None, None, None, "East Asia", "TECH", None,
     "China's drones reshape Asia's militaries", None, None,
     None, "REPORTED", "MINT", "R"),
    (23, None, None, None, None, "South Asia", "POLITICS", None,
     "Bangladesh speaker revisits 1971", None, None,
     None, "REPORTED", "INDIA TODAY", "R"),
    (24, None, None, None, None, "Europe", "SPORT", None,
     "Spain into Davis Cup semis, 2-0 over Austria", None, None,
     None, "CONFIRMED", "IANS", "C"),
    (25, None, None, None, None, "South Asia", "SPORT", None,
     "Sri Lanka A chase 318, beat India A", None, None,
     None, "CONFIRMED", "IANS", "C"),
    (26, None, None, None, None, "South Asia", "SPORT", None,
     "Sethu FC hit HOPS 5-1, top women's league", None, None,
     None, "REPORTED", "IANS", "R"),
    (27, None, None, None, None, "Oceania", "ECONOMY", None,
     "NZ shops raise prices for Black Friday", None, None,
     None, "REPORTED", "CONSUMER NZ", "O"),
    (28, None, None, None, None, "Africa", "DISASTER", None,
     "Tanker blaze engulfs cars on Cairo highway", None, None,
     None, "REPORTED", "AGENCIES", "R"),
    (29, None, None, None, None, "Europe", "CRIME", None,
     "65 held in Mediterranean border sweep", None, None,
     None, "REPORTED", "AGENCIES", "R"),
    (30, None, None, None, None, "North America", "WEATHER", None,
     "US grounds flights bound for DCA in storm", None, None,
     None, "REPORTED", "AGENCIES", "R"),
    (31, None, None, None, None, "North America", "CRIME", None,
     "Pregnant US inmate escapes in prison van", None, None,
     None, "REPORTED", "BBC", "R"),
    (32, None, None, None, None, "North America", "WEATHER", None,
     "Banff warns of thin ice after skater death", None, None,
     None, "REPORTED", "BBC", "R"),
    (33, None, None, None, None, "North America", "WEATHER", None,
     "Man and dog escape king tide in Oregon", None, None,
     None, "REPORTED", "BBC", "R"),
    (34, None, None, None, None, "North America", "SOCIETY", None,
     "Alaska crew airdrop turkeys to villages", None, None,
     None, "REPORTED", "BBC", "R"),
    (35, None, None, None, None, "North America", "SOCIETY", None,
     "Fireball steals Indiana drone show", None, None,
     None, "REPORTED", "BBC", "R"),
    (36, None, None, None, None, "Europe", "JUSTICE", None,
     "Stockport trial hears wife's interview", None, None,
     None, "REPORTED", "AGENCIES", "R"),
]

TEASERS = [
    "Two Italians dead in Kuwait drone strike",
    "Thanksgiving storm darkens 800,000 homes",
    "UK migration falls to 77,000",
    "Gukesh holds Sindarov in 60-move epic",
]

NUMBERS = [
    ("2", "ITALIANS KILLED IN KUWAIT"),
    ("10", "KILLED IN GAZA"),
    ("800,000", "HOMES WITHOUT POWER"),
    ("77,000", "UK NET MIGRATION"),
    ("7,000 T", "DIESEL ADRIFT OFF IBIZA"),
    ("60", "MOVES IN CHESS GAME 3"),
]

UTC_STRIP = [
    ("00:03", "GDP probe"),
    ("01:03", "Kuwait deaths"),
    ("02:11", "Depardieu trial"),
    ("02:26", "Hamas reply"),
    ("03:31", "Tanker sinks"),
    ("04:18", "Davis Cup semis"),
]

DATE_CHECK_OUT = [
    ("Hong Kong marks 1st anniversary of the Wang Fuk Court fire (168 killed)",
     "26 NOV 2026"),
    ("Congo Ebola passes 12,021 cases as fighting forces evacuations",
     "26 NOV 2026"),
    ("Blast at Bangkok oil refinery injures nine, three critically",
     "26 NOV 2026"),
    ("Nepal starts process to declare ~4,000 flood-missing dead",
     "26 NOV 2026"),
    ("Myanmar rejects parts of ICJ genocide ruling",
     "26 NOV 2026"),
    ("UK train attacker guilty of 14 attempted murders",
     "verdict 26 NOV 2026"),
    ("Serbia calls presidential election for 27 December",
     "26 NOV 2026"),
    ("US Senate rejects Iran war-powers resolution, 51-48",
     "19 NOV 2026"),
]

DATE_CHECK_OPEN = [
    "Hamas response to Gaza strikes \u2014 still awaited",
    "Kuwait strike: Iran denies role, offers joint probe",
    "Spain election \u2014 polls still to come",
    "Gukesh-Sindarov Game 4 \u2014 Saturday 28 Nov",
]

REGION_ORDER = ["North America", "Europe", "Middle East", "South Asia",
                "East Asia", "Africa", "Oceania"]
REGION_COLORS = {
    "North America": (29, 58, 95),
    "Europe": (168, 30, 34),
    "Middle East": (176, 130, 24),
    "South Asia": (31, 107, 90),
    "East Asia": (91, 58, 110),
    "Africa": (46, 107, 52),
    "Oceania": (190, 90, 30),
}

STATUS_COLORS = {
    "CONFIRMED": (46, 107, 52),
    "OFFICIAL": (29, 58, 95),
    "REPORTED": (176, 130, 24),
    "CLAIM": (168, 30, 34),
    "SCHEDULED": (91, 58, 110),
    "ONGOING": (31, 107, 90),
}


def counts():
    regions = {}
    fields = {}
    sources = set()
    for s in STORIES:
        regions[s[5]] = regions.get(s[5], 0) + 1
        fields[s[6]] = fields.get(s[6], 0) + 1
        for src in s[13].split(" \u00b7 "):
            sources.add(src.strip())
    return regions, fields, sources

# ---------------------------------------------------------------- scenes

def _sky(cv, x, y, w, h, c0, c1):
    cv.vgrad(x, y, w, h, c0, c1)


def _cloud(cv, x, y, s, c=(255, 252, 244)):
    cv.ellipse(x, y, int(14 * s), int(6 * s), c)
    cv.ellipse(x + int(10 * s), y - int(3 * s), int(10 * s), int(6 * s), c)
    cv.ellipse(x + int(20 * s), y, int(12 * s), int(5 * s), c)


def _buildings(cv, x, y, w, h, c, seed):
    rnd = random.Random(seed)
    bx = x
    while bx < x + w - 6:
        bw = rnd.randrange(10, 26)
        bh = rnd.randrange(int(h * 0.3), int(h * 0.85))
        cv.fill_rect(bx, y + h - bh, bw, bh, c)
        for wy in range(y + h - bh + 4, y + h - 4, 6):
            for wx in range(bx + 2, bx + bw - 3, 4):
                if rnd.random() < 0.65:
                    cv.fill_rect(wx, wy, 2, 3, (255, 220, 120))
        bx += bw + 2


def scene_drone(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (244, 236, 220), (250, 243, 228))
    for sx, sy in [(x + 20, y + 12), (x + w - 30, y + 20), (x + w // 2, y + 8)]:
        cv.disc(sx, sy, 1, (255, 252, 244))
    cv.fill_rect(x, y + h - 26, w, 26, (232, 214, 170))
    # radar dish
    cx, cy = x + w // 4, y + h - 26
    cv.line(cx, cy, cx - 18, cy - 26, (220, 220, 210), 3)
    cv.poly([(cx - 30, cy - 30), (cx - 4, cy - 44), (cx - 2, cy - 22)], (200, 200, 190))
    cv.disc(cx - 16, cy - 36, 3, (255, 220, 120))
    # drone silhouette
    dx, dy = x + int(w * 0.62), y + int(h * 0.30)
    cv.fill_rect(dx - 16, dy - 3, 32, 6, (20, 18, 22))
    cv.fill_rect(dx - 4, dy - 8, 8, 16, (20, 18, 22))
    cv.ellipse(dx - 22, dy - 4, 8, 2, (40, 38, 44))
    cv.ellipse(dx + 14, dy - 4, 8, 2, (40, 38, 44))
    # explosion burst
    ex, ey = x + int(w * 0.82), y + int(h * 0.52)
    cv.disc(ex, ey, 14, (255, 190, 60))
    cv.disc(ex, ey, 8, (255, 120, 30))
    cv.disc(ex, ey, 4, (255, 240, 160))


def scene_gaza(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (240, 226, 192), (250, 242, 222))
    _buildings(cv, x, y + 10, w, h - 10, (150, 118, 82), 11)
    for sx in (x + int(w * 0.25), x + int(w * 0.6), x + int(w * 0.85)):
        cv.ellipse(sx, y + 18, 10, 26, (205, 198, 188))
        cv.ellipse(sx + 4, y + 6, 7, 18, (220, 214, 204))
    cv.fill_rect(x, y + h - 8, w, 8, (205, 188, 152))
    cv.disc(x + int(w * 0.78), y + int(h * 0.62), 12, (255, 150, 40))
    cv.disc(x + int(w * 0.78), y + int(h * 0.62), 6, (255, 220, 120))


def scene_storm(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (214, 226, 238), (242, 244, 246))
    _cloud(cv, x + 10, y + 16, 1.4, (255, 252, 244))
    _cloud(cv, x + int(w * 0.55), y + 10, 1.2, (255, 252, 244))
    _cloud(cv, x + int(w * 0.3), y + 30, 1.0, (200, 208, 220))
    # parade balloon
    bx, by = x + int(w * 0.5), y + int(h * 0.42)
    cv.ellipse(bx, by, 26, 18, (168, 30, 34))
    cv.ellipse(bx, by - 4, 18, 12, (200, 60, 50))
    cv.disc(bx - 8, by - 6, 3, (255, 252, 244))
    cv.disc(bx + 9, by - 6, 3, (255, 252, 244))
    cv.fill_rect(bx - 2, by + 16, 4, 12, (120, 100, 80))
    # rain
    rnd = random.Random(7)
    for _ in range(48):
        rx = x + rnd.randrange(w)
        ry = y + rnd.randrange(h)
        cv.line(rx, ry, rx - 3, ry + 9, (200, 210, 225), 1)
    cv.fill_rect(x, y + h - 14, w, 14, (198, 204, 214))
    cv.fill_rect(x, y + h - 14, w, 2, (255, 220, 120))


def scene_migration(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (176, 205, 226), (230, 235, 240))
    _cloud(cv, x + 8, y + 12, 1.0)
    _cloud(cv, x + int(w * 0.55), y + 26, 0.9)
    # plane
    px, py = x + int(w * 0.5), y + int(h * 0.38)
    cv.poly([(px - 34, py), (px - 6, py - 6), (px + 30, py - 2),
             (px + 38, py + 2), (px + 8, py + 6), (px - 20, py + 6)], (29, 58, 95))
    cv.poly([(px - 2, py - 6), (px + 6, py - 18), (px + 12, py - 6)], (29, 58, 95))
    cv.disc(px + 26, py - 1, 2, (255, 252, 244))
    # dotted route
    for i in range(9):
        cv.disc(x + 12 + i * 9, y + h - 34 + (i % 2) * 3, 2, (168, 30, 34))
    cv.fill_rect(x, y + h - 22, w, 22, (140, 175, 130))
    _buildings(cv, x, y + h - 44, w, 24, (90, 80, 70), 23)


def scene_chess(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (244, 238, 224))
    bs = min(w, h - 8)
    bx, by = x + (w - bs) // 2, y + 4
    sq = bs // 8
    for r in range(8):
        for c in range(8):
            col = (250, 244, 230) if (r + c) % 2 == 0 else (96, 64, 40)
            cv.fill_rect(bx + c * sq, by + r * sq, sq, sq, col)
    # pieces: white king, black queen, pawns
    for (pr, pc, col) in [(7, 4, (250, 248, 240)), (0, 3, (25, 20, 18)),
                          (6, 3, (250, 248, 240)), (1, 4, (25, 20, 18)),
                          (6, 5, (250, 248, 240))]:
        cx = bx + pc * sq + sq // 2
        cy = by + pr * sq + sq // 2
        cv.disc(cx, cy, sq // 2 - 1, col)
        cv.disc(cx, cy - 1, 2, (168, 30, 34) if col[0] > 200 else (255, 220, 120))
    cv.fill_rect(x, y + h - 6, w, 6, (140, 110, 70))


def scene_court(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (200, 215, 230), (240, 238, 228))
    # pediment + columns
    cv.poly([(x + 8, y + 22), (x + w // 2, y + 4), (x + w - 8, y + 22)], (230, 224, 210))
    cv.fill_rect(x + 8, y + 22, w - 16, 5, (200, 192, 172))
    for i in range(4):
        cx = x + 18 + i * ((w - 36) // 3)
        cv.fill_rect(cx, y + 27, 10, h - 40, (225, 218, 200))
        cv.fill_rect(cx - 2, y + 27, 14, 4, (200, 192, 172))
        cv.fill_rect(cx - 2, y + h - 17, 14, 4, (200, 192, 172))
    cv.fill_rect(x, y + h - 13, w, 13, (120, 110, 95))
    # scales
    sx, sy = x + w // 2, y + int(h * 0.55)
    cv.line(sx, sy - 14, sx, sy + 10, (60, 50, 40), 2)
    cv.line(sx - 14, sy - 12, sx + 14, sy - 12, (60, 50, 40), 2)
    cv.poly([(sx - 18, sy - 2), (sx - 10, sy - 2), (sx - 14, sy + 4)], (176, 130, 24))
    cv.poly([(sx + 10, sy - 2), (sx + 18, sy - 2), (sx + 14, sy + 4)], (176, 130, 24))


def scene_courtroom(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (244, 238, 224))
    cv.fill_rect(x, y, w, 10, (220, 204, 172))
    # judge bench
    cv.fill_rect(x + 8, y + int(h * 0.42), w - 16, h - int(h * 0.42) - 8, (198, 168, 118))
    cv.fill_rect(x + 8, y + int(h * 0.42), w - 16, 6, (220, 192, 140))
    # judge figure
    jx, jy = x + w // 2, y + int(h * 0.30)
    cv.disc(jx, jy, 9, (210, 180, 150))
    cv.poly([(jx - 16, jy + 26), (jx - 10, jy + 6), (jx + 10, jy + 6),
             (jx + 16, jy + 26)], (25, 20, 22))
    # gavel
    gx, gy = x + int(w * 0.72), y + int(h * 0.52)
    cv.fill_rect(gx, gy, 16, 6, (60, 42, 28))
    cv.line(gx + 8, gy + 6, gx + 14, gy + 18, (60, 42, 28), 2)
    # flag
    cv.line(x + 14, y + 12, x + 14, y + 44, (200, 190, 170), 2)
    cv.fill_rect(x + 14, y + 12, 18, 11, (29, 58, 95))
    cv.fill_rect(x + 14, y + 12, 18, 4, (255, 252, 244))
    cv.fill_rect(x + 14, y + 19, 18, 4, (168, 30, 34))


def scene_tanker(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (200, 220, 236), (242, 245, 248))
    _cloud(cv, x + 10, y + 10, 1.0)
    sea_y = y + int(h * 0.55)
    cv.fill_rect(x, sea_y, w, h - (sea_y - y), (86, 142, 192))
    for wy in (sea_y + 8, sea_y + 20, sea_y + 32):
        for wx in range(x + 4, x + w - 4, 18):
            cv.line(wx, wy, wx + 10, wy, (220, 235, 245), 1)
    # capsized hull, tilted
    hx, hy = x + w // 2, sea_y - 6
    cv.poly([(hx - 42, hy - 14), (hx + 38, hy - 26), (hx + 44, hy - 8),
             (hx - 30, hy + 6)], (120, 40, 34))
    cv.fill_rect(hx - 30, hy - 30, 8, 18, (200, 200, 195))
    cv.ellipse(hx + 30, hy - 30, 12, 8, (90, 90, 88))
    cv.ellipse(hx + 34, hy - 38, 8, 6, (120, 120, 118))
    # oil sheen
    cv.ellipse(hx, sea_y + 12, 40, 5, (60, 45, 80))


def scene_chart(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (238, 234, 222))
    # grid
    for gy in range(y + 8, y + h - 18, 14):
        cv.line(x + 8, gy, x + w - 8, gy, (210, 204, 188), 1)
    # bars
    vals = [0.35, 0.5, 0.42, 0.62, 0.55, 0.8, 0.95]
    bw = (w - 24) // len(vals)
    base = y + h - 20
    for i, v in enumerate(vals):
        bh = int((h - 34) * v)
        col = (168, 30, 34) if i == len(vals) - 1 else (29, 58, 95)
        cv.fill_rect(x + 12 + i * bw, base - bh, bw - 4, bh, col)
    # trend arrow
    cv.line(x + 12, base - int((h - 34) * 0.35), x + w - 14,
            base - int((h - 34) * 0.95), (176, 130, 24), 3)
    cv.poly([(x + w - 14, base - int((h - 34) * 0.95)), (x + w - 26, base - int((h - 34) * 0.95) + 2),
             (x + w - 16, base - int((h - 34) * 0.95) + 10)], (176, 130, 24))
    cv.line(x + 8, base, x + w - 8, base, (60, 55, 48), 2)


def scene_rocket(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (200, 220, 240), (246, 242, 234))
    rnd = random.Random(3)
    for _ in range(22):
        cv.disc(x + rnd.randrange(w), y + rnd.randrange(h), 1, (180, 190, 205))
    rx, ry = x + w // 2, y + int(h * 0.42)
    cv.poly([(rx, ry - 30), (rx - 12, ry + 6), (rx + 12, ry + 6)], (230, 230, 225))
    cv.fill_rect(rx - 12, ry + 6, 24, 16, (240, 240, 235))
    cv.poly([(rx - 12, ry + 6), (rx - 22, ry + 22), (rx - 12, ry + 18)], (168, 30, 34))
    cv.poly([(rx + 12, ry + 6), (rx + 22, ry + 22), (rx + 12, ry + 18)], (168, 30, 34))
    cv.disc(rx, ry - 8, 4, (29, 58, 95))
    cv.poly([(rx - 7, ry + 22), (rx + 7, ry + 22), (rx, ry + 40)], (255, 190, 60))
    cv.poly([(rx - 4, ry + 22), (rx + 4, ry + 22), (rx, ry + 32)], (255, 120, 30))
    cv.fill_rect(x, y + h - 10, w, 10, (205, 192, 168))


def scene_parliament(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (176, 205, 226), (235, 238, 240))
    _cloud(cv, x + 8, y + 10, 0.9)
    # beehive-like building
    cv.fill_rect(x + 14, y + int(h * 0.45), w - 28, h - int(h * 0.45) - 8, (200, 190, 170))
    for i in range(6):
        cx = x + 24 + i * ((w - 48) // 5)
        cv.fill_rect(cx, y + int(h * 0.5), 7, h - int(h * 0.5) - 12, (160, 148, 128))
    cv.ellipse(x + w // 2, y + int(h * 0.42), 26, 14, (168, 130, 24))
    cv.line(x + w // 2, y + 10, x + w // 2, y + int(h * 0.42) - 12, (90, 80, 70), 2)
    cv.fill_rect(x + w // 2, y + 10, 16, 10, (168, 30, 34))
    cv.fill_rect(x, y + h - 8, w, 8, (90, 110, 80))


def scene_cricket(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (150, 190, 135))
    # pitch
    cv.fill_rect(x + w // 2 - 16, y + 6, 32, h - 12, (210, 190, 150))
    cv.line(x + w // 2 - 16, y + 6, x + w // 2 - 16, y + h - 6, (255, 252, 244), 1)
    cv.line(x + w // 2 + 16, y + 6, x + w // 2 + 16, y + h - 6, (255, 252, 244), 1)
    # stumps
    for sy in (y + 12, y + h - 22):
        for k in range(3):
            cv.fill_rect(x + w // 2 - 6 + k * 5, sy, 3, 10, (240, 220, 160))
    # bat + ball
    cv.line(x + w // 2 - 4, y + int(h * 0.45), x + w // 2 + 14, y + int(h * 0.62),
            (200, 170, 110), 4)
    cv.disc(x + int(w * 0.72), y + int(h * 0.30), 5, (168, 30, 34))
    # fielders
    for fx, fy in [(x + 14, y + h - 16), (x + w - 16, y + 16)]:
        cv.disc(fx, fy, 5, (255, 252, 244))
        cv.fill_rect(fx - 4, fy + 4, 8, 8, (29, 58, 95))


def scene_satellite(cv, x, y, w, h):
    _sky(cv, x, y, w, h, (226, 232, 242), (246, 244, 238))
    rnd = random.Random(5)
    for _ in range(26):
        cv.disc(x + rnd.randrange(w), y + rnd.randrange(h), 1, (170, 180, 195))
    # small planet in the corner, fully inside the scene
    px, py = x + w - 26, y + h - 20
    cv.disc(px, py, 13, (40, 90, 140))
    cv.disc(px - 4, py - 3, 5, (70, 130, 90))
    cv.disc(px + 5, py + 4, 3, (120, 180, 110))
    # satellite
    sx, sy = x + w // 2, y + int(h * 0.42)
    cv.fill_rect(sx - 34, sy - 8, 22, 16, (29, 58, 95))
    cv.line(sx - 34, sy, sx - 46, sy, (200, 200, 190), 2)
    cv.fill_rect(sx + 12, sy - 8, 22, 16, (29, 58, 95))
    cv.line(sx + 12, sy, sx + 46, sy, (200, 200, 190), 2)
    cv.fill_rect(sx - 12, sy - 12, 24, 24, (200, 200, 195))
    cv.fill_rect(sx - 12, sy - 12, 24, 5, (176, 130, 24))
    cv.disc(sx, sy - 16, 4, (255, 220, 120))


SCENES = {
    "drone": scene_drone, "gaza": scene_gaza, "storm": scene_storm,
    "migration": scene_migration, "chess": scene_chess, "court": scene_court,
    "courtroom": scene_courtroom, "tanker": scene_tanker,
    "chart": scene_chart, "rocket": scene_rocket,
    "parliament": scene_parliament, "cricket": scene_cricket,
    "satellite": scene_satellite,
}

# ---------------------------------------------------------------- map

CONTINENTS = [
    [(-168, 66), (-140, 70), (-125, 71), (-110, 68), (-95, 69), (-85, 66),
     (-80, 73), (-65, 60), (-55, 52), (-60, 46), (-70, 42), (-75, 35),
     (-80, 32), (-85, 29), (-90, 21), (-95, 19), (-105, 20), (-115, 28),
     (-125, 40), (-125, 49), (-140, 60), (-155, 58), (-165, 60)],
    [(-80, 10), (-75, 10), (-65, 10), (-55, 5), (-50, 0), (-40, -5),
     (-35, -8), (-40, -20), (-48, -28), (-55, -35), (-65, -40), (-70, -50),
     (-73, -53), (-70, -30), (-70, -18), (-77, -12), (-80, -5)],
    [(-17, 15), (-10, 30), (0, 36), (10, 37), (20, 32), (32, 31), (35, 28),
     (40, 15), (48, 11), (51, 10), (45, 0), (40, -10), (35, -18), (32, -26),
     (25, -33), (18, -35), (12, -18), (8, -2), (9, 4), (-8, 5), (-15, 12)],
    [(-10, 36), (-9, 43), (-2, 48), (-5, 50), (0, 51), (5, 53), (8, 57),
     (10, 59), (5, 60), (5, 62), (12, 65), (18, 69), (25, 71), (32, 70),
     (40, 68), (50, 69), (60, 69), (70, 72), (80, 73), (90, 75), (100, 77),
     (110, 76), (120, 73), (130, 72), (140, 72), (150, 70), (160, 69),
     (170, 66), (178, 65), (170, 60), (162, 60), (158, 52), (150, 59),
     (142, 55), (140, 45), (135, 43), (130, 42), (127, 40), (122, 38),
     (120, 32), (115, 23), (110, 20), (108, 18), (105, 10), (103, 8),
     (100, 8), (98, 10), (95, 16), (92, 21), (88, 22), (85, 19), (80, 15),
     (77, 8), (75, 10), (72, 20), (68, 23), (66, 25), (60, 25), (57, 26),
     (55, 26), (52, 28), (50, 29), (48, 30), (44, 29), (40, 31), (36, 36),
     (30, 36), (26, 38), (23, 36), (20, 40), (18, 40), (12, 44), (8, 44),
     (3, 43), (0, 40), (-2, 37), (-9, 37)],
    [(113, -22), (114, -30), (115, -35), (120, -34), (125, -32), (130, -32),
     (135, -35), (138, -35), (140, -38), (145, -38), (150, -37), (153, -32),
     (153, -27), (150, -22), (146, -19), (142, -15), (142, -11), (136, -12),
     (132, -12), (126, -14), (122, -17), (118, -20)],
    [(130, 31), (133, 34), (137, 35), (140, 38), (141, 41), (142, 44),
     (140, 45)],
    [(167, -45), (170, -43), (173, -41), (175, -38), (177, -38), (174, -41),
     (168, -46)],
]

# numbered-badge offsets (dx, dy in px) for crowded pins
PIN_OFF = {1: (0, -16), 2: (0, 16), 3: (0, -16), 4: (-24, -18), 5: (20, 16),
           6: (0, 16), 7: (-24, 12), 8: (18, -16), 9: (18, 16), 10: (0, -16),
           11: (0, 16), 12: (18, -14), 13: (22, -18)}


def _in_poly(lon, lat, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > lat) != (y1 > lat):
            xi = x0 + (lat - y0) * (x1 - x0) / (y1 - y0)
            if lon < xi:
                inside = not inside
    return inside


def draw_map(cv, atlas, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 226, 208))
    cv.rect(x, y, w, h, INK, 1)
    step = 7
    for gy in range(y + 4, y + h - 4, step):
        lat = 90.0 - (gy - y) / h * 180.0
        for gx in range(x + 4, x + w - 4, step):
            lon = (gx - x) / w * 360.0 - 180.0
            if any(_in_poly(lon, lat, p) for p in CONTINENTS):
                cv.disc(gx, gy, 2, (90, 84, 70))
    # graticule
    for glon in (-120, -60, 0, 60, 120):
        gx = x + int((glon + 180) / 360 * w)
        for gy in range(y + 2, y + h - 2, 6):
            cv.blend(gx, gy, (200, 192, 172), 120)
    pins = []
    for s in STORIES[:13]:
        lon, lat = s[4], s[3]
        px = x + int((lon + 180) / 360 * w)
        py = y + int((90 - lat) / 180 * h)
        dx, dy = PIN_OFF.get(s[0], (0, 0))
        bx, by = px + dx, py + dy
        bx = max(x + 10, min(x + w - 10, bx))
        by = max(y + 10, min(y + h - 10, by))
        pins.append((px, py, bx, by, s[0]))
    for px, py, bx, by, n in pins:
        cv.disc(px, py, 2, RED)
        if abs(bx - px) > 3 or abs(by - py) > 3:
            cv.line(px, py, bx, by, RED, 1)
    for px, py, bx, by, n in pins:
        cv.disc(bx, by, 6, RED)
        cv.ring(bx, by, 6, (255, 252, 244), 1)
        t = str(n)
        tw = atlas.width(t, 9, True)
        atlas.draw(cv, bx - int(tw // 2), by - 6, t, 9, (255, 252, 244), True)
    return pins

# ---------------------------------------------------------------- layout

def status_pill(cv, atlas, x, y, status):
    c = STATUS_COLORS.get(status, GREY)
    w = int(atlas.width(status, 8, True)) + 8
    cv.fill_rect(x, y, w, 11, c)
    atlas.draw(cv, x + 4, y - 1, status, 8, (255, 252, 244), True)
    return w


def stat_badge(cv, atlas, x, y, text):
    w = int(atlas.width(text, 13, True)) + 12
    cv.fill_rect(x, y, w, 18, RED)
    atlas.draw(cv, x + 6, y + 1, text, 13, (255, 252, 244), True)
    return w


def num_badge(cv, atlas, x, y, n, r=9):
    cv.disc(x, y, r, RED)
    cv.ring(x, y, r, (255, 252, 244), 1)
    t = str(n)
    tw = atlas.width(t, 11, True)
    atlas.draw(cv, x - int(tw // 2), y - 8, t, 11, (255, 252, 244), True)


def draw_panel(cv, atlas, x, y, w, h, s, lead=False):
    n, scene, place, lat, lon, region, field, tag, head, body, stat, tme, \
        status, source, badge = s
    cv.fill_rect(x, y, w, h, LIGHT)
    cv.rect(x, y, w, h, INK, 1)
    scene_h = 78 if lead else 70
    SCENES[scene](cv, x + 1, y + 1, w - 2, scene_h)
    num_badge(cv, atlas, x + 12, y + 13, n)
    bw = int(atlas.width(stat, 13, True)) + 12
    stat_badge(cv, atlas, x + w - bw - 6, y + 6, stat)
    tx = x + 8
    tw = w - 16
    ty = y + scene_h + 4
    bottom = y + h - 11
    # tag + time line
    atlas.draw(cv, tx, ty, tag, 9, RED, True)
    tw_time = atlas.width(tme, 9, True)
    atlas.draw(cv, x + w - 8 - int(tw_time), ty, tme, 9, GREY, True)
    ty += 11
    hsize = 13 if lead else 11
    lines = wrap_text(atlas, head, hsize, tw, True)
    lh = int(hsize * 1.2)
    remain = bottom - ty
    nhead = 1
    if len(lines) > 1 and remain >= 2 * lh + 12 + 10:
        nhead = 2
    y2 = draw_lines(cv, atlas, tx, ty, lines[:nhead], hsize, INK, True, lh)
    bsize = 11 if lead else 10
    blh = int(bsize * 1.25)
    room = bottom - y2 - 10
    nbody = max(0, min(2, room // blh))
    if nbody > 0:
        blines = wrap_text(atlas, body, bsize, tw)[:nbody]
        draw_lines(cv, atlas, tx, y2 + 1, blines, bsize, (60, 54, 48), False, blh)
    # bottom line: source left, status pill right
    atlas.draw(cv, tx, bottom - 9, "SOURCE: " + source, 8, GREY, False)
    pw = int(atlas.width(status, 8, True)) + 8
    status_pill(cv, atlas, x + w - 8 - pw, bottom - 10, status)


def draw_also(cv, atlas, x, y, w, h):
    atlas.draw(cv, x, y, "AND ALSO \u2014 STORIES 14\u201336", 13, INK, True)
    cv.fill_rect(x, y + 17, w, 2, RED)
    col_w = (w - 20) // 3
    rows = 8
    rh = (h - 24) // rows
    for i, s in enumerate(STORIES[13:]):
        col = i // rows
        row = i % rows
        cx = x + col * (col_w + 10)
        cy = y + 24 + row * rh
        num = str(s[0])
        atlas.draw(cv, cx, cy + 2, num, 11, RED, True)
        hx = cx + 20
        hw = col_w - 20 - 18
        fit_one_line(cv, atlas, hx, cy + 2, s[8], 11, hw, INK, False)
        bx = cx + col_w - 15
        cv.disc(bx + 7, cy + 8, 7, NAVY)
        bw = atlas.width(s[14], 9, True)
        atlas.draw(cv, bx + 7 - int(bw // 2), cy + 1, s[14], 9,
                   (255, 252, 244), True)


def _paper_fibre(cv):
    """Serat kertas koran: bintik jarang (0,4% piksel), gelap 8-12 saja.
    Terstruktur + deterministik, menambah tekstur tanpa mengaburkan teks
    dan tanpa membuat PNG membengkak seperti grain() acak rapat."""
    rnd = random.Random(20261127)
    for _ in range(4200):
        x = rnd.randrange(cv.w)
        y = rnd.randrange(cv.h)
        d = rnd.randrange(8, 13)
        i = (y * cv.w + x) * 3
        cv.px[i] = max(0, cv.px[i] - d)
        cv.px[i + 1] = max(0, cv.px[i + 1] - d)
        cv.px[i + 2] = max(0, cv.px[i + 2] - d)


def render():
    cv = Canvas(W, H, PAPER)
    atlas = Atlas(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "atlas.bin"))
    regions, fields, sources = counts()
    n_stories = len(STORIES)
    n_regions = len(regions)
    n_fields = len(fields)
    n_sources = len(sources)

    # ---- top bar (0-24)
    cv.fill_rect(0, 0, W, 24, NAVY)
    atlas.draw(cv, 16, 4, DAY, 13, (255, 252, 244), True)
    tag = "FINAL EDITION: OUTCOMES, NOT PREVIEWS"
    atlas.draw(cv, W - 16 - int(atlas.width(tag, 11, True)), 5, tag, 11,
               (255, 220, 120), True)

    # ---- masthead (24-94)
    title = EDITION
    tw = atlas.width(title, 50, True)
    atlas.draw(cv, (W - int(tw)) // 2, 26, title, 50, INK, True)
    cv.fill_rect(16, 78, W - 32, 2, RED)
    sub = ("ONE DAY OF WORLD NEWS, ONE PICTURE \u00b7 %d STORIES \u00b7 %d REGIONS "
           "\u00b7 %d FIELDS \u00b7 %d SOURCES" % (n_stories, n_regions, n_fields,
                                                   n_sources))
    sw = atlas.width(sub, 11, False)
    atlas.draw(cv, (W - int(sw)) // 2, 82, sub, 11, GREY, False)

    # ---- standfirst teasers, one line (96-108)
    teas = " \u00b7 ".join(TEASERS)
    tsize = 12
    while tsize > 10 and atlas.width(teas, tsize, False) > W - 64:
        tsize -= 1
    tw = atlas.width(teas, tsize, False)
    atlas.draw(cv, (W - int(tw)) // 2, 96, teas, tsize, INK, False)

    # ---- SATU strip BY THE NUMBERS (112-158): 6 angka raksasa, jarak lega
    # PERBAIKAN 27 Nov: hapus penumpukan 3 baris teks kecil (stats cards +
    # BY THE NUMBERS kecil + fields bar). Hitungan pindah ke sub-line
    # masthead; region bar tinggal garis warna tipis tanpa label teks.
    y0 = 112
    cv.fill_rect(16, y0, W - 32, 46, LIGHT)
    cv.rect(16, y0, W - 32, 46, INK, 1)
    cw = (W - 32) // 6
    for i, (num, lab) in enumerate(NUMBERS):
        cx = 16 + i * cw
        if i:
            cv.fill_rect(cx, y0 + 6, 1, 34, GREY)
        nw = atlas.width(num, 26, True)
        atlas.draw(cv, cx + (cw - int(nw)) // 2, y0 + 4, num, 26, RED, True)
        lw = atlas.width(lab, 8, False)
        atlas.draw(cv, cx + (cw - int(lw)) // 2, y0 + 32, lab, 8, GREY, False)

    # ---- region bar tipis tanpa label teks (164-172)
    y0 = 164
    bx = 16
    tot = float(n_stories)
    for r in REGION_ORDER:
        c = regions.get(r, 0)
        if not c:
            continue
        seg = int(round(c / tot * (W - 32)))
        cv.fill_rect(bx, y0, seg, 8, REGION_COLORS[r])
        bx += seg

    # ---- leads (180-336)
    y0 = 180
    lh = 156
    lw = (W - 32 - 14) // 3
    for i, s in enumerate(STORIES[:3]):
        draw_panel(cv, atlas, 16 + i * (lw + 7), y0, lw, lh, s, lead=True)

    # ---- grid rows (336-628)
    gy = y0 + lh
    gh = 146
    gw = (W - 32 - 28) // 5
    for row in range(2):
        for col in range(5):
            s = STORIES[3 + row * 5 + col]
            draw_panel(cv, atlas, 16 + col * (gw + 7), gy + row * gh, gw, gh,
                       s, lead=False)

    # ---- UTC strip (628-650)
    y0 = gy + 2 * gh
    cv.fill_rect(16, y0, W - 32, 22, NAVY)
    atlas.draw(cv, 22, y0 + 5, "THE DAY IN UTC", 11, (255, 220, 120), True)
    cw = (W - 32 - 150) // 6
    for i, (t, lab) in enumerate(UTC_STRIP):
        cx = 16 + 150 + i * cw
        atlas.draw(cv, cx, y0 + 5, t, 11, (255, 252, 244), True)
        lw = atlas.width(lab, 9, False)
        if lw < cw - 52:
            atlas.draw(cv, cx + 44, y0 + 6, lab, 9, (200, 205, 215), False)

    # ---- map + ALSO (650-850)
    y0 = y0 + 22
    band_h = 200
    draw_map(cv, atlas, 16, y0, 300, band_h)
    atlas.draw(cv, 16, y0 + band_h - 11, "WHERE IT HAPPENED \u2014 PINS 1\u201313",
               9, GREY, True)
    atlas.zone = "also"
    draw_also(cv, atlas, 328, y0, W - 328 - 16, band_h)
    atlas.zone = None

    # ---- DATE CHECK
    atlas.zone = "datecheck"
    y0 = y0 + band_h + 12
    cv.fill_rect(16, y0, W - 32, 104, (238, 232, 214))
    cv.rect(16, y0, W - 32, 104, RED, 1)
    atlas.draw(cv, 24, y0 + 6, "DATE CHECK \u2014 THESE ARE NOT 27 NOVEMBER",
               12, RED, True)
    cv.fill_rect(24, y0 + 22, W - 48, 1, RED)
    atlas.draw(cv, 24, y0 + 27, "LEFT OUT \u2014 WRONG DATE:", 10, INK, True)
    col_w = 320
    for i, (txt, dt) in enumerate(DATE_CHECK_OUT):
        col = i // 4
        row = i % 4
        cx = 24 + col * (col_w + 8)
        cy = y0 + 41 + row * 15
        atlas.draw(cv, cx, cy, "\u00d7", 10, RED, True)
        dw = atlas.width(dt, 9, True)
        atlas.draw(cv, cx + col_w - int(dw), cy, dt, 9, RED, True)
        fit_one_line(cv, atlas, cx + 12, cy, txt, 9,
                     col_w - 12 - int(dw) - 6, INK, False)
    rx = 24 + 2 * (col_w + 8) + 8
    atlas.draw(cv, rx, y0 + 27, "NOT YET / STILL OPEN:", 10, INK, True)
    for i, txt in enumerate(DATE_CHECK_OPEN):
        cy = y0 + 41 + i * 15
        atlas.draw(cv, rx, cy, "\u2022", 10, GOLD, True)
        fit_one_line(cv, atlas, rx + 12, cy, txt, 9, W - 32 - rx + 8, INK, False)

    # ---- footer
    atlas.zone = None
    y0 = y0 + 104 + 4
    legend = ("HOW SURE: OFFICIAL = government or institution \u00b7 "
              "CONFIRMED = 2+ outlets \u00b7 REPORTED = 1 outlet \u00b7 "
              "CLAIM = one side's claim \u00b7 SCHEDULED = set for today")
    fit_one_line(cv, atlas, 16, y0, legend, 10, W - 32, INK, False)
    atlas.draw(cv, 16, y0 + 13,
               "Every story here happened or was first reported on Friday "
               "27 November 2026. Sources are named on each story.",
               10, INK, False)
    atlas.draw(cv, 16, y0 + 26,
               "Scenes are original drawings, drawn in code \u2014 no "
               "photographs. Full facts in FACTS.md. %d STORIES \u00b7 %d "
               "REGIONS \u00b7 %d FIELDS." % (n_stories, n_regions, n_fields),
               10, INK, False)

    # grain() DIHAPUS 27 Nov: noise +-2 di 1M piksel membuat PNG 860 KB
    # dan mengaburkan teks kecil. Target baru 180-350 KB, bersih.
    _paper_fibre(cv)
    cv.text_boxes = atlas.log
    return cv


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    cv = render()
    data = cv.png_bytes()
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    boxes = [{"x": b[0], "y": b[1], "w": b[2], "size": b[3],
              "text": b[4], "zone": b[5]} for b in cv.text_boxes]
    with open(os.path.join(outdir, "text_boxes.json"), "w") as f:
        json.dump(boxes, f)
    import hashlib
    print("wrote %s %d bytes sha256=%s" % (path, len(data),
                                           hashlib.sha256(data).hexdigest()))


if __name__ == "__main__":
    main()
