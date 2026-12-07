# Session Handoff — 2026-12-07

## Goal
rosa.surf took ~10 s to load in Firefox. Find the cause and make first load fast (no waiting).

## Current State
- Fixed, committed, pushed to main (`41debe22`), web deployed with `npm run deploy` (output "Aliased https://rosa.surf").
- Verified live on rosa.surf (Playwright 1.65.2, Firefox then Chromium, 390x844 and 1440x900):
  - Location prompt unanswered, phone: splash lifts 742-757 ms (3 runs); one earlier run 1778 ms. Desktop 860 ms. Was 10.4 s.
  - Location granted: ~800-820 ms.
  - Chromium phone, prompt unanswered: 667 ms. 0 page errors, 15 spot links rendered in both browsers.
- Side effect, by design: a first visitor with no saved fix, favorites or recents now sees spots planned from nothing (screenshot showed "Ollie's Point" first), then the list re-plans when the location fix lands.
- Also this session: removed `"advisorModel": "fable"` from `~/.claude/settings.json` at the user's request (backup `~/.claude/settings.json.bak-advisor`). Takes effect next session.

## Active Files
- `web/src/pages/TodayPage.tsx` - `posDone` state and `canPlan` gate removed; `plan` is built as soon as `index` is in.
- `docs/UI.md` - line ~30 "Today does not wait for the location" updated with the 2026-12-07 change.
- `docs/SESSIONS.md` - entry "SESSION 2026-12-07 - first visit no longer waits for location".

## Changes Made This Session
1. Measured rosa.surf in Firefox with an in-page timer (poll for `#splash.hide`, record `performance.now()`). Location granted: 0.9 s. Prompt unanswered: 10.4 s on phone and desktop = the 10 s hard cap in `dismissSplash` (`web/src/main.tsx`).
2. Cause: Today's `canPlan` required `posDone` when the visitor had no `rosa.home`, favorites or recents. An unanswered Firefox location prompt never resolves, so `signalReady()` never fired and only the cap lifted the splash. Yesterday's session (2026-12-06) removed the 1 s splash minimum, not the 10 s cap.
3. Fix: plan without waiting; `planToday` already handles `pos = null` with nothing known. The fix arriving later re-plans and fetches any missing spot payloads. `tsc` clean, vitest 63/63 pass.

## Failed Attempts
- First timing script waited on `!getElementById('splash')` right after `goto(..., {waitUntil:'commit'})`: it passed before the DOM existed and gave false ~340 ms readings. Use `addInitScript` polling for `#splash.hide` instead.
- Script outside the scratchpad `pw/` folder failed with `ERR_MODULE_NOT_FOUND` for `playwright`: run scripts from the folder holding `node_modules`.
- `pkill -f "vite --port 5277"` killed its own shell (exit 144), same as last session. The dev server may still be running on port 5277.

## Next Step
- Nothing open from this fix. Remaining load candidates from 2026-12-06 handoff, not decided (ask first): the 0.47 s splash fade (`#splash.hide` transition in `web/index.html`), gtag.js (183 KB) and splash.jpg (164 KB) competing with `index.json` on slow links, the serial HTML -> JS -> index.json -> spot JSONs chain.
- Play app portrait lock is still NOT live (Android source changed 2026-12-06, no new build uploaded).
- Local dev against live data: `VITE_DATA_BASE=https://rosa-data-opal.vercel.app npx vite --port <free port>` in `web/`. Push needs `PATH=$HOME/.local/bin:$PATH git push origin HEAD:main` (pre-push hook runs `uv`).
