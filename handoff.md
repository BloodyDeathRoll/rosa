# Session Handoff - 2026-12-08

## Goal
(1) Act on the one-year satellite back-fill: make published surf heights lean on the model the satellites back. (2) Seed more Andaman Islands spots (owner ask: "seed andaman islands, india").

## Current State
- **Swell check both ways pushed, NOT yet verified live**: commit 898c7fe8, `spectral.SWELL_BAND_DOWN_ONLY = False` (weight 1.0, raise capped at 2x height). Pushed ~10:44 Israel, after the 08:20Z cycle pulled; first cycle carrying it is 14:20Z (16:20 Israel), published about 21:00 Israel.
- **Andaman seed pushed, NOT yet verified live**: commit 5690bd56, `jackson-creek` and `radhanagar` added, DB 6817 -> 6819. Playbook's last step (`https://rosa.surf/spot/jackson-creek` and `/spot/radhanagar` answer 200 after the VM cycle) NOT done.
- Rating change 3c8f62d5 (`score.size_score`, from 2026-12-07) was due live with the 02:20Z 2026-12-08 cycle: NOT checked on the CDN.
- Satellite year (`altimeter --report --days 366` on rosa-arm): 337,670 passes, 287 regions; GFS-Wave total Hs 0.13 m low in the median region, ECMWF 0.01 m; ECMWF nearer in 250 regions.
- `W_GFS` still 0.5. Satellite fit says 0.2 is best for the total (MAE 0.141 -> 0.130), but the total feeds only `closure` and confidence, not the surf.
- Tests: 751 passed after both changes.
- Surfer-level research queue still PAUSED by the owner (next: New Zealand). The two Andaman spots were researched as part of the seed (playbook step 5).

## Active Files
- `pipeline/src/rosa_pipeline/spectral.py` - `SWELL_BAND_DOWN_ONLY` False.
- `pipeline/tests/test_spectral.py` - `test_reconcile_ships_at_full_weight_both_ways` (pin renamed to the owner's new setting).
- `data/spots/andaman.yaml` - header widened; new 2026-12-08 block (radhanagar, jackson-creek) with drop notes.
- `data/spots/derived/{bathy,tide}/{jackson-creek,radhanagar}.json` - committed profiles / EOT20 constants.
- `tools/spot-seed/seed.py` - `andaman` bbox widened to (10.45, 92.30, 12.10, 93.10).
- `data/levels/research.json`, `queue.json` - both new spots noted researched (3667 / 3152).
- `CLAUDE.md`, `docs/SPOT-DB.md`, `pipeline/tests/test_geo_seam.py` - count 6819, andaman 3.
- `docs/CALIBRATION.md` 2026-12-08, `docs/ALGORITHM.md` line 43, `docs/OPEN-ITEMS.md` 47, `docs/SESSIONS.md`, `docs/spot-db-scraping-playbook.md` §5 (before 5a).
- Worktree-only symlinks (gitignored): `data/osm`, `data/bathy`, `data/tide-src` -> `/home/shahar/Projects/rosa/data/...`.

## Changes Made This Session
1. Read the back-fill (done 2026-12-07 21:28Z) and fitted the totals weight on satellite passes.
2. Owner approved (2026-12-08) letting ECMWF raise swells, after learning the weight alone changes nothing on screen. Evidence: buoy A/B (10 s+ MAE 0.353 -> 0.214 m) plus the satellite year. Footprint at 2026-12-08 00Z: 22.6% of spots raised >5%, 12.2% >20%. Pushed 898c7fe8.
3. Andaman seed (web flow): Jackson Creek = OSM `sport=surfing` node 1.4 km offshore, moved onto the fringing reef at (10.7333, 92.3796), W-facing, reef. Radhanagar = OSM bus stop moved to the beach (11.9840, 92.9536), SSW-facing. offshore_direction from nearest coastline candidate (79, 17). Swell windows adopted from `rosa-pipeline horizon` ([195, 345], [155, 250]). GFS-Wave wet node found at both offshore points (06Z f000). Level research: 3 findings, all `source_type: other`, so `verify` kept 0; both keep the break-type level.

## Failed Attempts
- Proposed `W_GFS` 0.2 before checking what the total feeds; it changes nothing the user sees.
- Owner is angry about long replies (again this session). One or two plain lines, no jargon.
- Google geocoding: `REQUEST_DENIED` (billing). Photon returned Little Andaman's centroid for Kumari Point, Jarawa Point and Jackson Creek. Use the local OSM extract (`osmium` via `tools/spot-seed/.venv`) instead.
- Corbyn's Cove dropped: `aim_normal` found GEBCO land at 0.25-0.5 km on every bearing out of the cove.
- `level.py research --budget N`: N is the TOTAL across all done records (~$94 spent), not this run's. Run with `--with anthropic` (`uv run --project pipeline --with anthropic python tools/spot-level/level.py ...`).
- `level.py verify` walks every non-restored record and re-fetches pages; it ran past 30 min and was killed. For a small batch, verify only the new records by pointing `level.DONE` at a temp dir holding just them, copy back, then `apply`.
- `rosa-pipeline bathy/tide --spot` must run from the repo root (relative `data/spots`).

## Next Step
1. After ~21:00 Israel 2026-12-08: `curl -s -o /dev/null -w '%{http_code}' https://rosa.surf/spot/jackson-creek` and `/spot/radhanagar` -> expect 200 (playbook's final step).
2. Same time: fetch `https://rosa-data-opal.vercel.app/data/spots/lazy-left.json` and a Hawaii spot; confirm the cycle carrying 898c7fe8 published and heights moved as expected.
3. Confirm the 3c8f62d5 rating curve is live (Lazy Left morning about 60 GOOD).
4. Open, owner's call needed: `W_GFS` 0.2 for totals; per-region use of the satellite record (OPEN-ITEMS 47a). Do not start surfer-level research without the owner's go.
