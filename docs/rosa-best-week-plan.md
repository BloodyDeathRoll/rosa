# Best spots this week, by level - plan

**Status: BUILT 2026-12-04.** The owner picked the world map (round 2, version 2). On a phone the map runs edge to edge, with the title and the four level tabs over it as white-on-dark pills, all four in one row. Code: `pipeline/src/rosa_pipeline/best.py`, `rosa-pipeline best`, `web/src/components/BestWeek.tsx`, and step 2c of `deploy/oracle/publish.sh`.

## What it does

The home page keeps exactly what it shows today. A new section at the top, under the greeting, is titled "Best spots this week". It shows the top 5 spots worldwide to surf in the next 7 days for each surfer level: Beginner, Intermediate, Expert and Pro. It must look different from the standard spot cards. The pipeline works the lists out once a day, and the web only shows them.

## Owner decisions (2026-12-04)

- **Worldwide only.** There is no region scope and there are no chips.
- **Ties stay.** Ratings top out at 100, so many spots tie for first. Each level shows a small line such as "119 spots ranked the same" (the count of spots whose score equals #1's), and the tie-breaks below pick the five.
- **Beginner shows checked spots only.** A spot can be on the Beginner list only if its own record in `data/spots/*.yaml` sets `break_type: beach` and has no `hazards` or `level`. A type inherited from the region file does not count (OPEN-ITEMS 46c). That leaves 2,732 eligible spots. None of the 161 spots researched with `tools/spot-level` has Beginner as its lowest level.
- **Layout:** the world map, above today's content, which stays unchanged.

## The ranking rule (tested on live data, 2026-12-03 cycle)

1. **Level of each slot.** For every daylight slot in the spot's next 7 local days, take the level the spot page already shows (`dayLevel` in `web/src/spotFacts.ts`). Surf height `h_mid` against the cut-offs 1.0 / 1.8 / 3.0 m. The floor is the spot's own `level` if it has one, else Intermediate for any break that is not a beach.
2. **A spot qualifies for level L** if a slot at exactly level L rates Good or better (rating ≥ 50). For Beginner, the spot must also pass the checked-spot rule above.
3. **Score for L** = the best such slot's rating. Ties are broken by the number of Good-or-better slots at L across the week, then by that day's `confidence_score`.
4. **One spot per region**, so a list is never five neighbouring beaches.
5. **Fewer than 5 spots qualify:** show the ones that do. **None qualify:** show one line saying so.
6. **Each entry carries** the id, name, region, best day, surf range, wind, swell period and rating bucket of the best slot. It also carries the 7 per-day ratings at that level. Each level carries its tie count.

Result on that cycle (spots qualifying / tied with #1): Beginner 1,614 / 119, Intermediate 2,786 / 589, Expert 782 / 195, Pro 173 / 3.

## Where it is computed

- **`pipeline/src/rosa_pipeline/best.py`**, a pure function: published payloads plus the checked-beginner set in, `best.json` out. Fixture tests.
- **The level rule, mirrored.** `best.py` keeps its own `LEVEL_FROM_M`, and `test_best.py::test_cutoffs_match_the_web` fails if it ever differs from the one in `web/src/spotFacts.ts`. Moving the rule into the payload (`days[].level`) would have meant rewriting the spot page's `dayLevel` tests, so it was not done. Daylight is dawn to dusk from astral, as in `publish._daylight`. Only slots still in the future count.
- **The checked-beginner set** is `spots.beginner_checked()`. It reads each region file's YAML node tree, where a `break_type` on the spot's own row can still be told apart from one merged in by `<<: *anchor`.
- **Once a day.** `rosa-pipeline best` reads every payload in `data/out/spots` and writes `data/out/best.json` (about 4 KB; 14 s over 6,817 payloads on a workstation). `publish.sh` step 2c runs it only when `best.json` is missing or older than 20 h, so normally on the 02:20 UTC cycle (04:20 Israel). The other cycles ship the previous file. A failure keeps yesterday's file. Nothing between cycles wipes `data/out/best.json`: `run --all` prunes only `spots/*.json`.
- **Freshness.** The file carries `generated_at`. The web drops an entry once its best day is in the past at the spot, so a list can shrink by evening until the next morning's file.

## Web

- A new section on the home page (`TodayPage.tsx`), under the greeting. Everything below it stays as it is today. It fetches `best.json` on its own and renders nothing until the file exists, so first load stays under 2 s.
- The map is the Map tab's OpenFreeMap basemap since 2026-12-07 (maplibre, loaded once `best.json` is in, drawn still; `docs/UI.md`). It was Esri World Imagery tiles with no maplibre until then. A phone zooms past the world's width, so the map wraps side by side and centres on the selected level's spots, which keeps the pins visible across the date line. Since 2026-12-05 a phone shows the map alone (no list) with +/- zoom to 8x and drag to pan while zoomed (`docs/UI.md`).
- Every level has a shareable URL: `/?level=pro`. A tab click sets it with `replaceState`, and the page reads it on load.
- Hidden in swim mode, because these are surf ratings.
- Docs to update: `docs/UI.md`, `docs/SESSIONS.md`, `docs/OPEN-ITEMS.md`.

## Still open

- The cut-offs (1.0 / 1.8 / 3.0 m) are first values and do not read swell period (OPEN-ITEMS 46b). The lists inherit that.
- This is a ranking of spots, not a swell event, so it does not conflict with the rule that events reach users only by push. The wording never says "swell coming".
