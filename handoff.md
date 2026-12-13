# Session Handoff - 2026-12-13

## Goal
Write a LinkedIn post and a Reddit (r/rosasurf) post on how Rosa was built with an AI coding agent and how its architecture was planned. Then answer two owner questions (data sources; Oracle vs Cloudflare).

## Current State
- **Posts written, in chat only.** No file holds them and nothing was published. The final short versions are copied below under "The posts".
- **No code, data or doc changed** apart from this `handoff.md` and one `docs/SESSIONS.md` entry. Both are uncommitted, on worktree branch `write-post-describing-how-f0402c66` (HEAD `f4fbc260` = `origin/main`, checked with `git ls-remote origin main` on 2026-12-13).
- **Previous handoff item 1 is closed:** `https://rosa.surf/spot/{hatainville,carteret,bretteville-sur-ay,carolles}` all answered 200 on 2026-12-13.
- **Still open from the previous handoff (not touched, not re-checked):** the EEA bathing match for those 4 spots (`docs/OPEN-ITEMS.md` 42); the real-Firefox check of the Dependabot bumps (Preact 11, PWA 2, maplibre 6.19); older items in `git show b1474fd5:handoff.md`.
- `/home/shahar/Projects/rosa` (local `main`) is at `f1f819e8`, behind `origin/main` (`f4fbc260`).

## Active Files
- `handoff.md` - this file.
- `docs/SESSIONS.md` - one 2026-12-13 entry appended.

## Changes Made This Session
1. Asked the owner what "the AI approach" meant, because the forecast makes no AI calls. Answers (2026-12-11): "Building with AI", channels "Linkedin & reddit".
2. Checked every fact in the posts against the repo before writing:
   - First commit `023024a3` (2026-07-19) has 6 files and no code: `CLAUDE.md`, `docs/rosa-build-plan.md`, `docs/rosa-surfline-teardown.md`, `docs/CALIBRATION.md`, `data/spots/israel.yaml` (20 spots), `.gitignore`.
   - `CLAUDE.md` touched by 147 commits; 831 commits total; 182 `SESSION` entries in `docs/SESSIONS.md`; 739 `def test_` in `pipeline/tests`.
   - The original plan named a GitHub Actions cron; the cycle runs on the Oracle VM instead.
   - No AI library anywhere under `pipeline/` or `web/`. AI is used in `tools/spot-seed/bulk_judge.py` (Claude judges satellite tiles; graded on 246 past human verdicts, auto-accept only "keep" at confidence >= 0.9), `tools/spot-level/level.py` (hazard research, Gemini then Claude) and `tools/spot-seed/seed.py` (not read this session).
3. Wrote long versions of both posts, then cut them by 80% at the owner's request.
4. Answered "how many data sources for the forecast": 7, read from `cli.py` (the `blend` branch builds `BlendedSource` with gfs, weather, sst, tp, plus ECMWF series) and the docs - GFS-Wave, ECMWF, DWD GWAM (peak period), GFS weather via Open-Meteo, OISST, EOT20, GEBCO.
5. Answered "Oracle vs Cloudflare" from `deploy/oracle/README.md` and `deploy/user-api/README.md`: Oracle builds and deploys the forecast (main box) and watches it (backup box); Cloudflare Worker + D1 holds sign-in, favorites, user counts and relays the YouTube cam feed and the push/contact/feedback forms; Vercel serves the app and data.

## The posts (final, short versions)

**LinkedIn**

I built Rosa, a free surf forecast for 6,823 spots, with an AI coding agent.

The first commit had no code. It had a rules file for the agent and a plan.

The architecture was one decision: precompute everything, serve static. No forecast server, so it stays free.

The forecast itself uses no AI. It is physics and a public formula.

rosa.surf

**Reddit (r/rosasurf)** - title: How Rosa was built with an AI agent

It started with documents, not code: a rules file for the agent (Claude Code) and a product plan.

The plan had one rule: precompute everything, serve static. A pipeline runs 4 times a day and writes one small file per spot. The app only draws it.

Every mistake becomes a written rule. Every change is scored against the old version on the same data.

The forecast makes no AI calls. It is wave physics and a public formula.

## Failed Attempts
- First read of "AI approach" was unclear: `docs/WATER-SOURCES.md` says "No LLM calls anywhere", but that line is about the water sources only. A grep for `anthropic` found AI use in `tools/`. Say "the forecast uses no AI", never "Rosa uses no AI".
- `git rev-parse origin/main` failed in this worktree ("Needed a single revision"); `git ls-remote origin main` works.

## Next Step
1. Owner decides whether to publish the posts. Nothing was posted and no approval to post was given.
2. If the long versions are wanted back, they are not saved anywhere; rewrite from the facts in "Changes Made" item 2.
3. EEA bathing match for the 4 Gulf of St Malo spots: download the "Bathing Water Directive - Status of bathing water" workbook, then from the repo root `uv run --project pipeline rosa-pipeline bathing --match eea --xlsx <workbook>` and review the diff.
4. Real-Firefox check of the Dependabot bumps (previous handoff).
5. `git pull` in `/home/shahar/Projects/rosa`.
