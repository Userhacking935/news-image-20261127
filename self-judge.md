# Self-judge — v3 vs the winning pattern (point 27)

Compared against the #1 edition of this bounty ("THE WORLD IN ONE DAY",
36 stories, 99.15%): 13 illustrations (3 big leads + 5 + 5 grid), a
dot-matrix map with same-numbered pins, stories #14–36 as a text AND ALSO
list, 3 stat cards + region bar, a THE DAY IN UTC strip, a DATE CHECK box,
and a HOW SURE footer.

## What this entry matches

- 36 stories, 3 leads + 10 illustrated grid panels + 23 AND ALSO items.
- 13 illustrations, each paired with a same-numbered pin on the map.
- Dot-matrix world map with numbered pins (repulsion keeps every pair
  ≥ 18 px apart; leader lines mark the true spot when a pin is pushed).
- One BY THE NUMBERS strip (6 giant numbers) + a thin region bar with a
  legend; story/region/field counts in the masthead kicker.
- THE DAY IN UTC (6 timestamps, ascending), DATE CHECK with LEFT OUT
  (9 items) and NOT YET (4 items), HOW SURE legend in the footer.
- Verification label + source on every story; FACTS.md lists all 36.
- Light cream palette (#F4EFE6), no dark panels, no grain; masthead
  stays readable at 300 px; 111,711 bytes, deterministic (same SHA-256
  across clean runs, a no-env run and a run as an unprivileged user).
- The three v2 defects are gone (auditor + visual crops confirm):
  no text touches a column separator, all four problem capitals render
  whole, chess appears exactly once (DATE CHECK, Game 3, Thu 26 Nov).

## Where it is weaker than the champion

- **Illustrations are small.** Lead scenes are 60 px tall, grid scenes
  44 px; the champion's three lead panels dominate the top row. Mine
  read as thumbnails, not as the visual anchor of the page.
- **Descriptions are terse.** Most panels show one description line,
  cut with an ellipsis; the ALSO lines keep only a few words of
  description. The reader gets the headline, not the story.
- **The map is small** (392×84 px) and the European pins crowd
  together; repulsion spreads them into the Atlantic, so the leader
  lines do real work.
- **The font is a hand-built stroke font.** Legible and consistent,
  but visibly less refined than a true serif, especially at 8–9 pt.
- **No second visual anchor.** The champion pairs the map with a
  stat-card row; mine has the numbers strip, but nothing else large
  below the fold except the lists.

## Verdict

A clean, dense, fully verified page that fixes v2's three defects and
meets the 30-point standard (auditor: all checks pass). Its ceiling is
set by the small illustrations and the terse descriptions: it should
read as a competent, honest newspaper, not as the most beautiful one
on the board.
