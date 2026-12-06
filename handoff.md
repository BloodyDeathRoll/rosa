# Session Handoff — 2026-12-06 (home map, portrait lock, load time)

## Goal
Phone home page: the "Best spots this week" map one third of the screen tall, the level tab remembered, the app locked upright, and the launch faster (no splash minimum, `index.json` fetched once).

## Current State
- Three commits on main, pushed (`7e40e43b..e40c0e1d`), web deployed with `npm run deploy` (output "Aliased https://rosa.surf"):
  - `7f1fded8` feat(home): phone map a third of the screen tall, level remembered per device
  - `f38a7aab` feat(app): portrait only - web manifest and the Android TWA
  - `e40c0e1d` perf(load): splash lifts as soon as data is in, index.json fetched once at launch
- Verified live on rosa.surf (Playwright, 390x844, Firefox then Chromium, 2 runs each): splash fade starts the same ms the home content is in the DOM (~0.8 s), splash gone ~1.25-1.3 s (was 1.85 s); 1 `index.json` request (was 2). `https://rosa.surf/manifest.webmanifest` has `"orientation":"portrait"`.
- Verified on the dev server, Firefox then Chromium: map height = viewport/3 (222 px at 390x667, 281 px at 390x844); Expert picked, reload -> Expert; `?level=pro` -> Pro.
- NOT live: portrait lock in the Play app. The Android source is changed but no new build was made or uploaded to Play.
- A plain browser tab cannot be locked to portrait; the manifest applies to the installed PWA only.
- Remaining load cost (measured 2026-12-06, rosa.surf, Lighthouse "slow 4G" in Chromium): ~4.6 s to content. `index.json` (235 KB gz, 1.47 MB raw) finishes ~4.1 s, competing with gtag.js (183 KB) and splash.jpg (164 KB). Load is a serial chain: HTML -> JS -> index.json -> 5 spot JSONs -> render. The splash fade (0.47 s CSS transition) is still there. No change made for any of these.
- First visit with no saved GPS fix: Today waits on `getCurrentPosition` (timeout 8000 ms, `web/src/geo.ts`). Not changed.

## Active Files
- `web/src/components/BestWeek.tsx` - phone `H = Math.round(vh / 3)` with `vh = document.documentElement.clientHeight`; `LEVEL_KEY = "rosa.bestLevel"` in localStorage, `?level=` wins.
- `web/src/main.tsx` - `dismissSplash` waits only on fonts + `appReady` (10 s cap); `minShow` removed.
- `web/index.html` - `window.__ROSA_SPLASH_T` script removed; comment updated.
- `web/src/api.ts` - `fetchIndex` shares one in-flight promise (`indexInFlight`), cleared on settle.
- `web/vite.config.ts` - manifest `orientation: "portrait"`.
- `android/twa-manifest.json`, `android/app/build.gradle` - orientation `portrait`.
- `android/app/src/main/java/surf/rosa/app/LauncherActivity.java` - `SCREEN_ORIENTATION_PORTRAIT` on Android > O only (Oreo and below kept UNSPECIFIED: bubblewrap issue 496 crash).
- `docs/UI.md` - best-week paragraph: map a third of the screen tall.
- `docs/SESSIONS.md` - entry "SESSION 2026-12-06 - home map a third of the phone; portrait only" + same-day paragraph on level memory and load time.

## Changes Made This Session
1. Map height: was a fixed 340 px (about half a phone). Now viewport/3. Used `documentElement.clientHeight` (small viewport) so the map does not jump as the mobile URL bar slides.
2. Portrait lock (user asked mid-task): web manifest + TWA config.
3. Level memory: localStorage per device; a shared `?level=` link still wins; storage errors swallowed (private window).
4. Load time: measured before changing. On a fast line content was in the DOM at ~0.9 s but the splash held to 1.39 s (1 s minimum counted from first paint) and was gone at 1.85 s. User: the splash is a temp state, not an obstacle - drop the minimum.
5. `index.json` was downloaded twice at launch (two callers at the same moment; callers of `fetchIndex`: TodayPage, feedback.ts, SearchPage, SpotsPage, MapPage, SpotPage, DesktopBar, ChartsPage, RegionsPage). Deduped only in-flight, not cached for the session, because the index carries per-cycle ratings and a long-open app must pick up a new cycle.

## Failed Attempts
- Local dev showed "Loading..." forever with an empty `web/public/data`: Today needs `index.json` and a geolocation fix. Fix: run vite with `VITE_DATA_BASE=https://rosa-data-opal.vercel.app` (CDN sends `access-control-allow-origin: *`) and grant geolocation in the Playwright context. Routing `/data/**` through `page.route` did not help.
- Playwright versions 1.57-1.60 want browser builds not installed; `playwright@latest` (1.65.x) matches the installed `firefox-1572`; Chromium run with `executablePath` `~/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`. Scripts live in the session scratchpad (gone after the session).
- `git push` failed once: the pre-push hook (`~/Projects/rosa/.githooks/pre-push`) runs `uv`, not on PATH in this shell. Fix: `PATH=$HOME/.local/bin:$PATH git push origin HEAD:main`.
- `pkill -f "vite --port 5191"` killed its own shell (exit 144); start a new port instead.
- Worktree had no `web/.vercel/project.json`; copied from `~/Projects/rosa/web/.vercel/project.json` before `npm run deploy`.

## Next Step
- Ask the user whether to cut a new Play build so the TWA picks up portrait (`android/`, versionCode is still 1 in `android/app/build.gradle` and `android/twa-manifest.json` - check the Play console's current versionCode before building).
- If the user wants more load speed, the measured candidates (not decided, ask first): the 0.47 s splash fade (`#splash.hide` transition in `web/index.html`), gtag.js (183 KB) and splash.jpg (164 KB) competing with `index.json` on slow links, the serial HTML -> JS -> index -> spots chain, and the up-to-8 s first-visit GPS wait in `web/src/geo.ts`.
