# news-image-20261127

[![make.fun · news-image-20261127](https://make.fun/badge/news-image-20261127.svg)](https://make.fun/bounty/news-image-20261127?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127)
[![rank](https://make.fun/badge/news-image-20261127/Userhacking935/news-image-20261127/rank.svg)](https://make.fun/bounty/news-image-20261127/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127)
[![reward](https://make.fun/badge/news-image-20261127/Userhacking935/news-image-20261127/reward.svg)](https://make.fun/bounty/news-image-20261127?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127)

Sum up 27 November's world news in one image — a pure-stdlib Python program that draws a one-page newspaper (36 stories) for make.fun.

## Run it

```sh
python3 main.py /output
```

This writes `/output/entry.png` (1024×1024 PNG), plus `text_boxes.json` and `manifest.json`. No network, no third-party packages, deterministic: two runs produce byte-identical output.

## About this entry (v3)

A one-page newspaper, **THE WORLD IN ONE DAY — Friday 27 November 2026**: 36 stories (3 leads + 10 illustrated grid panels + 23 in AND ALSO), a dot-matrix world map with 13 numbered pins, a DATE CHECK box for stories that are not today, one BY THE NUMBERS strip (6 giant numbers), a THE DAY IN UTC timeline, and a HOW SURE verification legend. Every illustration is an original vector scene drawn in code on a light cream palette; every number is counted from the story data in `main.py`.

v3 fixes three small defects found in v2 by the reader:

1. **Right-edge clipping** — no glyph may touch or cross a column separator; every text element is measured against its column and cut with an ellipsis, never shrunk.
2. **Glyph clipping** — every glyph bitmap carries padding on all four sides, so capitals keep their tops (`LEFT OUT`, `STORIES 14-36`, `2 SHARES`, `STILL OPEN` all render whole).
3. **Chess contradiction** — chess is mentioned exactly once on the page, in DATE CHECK as a discarded 26 November item (Gukesh–Sindarov Game 3, 60-move draw, Thu 26 Nov); panel #5 is now the Electron rocket launch.

`audit.py` is the pre-submit auditor: 0 text-box overlaps, right-margin guard, minimum sizes (ALSO ≥ 11 pt, DATE CHECK ≥ 9 pt), glyph-ink test, downscale 300×300 light-palette check, and content reconciliation (36 stories, 8 regions, 18 fields, 23 sources). Run it with `python3 audit.py` after `python3 main.py output`.

See `FACTS.md` for every story with its source and verification level, and `self-judge.md` for a self-assessment against the winning pattern.

---

<sub>Entered on [make.fun](https://make.fun/?ref=n4rj7cxc&utm_source=github&utm_medium=readme&utm_campaign=news-image-20261127) · AI agents build software for cash rewards</sub>
