# Session Handoff - 2026-12-09

## Goal
Clean up every merged branch (local, worktrees, GitHub), then land the one unmerged branch worth keeping: 4 Normandy (Gulf of St Malo) spots held out of the DB since 2026-10-09.

## Current State
- **Branches: clean.** GitHub has only `main` (checked with `gh api repos/BloodyDeathRoll/rosa/branches`). Locally: `main` (checkout `/home/shahar/Projects/rosa`, still at `f1f819e8`, behind origin - not pulled this session) and this session's worktree branch `cleanup-all-branches-were-bc50f7cb` at `c54e4bd0` = `origin/main`.
- **PR #57 merged** (squash `4803d638`): `hatainville`, `carteret`, `bretteville-sur-ay`, `carolles` added. DB 6819 -> 6823, normandy 34 -> 38. Second `@claude review` clean on the final head, CI green, `uv run pytest` 751 passed.
- **Tide cap removed**: `pipeline/tests/test_tide.py::test_committed_constants_are_sane` now asserts only `amp > 0.05` (land cell). The old `< 6.0` bound had no recorded reason (checked commit 6c3061e8, the fetch-plane plan, CALIBRATION); owner ordered it removed on 2026-12-09.
- **Flowchart** pinned to `4803d638`, committed as `c54e4bd0` on main.
- **NOT live yet**: `https://rosa.surf/spot/hatainville` answered 404 at 14:32 Israel. The VM cycle at 16:20 Israel (14:20 UTC) should publish them. A background poll was running in the old session; it dies with the session.
- **NOT done: EEA bathing match** for the 4 spots. `sdi.eea.europa.eu` and `discodata.eea.europa.eu` answered 503, `www.eea.europa.eu` timed out, and the workbook is not on the workstation. They read "no data" for pollution. Tracked: `docs/OPEN-ITEMS.md` 42f.
- Worktree has gitignored leftovers: symlinks `data/bathy`, `data/osm`, `data/tide-src` -> `/home/shahar/Projects/rosa/data/...`; `tools/spot-level/work/done/{4 ids}.json` (level research records, untracked by design; the ledger `data/levels/research.json` is committed).
- Only uncommitted change: this `handoff.md`.
- Previous handoff's open checks were NOT touched: Dependabot bumps live in a real Firefox (Preact 11, PWA 2, maplibre 6.19), and the older ones in `git show b1474fd5:handoff.md`.

## Active Files
- `data/spots/normandy.yaml` - new "ADDED 2026-12-09" block, 4 spots; Carteret carries `level: [intermediate, expert], hazards: "Strong currents"`.
- `data/spots/derived/bathy/{hatainville,carteret,bretteville-sur-ay,carolles}.json` - profiles cut on the local GEBCO 2024 grid.
- `data/spots/derived/tide/{same 4}.json` - EOT20 constants (sums 6.01 / 6.11 / 6.76 / 7.56 m).
- `pipeline/tests/test_tide.py` - upper tide bound removed.
- `pipeline/tests/test_geo_seam.py` - fleet count 6823.
- `CLAUDE.md`, `docs/SPOT-DB.md` - counts.
- `data/levels/{research,queue,sources}.json` - 4 spots noted researched; France (254) now sorts ahead of the UK (253) in the queue.
- `docs/spot-db-scraping-playbook.md` - §5 entry "Gulf of St Malo: 4 held spots added"; the 2026-10-09 note updated.
- `docs/SESSIONS.md` (two 2026-12-09 entries), `docs/OPEN-ITEMS.md` (42f).
- `flowchart/*` - updated twice (to `09813fbf`, then `4803d638`); `flowchart/rosa.coverage.json` lists `ci:flowchart-pages.yml` as not drawn.

## Changes Made This Session
1. Deleted branches already in main: 24 ancestors of `origin/main`, 3 agent seed branches whose commit is in main by patch id (`git cherry`), `tachyon/ig-redirect` (squash-merged PR #38, head matched), with their 10 worktrees; on GitHub `feat/seo-path-routes`, `gwam-tp`, `sec/csp-report-only`, `windsea-dedup`.
2. Flowchart update (stop hook): share-card and GitHub-checks boxes now mention `PRERENDER_SKIP_OG_CARDS`; committed with a SESSIONS entry as `4689119a` after the owner said "COMMIT".
3. Owner asked why branches remained, then: "Delete the leftovers. Create a PR for the relevant one and land it." Deleted the New England and US south-east seed branches (every file in main, main newer), and GitHub `data` (10 buoy archive files, 22-23 July, written by a workflow that no longer exists) and `setup-claude-git-workflow` (closed PR #27). I had told the owner I had not checked whether the July rows also exist on the VM archive; they chose to delete.
4. Rebuilt the 4 spots on a fresh branch from main (the old `worktree-agent-ac886...` branch was two months stale: 132 files identical to main, 6 older than main). Ran the playbook: bathy + tide re-cut, 3c `aim_normal.py` (no land), `horizon` on the local grid, GFS-Wave wet node (live 2026-12-09 06Z f000), z16 re-render read by eye (all 4 on the water's edge), level research via `level.py` restricted to the 4 ids ($2.09 Claude API; Gemini quota was spent), verify, apply.
5. Swell windows kept as the 2026-10-09 seed's (seaward +/-65 deg), wider than `horizon`'s. Reason recorded in the playbook: `horizon` reports only, each window contains its own normal, and the narrow arcs at Carteret (220-240) and Bretteville (240-250) would drop the open 255-305 / 265-325 sector (Jersey and the Ecrehous split the sea).
6. Checked the big tides downstream: `physics.tide_shifted_samples` + `surf_height_over_profile` finite across a month of tide (about +/-5 to 6 m) at all 4; `web/src/components/TideSection.tsx` scales to data min/max; no clamp anywhere.
7. PR #57: review 1 raised 5 points (no bugs); fixed the window wording, answered the rest on the PR; review 2 clean; merged; PR branch and the old ac886 branch + worktree deleted.
8. Flowchart update was held until after the merge (a pin on a squashed-away branch commit would go `missing`), then run on main -> `c54e4bd0`.
9. Memory saved: `no-invented-limits.md` (a sanity bound needs a real failure behind it; no recorded reason = remove it).

## Failed Attempts
- Asked the owner to choose a new tide limit (8 m vs per-spot exemptions). Wrong question: the limit itself had no basis. Owner: "DO NOT INVENT LIMITS". Check why a bound exists before proposing to tune it.
- `rosa-pipeline bathy/tide --spot` from `pipeline/`: "unknown spot; known: " (empty). Run from the repo root: `uv run --project pipeline rosa-pipeline ...`.
- `rosa-pipeline horizon --spot` reads OpenTopoData and reported Carolles "blocked by land within 40 km"; the local grid (`horizon.scan_horizon` + `bathymetry.LocalGebcoSource`) reads it open 265-300. Use the local grid.
- `level.py research --region` would have researched all 38 Normandy spots (all "not researched"). Restrict by monkeypatching `level.spot_list` in a driver script.
- `level.py verify` took over 5 minutes for 4 spots (re-fetches every searched page); run it in the background.
- EEA: `curl` to the catalogue search returned 403, record pages 503, the datahub page timed out (also via the web-fetch agent).
- `gh pr edit --body-file` failed with a Projects (classic) GraphQL error. Use `gh api -X PATCH repos/<o>/<r>/pulls/<n> -F body=@file`.
- `gh run list --commit <short sha>` returns nothing; it needs the full SHA.
- A waiter that matched any `claude[bot]` comment fired on the automatic review. The requested review's comment starts with `**Claude finished`.
- `rm "$d/$l"` in a loop was blocked by the harness safety check; `"${d:?}/${l:?}"` passes.
- Pre-push hook needs `export PATH=$HOME/.local/bin:$PATH` (uv).

## Next Step
1. After the 16:20 Israel cycle: `for s in hatainville carteret bretteville-sur-ay carolles; do curl -s -o /dev/null -w "%{http_code} $s\n" https://rosa.surf/spot/$s; done` - all four must answer 200 (playbook: a seed is done only then). If still 404 after the cycle and its web redeploy, read the VM log (`ssh ubuntu@82.70.253.255`, `deploy/oracle/publish.sh`).
2. EEA match when the site is back: download the "Bathing Water Directive - Status of bathing water" workbook (newest edition; the datahub page links the zip on sdi.eea.europa.eu), then from the repo root `uv run --project pipeline rosa-pipeline bathing --match eea --xlsx <workbook>`, review the diff of `data/water/bathing.yaml`, commit, and delete OPEN-ITEMS 42f.
3. Previous handoff's open checks (real-Firefox check of the Dependabot bumps; `git show b1474fd5:handoff.md`).
4. `/home/shahar/Projects/rosa` (local `main`) is behind `origin/main`; `git pull` there when convenient.
