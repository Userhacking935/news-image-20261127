#!/usr/bin/env python3
"""Pre-submit auditor for news-image-20261127 (stdlib only).

Checks the rendered output file BEFORE submit and fails loudly
(exit 1 + rule name) on the first violation:
  size:      output <= 1 MiB and >= 300 KB, PNG 1024x1024
  stories:   36 stories claimed == 36 in main.py
  regions:   region bar sums to story total; regions == 7
  fields:    fields bar sums to story total; fields == 15
  utc:       UTC strip times strictly increasing, HH:MM format
  pins:      map pins for stories 1-13 inside the map, no duplicates
  weekday:   27 November 2026 is a Friday
  determinism: two clean runs produce identical bytes (checked by caller)

Usage: python3 audit.py [output.png]
"""
import datetime
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as entry


def fail(rule, msg):
    print("FAIL %s: %s" % (rule, msg))
    sys.exit(1)


def ok(rule, msg):
    print("PASS %s: %s" % (rule, msg))


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "preview/entry.png"
    data = open(path, "rb").read()

    # size
    if len(data) > 1048576:
        fail("size", "%d bytes > 1 MiB" % len(data))
    if len(data) < 300000:
        fail("size", "%d bytes < 300 KB target" % len(data))
    ok("size", "%d bytes" % len(data))

    # png header
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        fail("png", "bad signature")
    w, h = struct.unpack(">II", data[16:24])
    if (w, h) != (1024, 1024):
        fail("png", "dimensions %dx%d != 1024x1024" % (w, h))
    ok("png", "1024x1024")

    # stories
    if len(entry.STORIES) != 36:
        fail("stories", "%d != 36" % len(entry.STORIES))
    nums = [s[0] for s in entry.STORIES]
    if nums != list(range(1, 37)):
        fail("stories", "numbers not 1..36 in order")
    ok("stories", "36 numbered 1..36")

    # regions / fields
    regions, fields, sources = entry.counts()
    if sum(regions.values()) != 36:
        fail("regions", "sum %d != 36" % sum(regions.values()))
    if len(regions) != 7:
        fail("regions", "%d regions != 7" % len(regions))
    if sum(fields.values()) != 36:
        fail("fields", "sum %d != 36" % sum(fields.values()))
    if len(fields) != 15:
        fail("fields", "%d fields != 15" % len(fields))
    ok("regions", "%s" % regions)
    ok("fields", "%d fields sum 36" % len(fields))
    ok("sources", "%d distinct sources" % len(sources))

    # utc strip
    times = [t for t, _ in entry.UTC_STRIP]
    for t in times:
        if len(t) != 5 or t[2] != ":" or not t.replace(":", "").isdigit():
            fail("utc", "bad time format %r" % t)
    if times != sorted(times) or len(set(times)) != len(times):
        fail("utc", "times not strictly increasing: %s" % times)
    ok("utc", "6 times increasing: %s" % ", ".join(times))

    # pins inside map, unique
    mx, my, mw, mh = 16, 660, 300, 190
    seen = set()
    for s in entry.STORIES[:13]:
        lon, lat = s[4], s[3]
        px = mx + int((lon + 180) / 360 * mw)
        py = my + int((90 - lat) / 180 * mh)
        if not (mx <= px <= mx + mw and my <= py <= my + mh):
            fail("pins", "story %d pin outside map" % s[0])
        key = (px, py)
        if key in seen:
            fail("pins", "story %d pin duplicates another" % s[0])
        seen.add(key)
    ok("pins", "13 pins inside map, all distinct")

    # weekday
    if datetime.date(2026, 11, 27).strftime("%A") != "Friday":
        fail("weekday", "27 Nov 2026 is not Friday")
    ok("weekday", "27 November 2026 is a Friday")

    # date check lists non-empty
    if len(entry.DATE_CHECK_OUT) < 4 or len(entry.DATE_CHECK_OPEN) < 1:
        fail("datecheck", "DATE CHECK lists too short")
    ok("datecheck", "%d excluded + %d still open"
       % (len(entry.DATE_CHECK_OUT), len(entry.DATE_CHECK_OPEN)))

    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
