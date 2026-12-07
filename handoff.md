# Session Handoff - 2026-12-07

## Goal
Find why Lazy Left (Sri Lanka) read 0.5-0.8 m "Epic" on a flat morning and fix it, record satellite wave truth per region, and continue surfer-level ("researched card") research country by country.

## Current State
- **Swell check against ECMWF is LIVE** since the 14:20Z (16:20 Israel) cycle on 2026-12-07: `spectral.reconcile_partitions`, `SWELL_BAND_WEIGHT = 1.0`, down only. Verified on the CDN: Lazy Left this morning dropped from 0.7 m/85 to 0.4 m/58.
- **Rating change pushed, NOT yet live** (commit 3c8f62d5): `score.size_score` gives 20 pts at the bottom of `ideal.size_m`, climbing to 40 at mid-band. Reaches the CDN with the 02:20Z cycle on 2026-12-08 (published about 09:00 Israel). Not verified on the CDN yet. Expected: Lazy Left 8 Dec 06:30 (Sri Lanka time) about 60 GOOD instead of 93.
- **Satellite record (`altimeter.py`)** runs every cycle (publish.sh) and stores GFS-Wave AND ECMWF Hs beside each altimeter pass. Records only; nothing in the forecast uses it.
- **One-year back-fill is RUNNING on rosa-arm**: `~/altimeter-backfill.sh` -> `rosa-pipeline altimeter --since 2025-12-07`, log `~/altimeter-backfill.log`, low priority, resumable. Measured 8 s per 3 h window; expected done around 23:00 Israel 2026-12-07. Still running at 23:xx when this was written (pids 3670132/3670135).
- **Surfer-level research**: Spain finished (177 spots, 74 got a level, $93.77 on the API). Totals 3,665 researched / 3,152 not. Ledger `data/levels/research.json` (per spot `researched` / `not researched`; researched-with-nothing-found counts as researched), queue `data/levels/queue.json` (next: New Zealand 395 spots, about $210).
- Lazy Left 8 Dec 06:30 forecast (0.6 m 12 s SSE) is backed by measurement: CFOSAT SWIM swell partitions at 1-2N 81-82E, 7 Dec 12Z = 0.3-0.6 m at 10-13 s; ECMWF agreed; GFS-Wave alone had 1.5 m.

## Active Files
- `pipeline/src/rosa_pipeline/spectral.py` - `reconcile_partitions`, `SWELL_BAND_WEIGHT` (1.0), `SWELL_BAND_DOWN_ONLY`.
- `pipeline/src/rosa_pipeline/extract.py` - calls the swell check.
- `pipeline/src/rosa_pipeline/score.py` - new `size_score` curve.
- `pipeline/src/rosa_pipeline/altimeter.py` - satellite record + `--report` + `--since` back-fill.
- `deploy/oracle/publish.sh` - runs the altimeter step each cycle.
- `tools/swell-band-ab/ab_bands.py` - buoy A/B of the swell check (`fetch`, `score`, `footprint`).
- `data/levels/research.json`, `data/levels/queue.json` - research ledger and country queue.
- `pipeline/tests/test_score.py` - size-curve tests rewritten to the new spec (owner-chosen change).
- `docs/CALIBRATION.md` (2026-12-07 entries), `docs/ALGORITHM.md` (rating line), `docs/OPEN-ITEMS.md` 47, `docs/SESSIONS.md`.

## Changes Made This Session
1. Restored the research ledger from session transcripts after the other session's worktree (which held it untracked) was deleted; committed it so it can't be lost.
2. Spain level research on the API, applied and pushed (41115086).
3. Built the satellite wave record (258edc75); race fix between back-fill and cycle (afe8b593); ECMWF added to the record (8a680773).
4. Found the Lazy Left cause: GFS-Wave put the sea into one 10-11 s SSE swell; ECMWF had the same Hs as a 6.7 s easterly sea that cannot reach the reef. Built the band check (487bc35e), buoy A/B: 44 days, 32 buoys, 5,361 buoy-hours; buoy sided with ECMWF 66% at 10-25% gap, 93% at 50-100%, 8/8 at 2x+. Owner chose full strength (14c9ea9f).
5. Rating: owner chose "strong" after the fleet footprint (FIRING 1,095 -> 245 spots on the current hour, median -12, max -34). Pushed 3c8f62d5. Not graded against truth - a product call.
6. Owner settings: Figma diagram updates disabled (memory `rosa-figma-workflow-diagram`); caveman and ponytail plugins + marketplaces uninstalled (they conflicted with the short-answer rule; hooks stop after restart).

## Failed Attempts
- Claimed the satellites "matched the forecast" on the miss morning: wrong - those passes were off the east coast; south of the south coast the models ran 0.2-0.57 m high for 20 h.
- Proposed a fixed "scale Sri Lanka down 30%": wrong - Sri Lanka bias over 3-5 Dec was -0.11 m; the miss was one bad day.
- Share-only variant of the swell check lost at the buoys - removed.
- CMEMS swell product id `WAVE_GLO_PHY_SPC_L3_NRT_014_002` does not exist. Use `WAVE_GLO_PHY_SPC_L3_NRT_014_009` (CFOSAT SWIM, about 2 h latency) and `WAVE_GLO_PHY_SPC-FWK_L3_NRT_014_002` (Sentinel-1, about 1.5 days behind). Catalogue: `https://stac.marine.copernicus.eu/metadata/<PRODUCT>/product.stac.json`.
- Reading CMEMS netCDF with h5py: it does NOT apply `scale_factor` / `_FillValue` / days-since-1950 time; apply them by hand. SWIM directions carry a 180 deg ambiguity.
- The 16:20 Lazy Left watcher gave up after 5 h: a full cycle takes about 4.5 h and data lands near the end.
- `uv` is not on PATH in non-login shells: use `~/.local/bin/uv`; the pre-push hook needs it (`PATH=$HOME/.local/bin:$PATH git push`).
- I mixed Israel and Sri Lanka "today" when reading the app; spot pages show the spot's local day.

## Next Step
1. On rosa-arm: confirm the back-fill finished (`tail ~/altimeter-backfill.log`, `pgrep -f "altimeter --since"`), then run `cd ~/rosa && ~/.local/bin/uv run --project pipeline rosa-pipeline altimeter --report` and give the owner the per-region GFS-Wave vs ECMWF vs satellite result, short. (Owner asked for this on 2026-12-07; re-confirm.)
2. After the 02:20Z 2026-12-08 cycle publishes (about 09:00 Israel): fetch `https://rosa-data-opal.vercel.app/data/spots/lazy-left.json` and confirm the new rating curve is live (8 Dec 06:30 Sri Lanka about 60 GOOD).
3. Surfer-level research is PAUSED by the owner until they say continue (next in queue: New Zealand). Do not start it unprompted.
4. Owner rule, repeated in anger: replies short, one or two lines, detail only when asked. Run read-only checks (satellite, ECMWF, buoys) without asking.
