# Session Handoff — 2026-12-05 (search / SEO / AI-SEO check)

## Goal
Check Google Analytics, then check and fix how rosa.surf is set up for search engines (Google, Bing) and AI crawlers.

## Current State
- Two commits pushed to main, **not yet live** (verified pushed: `git rev-list --count origin/main..HEAD` = 0):
  - `12791a5a` fix(seo): llms.txt, sitemap lastmod, 16-day copy everywhere; drop two dead Black Sea spots
  - `c5e8090b` fix(seo): longer spot meta description
- They go live when a VM cycle pulls main and runs `deploy/oracle/publish.sh` step 3b (web redeploy every cycle). Expected: the 14:20 UTC (16:20 local) cycle. Not verified live.
- The previous session's `2c69718b` (best spots map on a phone) was also still undeployed at the start of this session; it rides the same cycle. Not verified live.
- Checked locally: full pipeline suite 730 passed; web `tsc --noEmit` clean, 63 vitest pass; `npm run build` with `PRERENDER_FORECAST` pointing at 2 live payloads gave 2 `<lastmod>` rows, 0 "15-day" in shells, `dist/llms.txt` present; spot description 150 chars (Poleg) / 164 (Pipeline).
- GA4 (`tools/ga-report/report.py`, key `~/.config/rosa/ga-sa.json`): last 28 days ~660 users, 846 sessions; baseline 5-10 users/day; spike 295 users on 2026-12-02 (291 new, 259 Santa Teresa views, all Tel Aviv) - cause unknown, user was asked, no answer. 0 favourites, 1 install (Play, 2026-11-30).
- Bing Webmaster Tools (user logged in, in a Paradev browser pane): sitemap read 2026-12-02, 7.1K URLs, 0 errors; 1692 indexed, 50 excluded, 2 warnings (not inspected); 29 clicks / 1.7K impressions since late Oct; 97 Copilot citations in 3 months. SEO report flagged 405 spot pages "meta description too short" (asks 150-160 chars) - fixed in `c5e8090b`. Other recommendation: not enough inbound links (62 backlinks) - not a code change.
- Google: ownership verified by DNS TXT. Index count NOT read: the GA service account gets 403 from the Search Console API.

## Active Files
- `web/public/llms.txt` - new; plain-text site guide for AI crawlers.
- `web/scripts/prerender.mjs` - "15-day" -> "16-day" (7 places); sitemap `<lastmod>` per spot = baked-in payload `generated_at`; longer spot description.
- `web/src/head.ts` - `spotHead` description, same wording as the prerender.
- `data/spots/bulgaria.yaml` - deleted (its only spot was `harmani`).
- `data/spots/turkey-black-sea.yaml` - `aglayankaya` removed; header comment Sile -> Ciftalan.
- `data/spots/derived/{bathy,tide}/{harmani,aglayankaya}.json` - deleted.
- `CLAUDE.md`, `docs/SPOT-DB.md` - 6819 -> 6817, bulgaria dropped, turkey-black-sea 3 -> 2.
- `pipeline/tests/test_geo_seam.py` - count assertion 6817 (data fixture count, per spot-db hygiene rule).
- `docs/UI.md` - SEO paragraph: lastmod, llms.txt, 16-day.
- `docs/OPEN-ITEMS.md` - item 45: the two dead spots dropped; Black Sea source and `kilyos` sea still open.
- `docs/SESSIONS.md` - entry "2026-12-05, search check" (a-e).

## Changes Made This Session
1. Live audit by curl: robots.txt allows all AI crawlers (GPTBot, ClaudeBot, PerplexityBot, CCBot, Googlebot all 200); spot shells have title, description, canonical, h1, Place JSON-LD, forecast text. Gaps found: no llms.txt, mixed 15/16-day copy, no sitemap lastmod, 2 spots 404.
2. Removed `harmani` and `aglayankaya`: they never published (no GFS-Wave wet node in the Black Sea, OPEN-ITEMS 45), so their pages 404'd. User asked for removal.
3. 16-day everywhere: user's explicit call ("EVERYTHING should say 16"). Note: the live payload for Poleg runs 15 calendar dates (12-05..12-19 local); Pipeline and Santa Teresa run 16 (12-04..12-19). `fetch.FORECAST_DAYS = 16`. Copy follows the user's decision.
4. Sitemap lastmod only on spot URLs with a baked-in forecast; other pages get none (nothing on them changes per cycle).
5. Spot meta description: "Free 16-day surf forecast for {name}, {town, region}: surf height, swell, wind, tide and water temperature, hour by hour, updated four times a day." 134-200 chars across the fleet, median 158. No 0-100 rating in meta text (2026-09-13 decision in SESSIONS.md).

## Failed Attempts
- Bing `site:rosa.surf` by curl on bing.com returns a JS shell with no results; DuckDuckGo html (`html.duckduckgo.com/html/?q=site%3Arosa.surf`) worked once, then returned nothing (likely rate limit - not verified).
- Search Console API with the GA service account (`webmasters.readonly` scope): HTTP 403.
- `pytest -n auto`: no xdist installed; run plain `uv run pytest -q -x` (~107 s).
- `npm run prerender` alone fails if `dist/spot` exists ("run after a fresh `vite build`"); run `npx vite build` first.
- Data CDN path is `https://rosa-data-opal.vercel.app/data/spots/{id}.json`, not `/spots/{id}.json`.
- `uv` needs `export PATH=$HOME/.local/bin:$PATH` in this shell (pre-push hook too).

## Next Step
1. After the 14:20 UTC cycle ends, check live:
   `curl -s https://rosa.surf/llms.txt | head -3` (200, plain text);
   `curl -s https://rosa.surf/sitemap.xml | grep -c lastmod` (> 0);
   `curl -s https://rosa.surf/spot/poleg | grep -o '<meta name="description"[^>]*>'` (new wording);
   `curl -s https://rosa.surf/spot/poleg | grep -c 15-day` (0);
   and the best-spots map: grep the live JS chunk for `bw-zoom`.
   Cycle state: `ssh ubuntu@82.70.253.255 'ps -eo etime,args | grep "[p]ublish.sh"; tail -3 ~/rosa/publish.log'`.
2. Bing: inspect the 2 warnings and 50 excluded URLs (Site Explorer, `https://www.bing.com/webmasters/siteexplorer?siteUrl=https://rosa.surf/`); after deploy, request a re-scan of the meta-description rule.
3. Open questions for the user: cause of the 2026-12-02 Santa Teresa spike; whether to give the service account Search Console access so the Google index count can be read.
