# Session Handoff — 2026-11-30

## Goal
Diagnose Google Search Console's "soft 404" warning on rosa.surf, then raise how many sitemap pages get indexed (637 indexed of 5,232 at session start) on Google and Bing.

## Current State
- Soft 404: 4 spot pages (melnrage, torre-bank, butterfish-rock, shipwreck; crawled 2026-11-20..23). All answer 200 and render fully. Google's live test on melnrage passes ("URL is available to Google"). Fix deployed; "Validate fix" started in GSC 2026-11-30 (status "Started"). Result not known yet.
- Root cause found, not proven: `web/src/main.tsx` clears the prerendered shell text, so Google's rendered spot page had no heading and ~1.2 KB of mostly numbers; a failed forecast fetch leaves the top bar + one line. GSC does not show the crawled copy of a non-indexed page, so the exact crawl-time state was not seen.
- GSC index facts (2026-11-30): 4,246 "Discovered - currently not indexed" (never crawled), 188 "Crawled - currently not indexed", 4 soft 404, 2 redirect, 1 robots. Crawl stats: ~3.2K requests in 90 days, 137 ms avg, 96% 200, no host problems. Sitemap read 2026-11-28, success.
- Region pages LIVE on rosa.surf: `/regions` (287 regions by country), `/region/{slug}` (spots N->S). `/region/nope` answers 404. Sitemap now 5,520 URLs. Checked Firefox then Chromium at 390/1280 px (local preview) and live with curl.
- IndexNow LIVE: key file `https://rosa.surf/1491830e291c2f9c1bd32763776ae9d0.txt`; all 5,520 URLs submitted, answer 200 (first try 403 SiteVerificationNotCompleted). Sent list in `~/.cache/rosa-indexnow-sent.txt` on this workstation only.
- Bing Webmaster Tools already had the site and sitemap (5.2K discovered, sitemap read 2026-11-28).
- GSC Request indexing done 2026-11-30: `/regions` + 12 region pages (japan, california, hawaii, peru, south-africa-west, mexico, nsw-mid-north-coast, northland, portugal, taranaki, victoria, canary-islands). Then "Quota Exceeded".
- Pending queue: 53 URLs (top 25 spots by GA spot_view over 90 days, then 28 more region pages from galicia on) in the session scratchpad `queue.txt`, run by `run-queue.sh` via session-only cron job `477bf089` (daily 11:07, next 2026-12-01 11:37 local). THE CRON DIES WITH THIS SESSION. After /clear, the queue is not being worked.
- VM: `publish.sh` step 3b runs `npm run deploy`, which now ends with `scripts/indexnow.mjs`. Not yet observed on the VM; its first run there re-sends all URLs once (no cache on the VM).

## Active Files
- `web/src/pages/SpotPage.tsx` - spot name is `<h1 class="spot-top-name">`; `.spot-about` line (name, town, region link, how-it-works link) in loaded, loading and error states.
- `web/src/pages/RegionsPage.tsx` - new: `RegionsPage` (/regions) and `RegionPage` (/region/{slug}).
- `web/src/regions.ts` - `regionSlug()` (shared with prerender).
- `web/src/router.ts`, `web/src/app.tsx`, `web/src/seo.ts` - `regions` / `region` routes and heads.
- `web/src/components/DesktopBar.tsx` - footer "All regions" link (in DOM on phones too).
- `web/src/pages/SearchPage.tsx` - empty state links /regions.
- `web/src/styles.css` - `.spot-about`, h1 margin reset, `.region-page .spot-top` reading column.
- `web/src/prerender-entry.tsx` - exports `regionSlug`.
- `web/scripts/prerender.mjs` - region shells, regions.html, spot shell "More spots in {region}", sitemap adds /regions + /region/*.
- `web/vercel-output.json` - `/region/x` -> `/region/x.html` (check), `regions` in the screens list.
- `web/index.html` - root static block links /regions.
- `web/scripts/indexnow.mjs` - new: post unsent sitemap URLs to api.indexnow.org after deploy; never fails the deploy.
- `web/public/1491830e291c2f9c1bd32763776ae9d0.txt` - IndexNow key file.
- `web/package.json` - `deploy` ends with `node scripts/indexnow.mjs`.
- `web/src/test/regions.test.ts` - slug + route tests (57 tests pass).
- `docs/UI.md`, `docs/SESSIONS.md` - documented all of the above.

## Changes Made This Session
1. `4d2f124b` fix(web): h1 + description line on spot pages (soft 404). Wording "16-day" follows `head.ts` spotHead.
2. GSC: Validate fix on the Soft 404 group.
3. `a25ef1be` feat(web): region pages. Why: home linked 0 spot pages; spots were reachable only via sitemap and 8-nearest-neighbour chains. Spots are now root -> /regions -> /region/x -> spot (3 clicks, not 2 as first proposed).
4. `292a69fd` feat(web): IndexNow after every deploy, only unsent URLs.
5. `f43d229a` docs: IndexNow + GSC requests logged.
6. All pushed to main and deployed to the Vercel project "rosa" (web/.vercel/project.json copied from ~/Projects/rosa/web/.vercel). "Aliased https://rosa.surf" confirmed each time.

## Failed Attempts
- GSC "View crawled page" is disabled for non-indexed URLs; used "Test live URL" + "View tested page" (HTML tab) instead.
- Opening `/search-console/inspect?...&id=<url>` directly returns Google 404; the id is opaque. Inspect by typing into the "Inspect any URL" box.
- In a narrow pane the inspect box collapses behind `button[aria-label="Search"]`; click it first. Ctrl+A on the page selected the whole page.
- Clicking REQUEST INDEXING right after it renders often does nothing; wait ~3 s and re-click until "Testing if live URL" appears. Pane screenshots can be stale; read DOM text instead.
- A transient "Something went wrong" on a request succeeds on retry.
- `pkill -f "vite preview --port 4789"` kills the calling shell too (pattern matches its own command line); use `kill $(lsof -t -i :4789)`.
- git pre-push hook needs `uv` on PATH: `export PATH=$HOME/.local/bin:$PATH`.
- IndexNow 403 SiteVerificationNotCompleted right after the key went live; 200 a few minutes later.

## Next Step
1. Re-create the indexing queue job, since the session cron is gone: the scratchpad (`/tmp/claude-1000/-home-shahar--paradev-worktrees-rosa-google-search-console-says-7cd8af5f/47710c03-b4b9-4ce5-98e3-257fd68fbd1f/scratchpad/`) holds `queue.txt`, `run-queue.sh`, `reqidx.mjs`. If /tmp was cleared, rebuild: top spots from `GA_SA_KEY=~/.config/rosa/ga-sa.json uv run --project pipeline python tools/ga-report/report.py --days 90 --json` (`spots`), then region pages by spot count from galicia on. Request in GSC one URL at a time until "Quota Exceeded". Ask the user before re-scheduling.
2. Check GSC Soft 404 validation result (Pages > Soft 404).
3. After the next VM cycle that changes the spot list, check the VM log for an `indexnow:` line (`deploy/oracle/publish.sh` step 3b).
4. Watch GSC Pages: indexed count vs 637 and "Discovered - currently not indexed" vs 4,246 over the coming weeks.
