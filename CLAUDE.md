# CLAUDE.md — Rosa

Rosa is a **worldwide, mobile-first PWA surf forecast app**: free, lean, fast, shareable. A daily-use tool replacing Surfline for dedicated surfers, minus the bloat and paywall.

## Where the detail lives — read the doc for the area you're touching

| Working on | Read first |
|---|---|
| `pipeline/` — transform, score, physics, spectral, extract | `docs/ALGORITHM.md` |
| `data/spots/`, `tools/spot-verify/`, `bathy` / `horizon` commands | `docs/SPOT-DB.md` |
| `data/stations/`, `stations.py`, `verify --stations --wind-model` (coastal wind truth, GFS vs the gfs_grib candidate) | `docs/CALIBRATION.md` 2026-08-29 + 2026-08-30 + 2026-09-16, `docs/OPEN-ITEMS.md` 25 |
| `altimeter.py`, `data/verify/altimeter/` (satellite wave heights vs the forecast, per region; records only) | `docs/CALIBRATION.md` 2026-12-07, `docs/OPEN-ITEMS.md` 47 |
| `web/` | `docs/UI.md` |
| Water clarity / pollution (`clarity.py`, `bathing.py`, `data/water/`) | `docs/WATER-SOURCES.md` |
| Tuning a constant, running a sweep, grading a frame | `docs/CALIBRATION.md` (method rules at top) |
| "What's still open?" | `docs/OPEN-ITEMS.md` |
| "Why is it like this?" | `docs/SESSIONS.md` (session log) |
| Live machine / deploy state | `handoff.md`, `deploy/oracle/README.md` |
| **Where forecast data comes from, what replaces it, scale** | `docs/rosa-accuracy-roadmap.md` (§2 keep/join/replace, §4 stages, §9 scale) · `docs/rosa-stage3-plan.md` · `docs/rosa-stage4-plan.md` (SWAN nearshore, SoCal pilot - planned, not built) · `docs/rosa-fetch-plane-plan.md` (off the OM quota) · `docs/rosa-peak-period-plan.md` (Tp for the blend arm, from DWD GWAM) |
| Product plan · competitor teardown | `docs/rosa-build-plan.md` · `docs/rosa-surfline-teardown.md` |

**Do not re-derive the data-source strategy from first principles.** Stage 3a (raw NOAA GFS-Wave source + dual-source buoy A/B) and Stage 3b (ECMWF spectral-lite) are BUILT — `gfswave.py`, `ecmwf.py`, `verify --archive --source {om,gfswave,ecmwf,blend}` (`blend` rebuilds the shipped blend from both member archives, GFS-Wave alone past ECMWF's horizon as published; **since 2026-10-08 skill.json - the published confidence ceilings - comes from the blend card**, `docs/CALIBRATION.md` 2026-10-08 / OPEN-ITEMS 37a; `om` stays writable as the comparison arm), and a dual-source archive that has been accumulating since 2026-07-23. **Since 2026-08-26 the GFS-Wave+ECMWF blend (`blend.py`) IS the primary wave source, worldwide** - `run --wave-source` defaults to `blend`; `om` is the explicit fallback arm. The promotion was a product decision (`docs/CALIBRATION.md` 2026-08-26): buoys covered 45 of the 265 spots the fleet had when the call was made (2026-08-26; it is 624 now, and the added regions registered no buoys) and never will cover the rest, so a per-region buoy gate was a decision never to scale. Weather stays on Open-Meteo (plan C3, measured); **its 10 m wind model is GFS (`fetch.WEATHER_MODEL`) since 2026-08-30** - ICON (`best_match`) damped the beach wind and the beach was graded by eye (`docs/CALIBRATION.md` 2026-08-30); ICON was archived at the stations as the A/B member until 2026-09-16, when that A/B confirmed GFS and the leg was dropped. Do not re-open either without new buoy evidence. **Since 2026-09-12 the blend arm makes no Open-Meteo marine request at all** (the SST/tide fallback leg was removed - it never fired and its per-spot weight refused the 20:20Z cycle daily at 1947 spots); **since 2026-10-08 the weather leg asks a self-hosted Open-Meteo on `rosa-arm` first** (same code and GFS data as the public API, byte-identical on all 5 fields; `ROSA_WEATHER_URL` in `~/rosa/.env`, falls back to api.open-meteo.com on any failure; `deploy/oracle/README.md`), so spot count no longer spends public-API quota; the marine host (buoy archive, `om` arm) followed the same day (`ROSA_MARINE_URL`). Plan C3b (GFS atmos GRIB) lost its station A/B to Open-Meteo on 2026-09-26 and was not built; `docs/OPEN-ITEMS.md` 34 has the history.

## Non-negotiable principles
1. Every screen answers "should I surf, when, where?" — cut anything that doesn't.
2. **Precompute everything, serve static.** Pipeline runs on schedule → per-spot JSON + map frames on CDN. No request-time forecast backend, ever. This is what keeps the app free.
3. Always display run timestamp and confidence. Rating formula is public ("why this rating" in-app) — transparency vs. Surfline's black box is a core differentiator. **No model name**: the payload is stitched per hour from several models, so one label was wrong on ~40% of rows and nothing rendered it (retired 2026-08-14). Re-introduce it only as per-hour provenance, never as a constant.
4. Mobile-first, dark-first, < 2 s first load on 4G, forecast readable in a 20-second pre-dawn check. Installable PWA, offline-cache last forecast.
5. Every forecast state and swell animation has a shareable URL + auto share card.

## Legal red lines
- NEVER fetch, proxy, or reproduce Surfline API output, spot guide text, cams, or their spot database. The teardown is for structural understanding only.
- NEVER scrape third-party camera streams (any provider). Cams enter Rosa only as officially embeddable/permitted public streams (per-spot `cam_url`) or via partnerships.
- ISRAMAR (isramar.ocean.org.il) is all-rights-reserved: manual validation during calibration only; partnership before any integration.
- Open-Meteo: free tier non-commercial, attribution required (in footer); re-verify before public launch. CMEMS/Copernicus: free with registration, attribution required. **CMEMS coastal SDB** (`sdb.py`, DOI 10.48670/mds-00364): royalty-free, commercial use permitted, attribution required, free of charge only **to 2028-06-30 - re-verify before then**. **ICESat-2 ATL24** (`atl24.py`): NASA CC0, citation requested. **Water clarity** (`clarity.py`, CMEMS GlobColour, DOI 10.48670/moi-00278): same CMEMS terms as SDB, attribution in the footer. **Bathing water** (`bathing.py`): EEA CC-BY 4.0, NSW Beachwatch CC BY - both credited in the footer. NEVER use Surfers Against Sewage data (personal use only); sources and licences: `docs/WATER-SOURCES.md`.
- Free to build on: NOAA (WW3/GFS/OISST/NDBC/CO-OPS), ECMWF open data, EOT20 tides (CC-BY), GEBCO, OSM.

## Standing prohibitions
Each was learned the hard way and each has a rationale in the linked doc. **Do not re-litigate from first principles — read the doc.**

- **Never import competitor spot data.** (`docs/SPOT-DB.md`)
- **Never append invented shallow samples** to a bathy profile — the answer becomes γ × a made-up depth. (`docs/ALGORITHM.md`) Patching a ray point from a *measured* grid (`sdb`) is a source swap, not this — but it moves published heights, so it needs the A/B in OPEN-ITEMS 23 first.
- **Combine partitions by wave field, never `sqrt(Σ Hb²)`.** (`docs/ALGORITHM.md`)
- **Do NOT scale partitions to close `closure`** — it is diagnostic only, nothing scores on it. (`docs/ALGORITHM.md`)
- **Period display ≠ scoring is deliberate — do not "fix" it by unifying.** (`docs/ALGORITHM.md`)
- **Do not build temporal smoothing for partition direction wander** — closed, the transform is order-independent. (`docs/CALIBRATION.md`)
- **The `horizon`, `atl24`, `sdb` and `aim_normal` tools report, never apply.** `sdb --apply` is not safe unattended. (`docs/SPOT-DB.md`) **The cam tool is the exception since 2026-08-28**: `verify --resolve --apply` runs in every publish cycle, because it only ever swaps a dead id for a same-TITLE replacement and its patch is reset before the next `git pull`. Committing the new id is still the durable fix.
- **Swell events surface ONLY as push** — do not rebuild in-app event banners, cards, or alert strips. (`docs/UI.md`)
- **Tune knobs only from `docs/CALIBRATION.md` + the Stage-0 scorecard.** `height_coeff` is 1.0 at all 6819 spots. Fleet impact is only valid as a same-input A/B, scored with the shipped harness.
- **Inspect live infra before designing for it.** A session once built a competing scheduler off a stale handoff while another had already provisioned the box.

## Architecture
```
pipeline/ (Python 3.11+, uv)              web/ (Vite + Preact PWA, TS strict)
  fetch    → GFS-Wave + ECMWF global files   MapLibre GL for maps
             blended 50/50 (blend.py);       Static hosting: Vercel
             weather: Open-Meteo (self-hosted); SST: OISST Reads /data/spots/{id}.json via VITE_DATA_BASE
             (--wave-source om = fallback)
  extract  → sample at derived offshore_point (+ tide from committed EOT20 constants)
  transform→ spread exposure; hybrid physics breaker
  score    → rating 0-100 → bucket
  publish  → data/out/spots/{id}.json (~5 KB), index.json, share-card data
```
Frontend never computes forecasts; it renders pipeline JSON. Keep the fetch layer behind an interface so a raw-grid migration touches one module.

**User plane (since 2026-09-07):** `deploy/user-api/` = Cloudflare Worker + D1 (`rosa-user-api.einhanamer.workers.dev`): Google sign-in (Identity Services in the browser, ID token verified in the Worker), one `users` row per Google `sub` with favorites as a JSON column, `GET /admin/stats` for "how many users". Saving a favorite needs sign-in; the forecast never does. `deploy/push-api/` (Vercel Blob) keeps push subscriptions, contact and feedback. Cloudflare over Supabase on price at scale (per request, not per MAU) - see `deploy/user-api/README.md`; do not re-open.

**Scheduler:** Oracle VM `rosa-arm` (A1.Flex 4 OCPU/24 GB, since 2026-08-30; 153 GB disk; `rosa-instance`, the micro it replaced, was terminated 2026-10-07), cron 4×/day (02:20/08:20/14:20/20:20 UTC) → `deploy/oracle/publish.sh` = git pull → buoy archive → `run --all` → prebuilt Vercel deploy of `data/out` to the separate `rosa-data` project. Then, since 2026-12-02 on every cycle, it rebuilds and redeploys the web app (`rosa` project) so each prerendered spot page carries that cycle's forecast as text (`docs/UI.md`). **NO GitHub Actions, NO systemd** for the cycle - `.github/workflows/` is PR checks and the @claude review only, never scheduling or deploying. `rosa-backup` VM runs an hourly freshness watchdog (pages if `fetched_at` > 8 h). Crash alerts go to the admin push snapshot, never the public list.

**Spot DB: 6819 spots** - california 246, south-africa-west 92, hawaii 139, japan 181, sao-paulo 73, galicia 80, rio-de-janeiro 68, chile-central 81, peru 154, mar-del-plata 53, ecuador 55, santa-catarina 47, canary-islands 84, mexico 124, israel 47, morocco 80, portugal 186, sicily 65, scotland-west 52, england-south 62, bali 50, venezuela 59, scotland-east 41, oregon 48, cornwall-devon 48, sydney 37, chile-south 52, perth 36, sri-lanka 54, germany 35, bahia 39, netherlands 36, el-salvador 37, philippines 55, ceara 32, chile-north 39, victoria 79, espirito-santo 53, massachusetts 43, landes 41, margaret-river 31, byron-bay 28, uruguay 26, denmark 33, sweden 28, normandy 34, alagoas 26, cadiz 34, costa-rica 68, new-jersey 28, asturias 36, basque-country 25, brittany 48, south-florida 36, maldives 26, panama 37, cyprus 26, colombia-caribbean 27, sunshine-coast 23, south-africa-east 66, algeria 54, gold-coast 21, long-island 25, washington 22, cantabria 28, south-australia 49, rio-grande-do-norte 21, hokkaido 18, norway-south 24, maine 24, french-polynesia 19, paraiba 19, tanegashima-amami 17, lombok 17, outer-banks 28, patagonia-argentina 16, mentawai 18, nicaragua 23, rio-grande-do-sul 35, wales 20, mozambique 15, sergipe 13, tasmania 42, east-java 21, florida-space-coast 17, wa-midwest 12, wa-south 45, fiji 11, namibia 11, okinawa 12, rhode-island 16, wa-north 14, florida-northeast 12, south-carolina 19, colombia-pacific 13, mauritius 11, north-east-england 15, iceland 11, angola 13, parana 11, pernambuco 11, sumbawa 12, lofoten 9, fernando-de-noronha 9, north-scotland 9, senegal 11, florida-gulf 8, bunbury 8, new-hampshire 10, cape-verde 14, esperance 9, west-java 12, florida-panhandle 10, madagascar 9, galapagos 5, ghana 14, new-zealand 70, exmouth 2, zanzibar 2, kenya 3, georgia 1, papua-new-guinea 8, vanuatu 7, new-caledonia 4, solomon-islands 3, cook-islands 3, samoa 11, valencia 54, taiwan 35, south-korea 60, andalusia 56, catalonia 35, texas 29, barbados 24, dominican-republic 33, reunion 22, balearic-islands 19, karnataka 28, virginia 13, guatemala 14, andhra-pradesh 16, murcia 14, hainan 12, goa 25, kerala 57, guangdong 10, tamil-nadu 50, liberia 9, tonga 10, hong-kong 9, faroe-islands 6, jeju 6, fujian 4, zhejiang 4, shandong 4, odisha 3, azores 27, madeira 27, nias 10, sumba 9, krui 11, aceh 8, rote 5, simeulue 6, puerto-rico 44, nova-scotia 29, vancouver-island 18, liguria 10, tuscany 25, lazio 15, sardinia 59, dakhla 3, tobago 5, british-virgin-islands 5, malaysia 7, thailand 20, nsw-mid-north-coast 91, nsw-south-coast 94, nsw-central-coast 25, campania 10, basilicata 3, calabria 15, puglia 13, greece 64, charente-maritime 28, gironde 19, vendee 28, provence 17, guadeloupe 28, vietnam 28, corsica 15, martinique 17, trinidad 10, emilia-romagna 7, languedoc 11, pakistan 10, bahamas 4, jamaica 6, loire-atlantique 9, sabah 6, saint-martin 7, lebanon 3, maharashtra 18, papua 4, saint-barthelemy 4, bermuda 2, malta 2, marche 3, oman 8, turkey-black-sea 2, turkey-med 4, andaman 3, antigua 1, brunei 1, curacao 1, egypt 1, iran 1, maluku 1, myanmar 1, savu 1, timor-leste 1, united-arab-emirates 1, us-virgin-islands 1, queensland-central 17, moreton-bay 5, ivory-coast 4, nigeria 2, sierra-leone 5, congo 1, norway-north 1, sao-tome 3, northland 65, taranaki 64, wellington 51, auckland 31, south-island 55, coromandel 18, bay-of-plenty 12, waikato 12, hawkes-bay 12, gisborne 7, pohnpei 5, easter-island 5, cuba 11, dominica 5, guam 3, maranhao 7, para 4, haiti 1, saint-lucia 2, delmarva 10, gulf-coast 7, alaska 5, haida-gwaii 1, gambia 3, kamchatka 1, newfoundland 1, gulf-of-st-lawrence 6, seychelles 6, tanzania 1, bangladesh 1, poland 6, lithuania 2, latvia 2, christmas-island 1, primorye 3, laayoune 2, orkney-shetland 6, marquesas 1, sakhalin 3, estonia 1, kaliningrad 4, falklands 2, bengkulu 1, togo 1, cameroon 1, libya 1, kosrae 2, cayman-islands 1, line-islands 1, grenada 2, nauru 1, san-andres 2, benin 6, kiribati 1, aruba 6, gabon 2. One committed bathy profile each. Changing the count updates `docs/SPOT-DB.md` AND `test_every_committed_spot_picks_the_same_oisst_cell_as_before` - no approval needed.

## Conventions
- Lint gates run locally too (2026-09-26): `pipeline/tests/test_lint.py` runs ruff check + format inside pytest, and `.githooks/pre-push` refuses a push that fails them - enable per clone with `git config core.hooksPath .githooks`. Commits go straight to main, so CI only reports after the fact.
- Python: uv, ruff, pytest; type hints everywhere; pipeline stages pure functions (input → output, no hidden state) so fixtures test everything offline.
- TS strict; Preact if bundle size threatened; no UI framework bloat; PWA via vite-plugin-pwa.
- Fixtures: `pipeline/tests/fixtures/` holds captured responses so tests never need network.
- Commits small, conventional (feat:/fix:/data:). Data outputs are build artifacts — never committed.
- Vercel Git integration stays **DISCONNECTED**; deploys are CLI-only (forecast data is gitignored, so a Git-triggered build ships a dataless app).

## Doc precedence
CLAUDE.md and `data/spots/*.yaml` are authoritative. The area docs above are current spec — **including `docs/rosa-accuracy-roadmap.md` and the stage plans, which are LIVE spec for every stage not yet marked BUILT, not history** (`gfswave.py` cites `rosa-stage3-plan.md` as its live-verified source). `docs/SESSIONS.md` and `docs/CALIBRATION.md` are history and rationale; the remaining `docs/` are historical context. **When docs disagree, stop and reconcile before implementing.**

At the end of every working session: append to `docs/SESSIONS.md`, and update `docs/OPEN-ITEMS.md` if the open list moved.
