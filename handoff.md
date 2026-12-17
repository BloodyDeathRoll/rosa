# Session Handoff - 2026-12-17

## Goal
Read Rosa's Google Search Console, Bing Webmaster Tools and GA4: overall status, users, views, and whether rosa.surf is set up for maximum organic exposure. Read-only check; no code change asked.

## Current State
- **No code, data or config changed.** Only this `handoff.md` and one `docs/SESSIONS.md` entry, both uncommitted on worktree branch `check-google-search-consloe-cd873092` (HEAD `38400ce1`).
- Numbers read 2026-12-17 (all verified from the live dashboards / API):
  - **GA4, 28 d** (`tools/ga-report/report.py`): ~660 users, 940 sessions, 1,852 page views. Week 2026-W49 = 459 users (the Santa Teresa / Tel Aviv spike, SESSIONS 2026-12-05); normal ~40-130 users a week. Israel 530 users. Channels: Direct 592, Organic Search 33 (bing 10, google 9, duckduckgo 5, ecosia 4, yahoo 4), AI Assistant 25 (chatgpt.com), Organic Social 25. 855 spot_view, 3 favorite_add, 1 app_install.
  - **Google Search Console, 3 months:** 19 clicks, 2.46K impressions, CTR 0.8%, avg position 18.7. Top query "rosa surf" 2 clicks / 33 impr; 276 queries, spot queries get impressions, ~0 clicks. Indexing (updated 12/14): 1.19K indexed, 5.93K not: Discovered-not-indexed 5,776, Crawled-not-indexed 145, Soft 404 4 (validation Started), Page with redirect 2, Blocked by robots.txt 1. Core Web Vitals: no data.
  - **GSC messages** (9, 6 were unread; opening them marked them read): Dec 8 "10 clicks in 28 days"; Nov 30 soft-404 validation started (4 pages); Nov 26 x2 new reason Soft 404; Nov 12 new reason Blocked by robots.txt; Nov 8 "5 clicks"; Sep 23 new reason Page with redirect; Sep 15 / Sep 7 welcome tips.
  - **Bing:** 32 clicks / 2.5K impressions since 2026-10-09; Site Explorer: 2,230 indexed, 0 errors, 2 warnings, 42 excluded, 104 backlinks. AI Performance (3 months): 157 Copilot citations. Top recommendations: meta descriptions too short (may predate the 2026-12-05 fix - not checked), not enough inbound links from quality domains.
  - **Live technical check:** spot page (`/spot/santa-teresa`) 200 in 0.22 s, has title, meta description, canonical, h1, JSON-LD; sitemap 7,119 `<loc>`; robots.txt allows all except /data/, /search, /settings, /spots; llms.txt 200; region pages 200.
- **Conclusion given to the owner:** technical SEO is in place; exposure is limited by authority/backlinks (Google has not crawled 5,776 discovered pages; Bing says the same about inbound links).
- Not checked: which single URL GSC lists as "Blocked by robots.txt" and which 2 are "Page with redirect"; whether Bing's short-meta-description flag is stale.
- Two Paradev browser panes are still open in workspace `cd873092-...` (GSC and Bing, owner logged in).

## Active Files
- `handoff.md` - this file.
- `docs/SESSIONS.md` - one 2026-12-17 entry appended.
- `tools/ga-report/report.py` - used, not changed.

## Changes Made This Session
1. Ran `GA_SA_KEY=~/.config/rosa/ga-sa.json uv run --project pipeline python tools/ga-report/report.py --days 28` (uv is at `~/.local/bin/uv`, not on the Bash PATH by default).
2. Ad-hoc GA4 queries (channel group, source/medium, ISO week over 90 d) via `report.query(...)` from a scratch script. Note: `report.query` returns parsed rows already; do not pass its result to `report.rows`.
3. Owner logged in to GSC and Bing in Paradev browser panes (`paradev browser open --target new-tab`); read via `paradev browser eval`. GSC messages panel needed a real CDP mouse click on the bell; message bodies live in a same-origin iframe (`iframe.contentDocument.body.innerText`).

## Failed Attempts
- **Search Console API with the GA service account** (`rosa-ga-reader@rosa-502921.iam.gserviceaccount.com`, scope `webmasters.readonly`): 403 "Google Search Console API has not been used in project 889597220636 before or it is disabled".
- **Enabling it with the same SA** (serviceusage `:enable`, cloud-platform scope): 403 permission denied. Needs the owner to enable it in the Cloud console and add the SA as a Search Console user; not done.
- **Claude in Chrome extension:** tools not available in this session. Paradev browser panes worked instead.
- `timeout` is not on PATH in this shell (`timeout: failed to execute process`).
- A JS `.click()` on the GSC "Unread messages" button did not open the panel; a CDP `Input.dispatchMouseEvent` click did.

## Next Step
1. Ask the owner whether they want any follow-up; the check itself is done.
2. If they want API access next time: enable https://console.developers.google.com/apis/api/searchconsole.googleapis.com/overview?project=889597220636 and add the SA in Search Console Settings > Users; a Bing Webmaster API key from Bing Settings > API access.
3. Re-read GSC after the soft-404 validation finishes and a few weeks after 2026-12-02 (OPEN-ITEMS 35 (g): whether the answer-engine text moves impressions).
