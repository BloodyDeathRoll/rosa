# Session Handoff — 2026-12-07 (home map swap)

## Goal
Owner asks, in order: (1) on the dev server, swap the home page's satellite world map ("Best spots this week") for the graphic basemap the Map tab uses, with the title above the map and the whole section a third of the screen's height; (2) ship it to prod; (3) make the phone header's greeting text beside the logo mark 16px.

## Current State
- All three done, on main, live on https://rosa.surf.
  - `5f2016ad` feat(home): best spots map on the Map tab's basemap, title above it
  - `f129fb66` feat(home): phone greeting beside the logo mark at 16px
- Verified on the live site after the second deploy (Playwright, Firefox then Chromium, 390x844): `.brand-lead` 16px, `.best-week` 281 px of an 844 px screen, attribution reads "OpenFreeMap © OpenMapTiles Data from OpenStreetMap", 5 pins, 0 page errors.
- Verified on the dev server before shipping: phone light, phone dark, phone zoomed 8x, desktop 1440x900, both browsers. Pins sit on their coasts. 63 web tests pass, `tsc --noEmit` clean.
- Desktop greeting unchanged (37.4px page heading); measured.
- Working tree clean; this `handoff.md` is committed on main.
- Worktree branch is `test-dev-server-swap-8026a39f`; commits were pushed with `git push origin HEAD:main`.
- Not tested: a real phone; theme switch while the home page stays mounted (the map reads the theme once, at mount, as `LocationMap` in `SpotPage.tsx` does).

## Active Files
- `web/src/components/BestWeek.tsx` - home "Best spots this week"; now hands its view to a still maplibre map instead of drawing Esri tiles.
- `web/src/styles.css` - BEST SPOTS THIS WEEK block (title row, tabs, map box, theme colours); `.brand-lead` font size.
- `docs/UI.md` - "Best spots this week" paragraph updated to the new map and layout.
- `docs/rosa-best-week-plan.md` - the map bullet (line 38) updated.
- `docs/SESSIONS.md` - session entry appended.

## Changes Made This Session
1. **Map source.** `BestWeek.tsx` dropped the Esri `<img>` tile mosaic. A maplibre map (`loadMaplibre()`, `STYLE_URLS` + `ATTRIBUTION` from `pages/MapPage.tsx`) is created with `interactive: false` once `best.json` is in. The component kept all its own math (fit, wrap, zoom buttons, drag, DOM pins) and calls `map.jumpTo(view)` after every render. `view` = centre of the box unprojected from the component's 1024 px mercator world, zoom = `log2(2 * K)`. Why: smallest change, pins stay DOM links, no maplibre gestures to fight page scroll.
2. **Layout, phone.** Title has its own 44px row above the map (`TITLE_H = 44` in the component, `line-height: 44px` on `.best-week h2`). Map height = `round(vh / 3) - 44`. Tabs stay over the map's top (`.bw-tabs` absolute, `top: 54px`). `PAD` 96 -> 50 (only the tabs overlap the map now).
3. **Colours.** Things that assumed a dark photo now follow the theme: `.bw-dot`, `.bw-attr`, `.bw-none-map`, map box background. The dark top gradient (`.bw-map::before`) is gone. In dark theme under 900px the pills and zoom buttons use `#ffffff2e` (a dark pill vanished on the dark basemap).
4. **Greeting.** `.brand-lead` base size 20.6px -> 16px. The desktop override (37.4px) is untouched.
5. **Deploy route.** Both deploys were run by hand on the VM, not locally, because the VM build has `PRERENDER_FORECAST` (forecast text on all 6817 spot pages) and a local build does not. Command used, over `ssh ubuntu@82.70.253.255`:
   `cd ~/rosa; set -a; . ~/rosa/.env; set +a; git pull --ff-only origin main; cd web; npm ci --no-audit --no-fund --loglevel=error; PRERENDER_FORECAST="$HOME/rosa/data/out/spots" npm run deploy`
   Each run took about 2 minutes and printed "Aliased https://rosa.surf" and "prerender: forecast text on 6817 of 6817 spot pages". Finished 09:44 and 09:46 local (07:44Z, 07:46Z). The publish lock was free before the first run (checked with `flock -n ~/.rosa-publish.lock`).
6. The VM checkout was at `1e7f3a3f` before the first pull, so that pull also brought `41debe22`, `dd210250` and `9f2b7579` onto the VM.

## Failed Attempts
- `git push` was refused by `.githooks/pre-push`: `uv: command not found`. `uv` is at `~/.local/bin/uv`, not on this shell's PATH. Worked with `PATH="$HOME/.local/bin:$PATH" git push origin HEAD:main`. Not bypassed with `--no-verify`.
- A doc edit failed once because the shell's working directory had moved to `web/`; rerun from the repo root.
- Header screenshots were useless for checking the greeting: the first caught the splash, the second had the "Spot look wrong?" toast over the header (fresh browser profile). Used `getComputedStyle(...).fontSize` instead.
- No `playwright` package in this repo or the scratchpad. Used `/home/shahar/Projects/oneshot/node_modules/playwright-core/index.mjs` (1.62.1; its Firefox 1538 and Chromium 1234 are in `~/.cache/ms-playwright`). Firefox headless needs `firefoxUserPrefs: { "webgl.force-enabled": true }` or maplibre draws nothing; Chromium used `--use-gl=swiftshader --enable-unsafe-swiftshader`.

## Next Step
Nothing is owed. Wait for the owner's next ask. Seen during the work, not changed, each needs the owner's say:
- Phone, 1x: pin 1 can sit half off the left edge (measured centre x = -1 at 390 px with the 2026-12-07 beginner list). It comes from the centring and wrap math in `BestWeek.tsx` (`midLon`, `at()`), which this session did not touch.
- Phone: the attribution line can sit over a basemap label (seen over "South Pacific Ocean"). A text shadow was added; it helps little on the light map.
- The home page now loads maplibre (after `best.json`); before this session it loaded none. First-load time was not re-measured after the swap. To measure: the splash-lift timing method from the earlier 2026-12-07 session (`docs/SESSIONS.md`, first-load entry).
