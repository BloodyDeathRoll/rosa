# Session Handoff — 2026-12-04

## Goal
Home page top section "Best spots this week": the five best spots worldwide for each surfer level (Beginner, Intermediate, Expert, Pro) over the next 7 days, computed once a day by the pipeline and shown above the existing Today content.

## Current State
- Committed and pushed to main as `cff1d670` (feat(home): "Best spots this week" ...). Web deployed to Vercel project `rosa`; output said "Aliased https://rosa.surf". The live chunk `/assets/index-By-H-ikZ.js` contains "spots ranked the same" (checked with curl).
- The first web deploy (about 10:55 Israel time) ran without `PRERENDER_FORECAST`, so the spot pages lost their forecast text. At 13:55Z I rsynced the VM's `data/out/spots` (6,817 payloads) and redeployed with `PRERENDER_FORECAST` set. Checked: the live `/spot/1080-beach` is byte-identical to the local build and has its "surf forecast, next 7 days" section.
- `https://rosa-data-opal.vercel.app/data/best.json` returned 404 at about 10:55 Israel time. The section renders nothing until this file exists.
- The VM cycle that started 2026-12-04 08:20Z had pulled main before the push, so it did not build `best.json`. The 14:20Z cycle (16:20 Israel) should build it in `publish.sh` step 2c. The last three cycles took 4 h 15 to 4 h 30, so it should go live around 18:40Z (20:40 Israel). Not yet verified.
- Tests at the commit: 729 pipeline tests passed (lint included), 63 web tests passed, `tsc --noEmit` clean, `vite build` clean.
- Checked locally in Firefox, then Chromium, at 1440 and 390 px, against a local copy of the 2026-12-03 payloads. Not yet seen on the live site with real `best.json`.

## Active Files
- `pipeline/src/rosa_pipeline/best.py`: ranks the published payloads into `data/out/best.json` (about 4 KB, 14 s over 6,817 payloads).
- `pipeline/src/rosa_pipeline/cli.py`: `rosa-pipeline best` command.
- `pipeline/src/rosa_pipeline/spots.py`: `beginner_checked()` reads the YAML node tree, so a spot's own `break_type` is told apart from a `<<:` region default.
- `pipeline/tests/test_best.py`: 7 tests, one of which pins the level cut-offs to `web/src/spotFacts.ts`.
- `deploy/oracle/publish.sh`: step 2c runs `best` only when `best.json` is missing or older than 20 h (`find -mmin -1200`).
- `web/src/components/BestWeek.tsx`: the section (tabs, Esri World Imagery z2 map with numbered blue pins, ranked list, tie line).
- `web/src/api.ts`: fetches `${DATA_BASE}/data/best.json`.
- `web/src/pages/TodayPage.tsx`: mounts BestWeek under the greeting.
- `web/src/styles.css`: styles under "BEST SPOTS THIS WEEK" at the end of the file.
- `docs/rosa-best-week-plan.md`: plan and ranking rule. `docs/UI.md` and `docs/SESSIONS.md` have 2026-12-04 entries.

## Changes Made This Session
1. Round 1 mockups (3 layouts: level list, week cards, ladder). The owner rejected all three: keep today's home page exactly and add one distinct top section.
2. Round 2 mockups (satellite band, world map, name board), shown on a frozen copy of live rosa.surf. The owner chose the world map; the desktop version was approved as is.
3. Mobile revisions requested by the owner: the map runs full width (100vw); the title and tabs sit over the map in white; all four tabs fit without swiping; then the tabs moved closer to the title and became pills on a dark see-through background, the selected one white.
4. Owner decisions (2026-12-03/04): worldwide only; Beginner uses checked spots only (the spot's own row sets `break_type: beach` and lists no hazards; 2,732 spots); show a small "N spots ranked the same" line, because ratings stop at 100 and many spots tie.
5. Built: pipeline module, CLI command, publish.sh step, web component. One spot per region in each list. A spot drops off once its best day has passed at the spot. The section is hidden in swim mode. The level is in the URL as `?level=`.
6. Level cut-offs (1.0 / 1.8 / 3.0 m) are copied in Python, and a test checks they still match `spotFacts.ts`. Moving the rule fully into the pipeline would have meant rewriting the spot page's tests.
7. Phone map fix: z2 is wider than a phone, so New Zealand's pins were cut off. The map now centres on the selected level's spots and wraps across the date line.
8. Rebased onto main (5 new data commits). `docs/SESSIONS.md` had a conflict: both entries were kept, and main's version of the 2026-12-03 location-map entry was used.

## Failed Attempts
- Headless Firefox sat on the splash screen: Today waits for a location answer that headless never gives. It needs a location set in the test browser. This was not a code bug.
- The first phone map cut off pins 1 to 4 (New Zealand). Fixed by centring on the pins and wrapping (item 7).
- `uv` is not on PATH in non-login shells. Use `~/.local/bin/uv`.
- The worktree had no `web/.vercel/project.json`. It was copied from `~/Projects/rosa/web/.vercel/project.json` (projectName "rosa") before the deploy.

## Next Step
1. After about 18:40Z on 2026-12-04, run `curl -s https://rosa-data-opal.vercel.app/data/best.json | head -c 500` and expect 200 with four levels. Then open https://rosa.surf in Firefox, then Chrome, at phone and desktop widths.
2. If it is still 404: `ssh ubuntu@82.70.253.255 'grep -n "best\|warn" ~/rosa/publish.log | tail'` and check that step 2c ran in the 14:20Z cycle.
3. Ideas noted but not done: a finer ranking to break the ties at 100; a `/best/<level>` path instead of `?level=`.
