# Cockpit ↔ optimiser integration (for the frontend)

> **Read `docs/FRIEND_PROMPT.md` first.** It is the full task: endpoints, views in priority order, deadline 15:15, and the PR branch `fe/cockpit-wiring`. This file is the short overview.

The cockpit (`cockpit/`) runs and works, but its leaderboard only shows runs it started itself, so it starts out empty. The real results live in the optimiser stack:

| Data | Where | Notes |
|---|---|---|
| All ~2.6k sims (design, ρR, status, campaign, tag) | `runs/campaigns/*.jsonl` (one JSON object per line) | This is the database. Fields: `wl, recipe, tag, gen, x, rhoR, design` |
| Same, over HTTP plus r–t profiles | `python -m nextexp.api 8001` → `http://localhost:8001` | `GET /api/runs`, `/api/runs/<id>`, `/api/campaigns`, SSE `/api/events`; types in `contracts/types.ts` |
| Final submission per wavelength | `submission/<wl>.json` + `submission/<wl>_fort.12` | ρR at scoring fidelity, energy and peak checks, ±1% robustness |
| Wavelength/energy efficiency study | `runs/efficiency.jsonl` | ρR for 351/527/1053 × 1.0/1.5/2.0 MJ |
| Agent (plan → approve → run), chat, triage | `POST /api/agent`, `/api/agent/approve`, `POST /api/chat`, `GET /api/triage` | LLM never scores; MULTI does |

## Current bests (coarse; final numbers come from `submission/*.json`)
- **351 nm:** 0.943 g/cm², Al+C (thin Al inside, C outside), R_DT ≈ 780 µm
- **527 nm:** 0.792 g/cm², Al+C plus a picket pulse
- **1053 nm:** 0.552 g/cm², Al+C plus a picket pulse

Note: `PLAN.md` says "Be ≫ Al", but that was on the early grid. With an optimised pulse, **Al (inner) + C (outer)** wins at every wavelength.

## Must-show views (judging criteria 2 and 3)
1. **Leaderboard per wavelength** from `/api/runs` (or `submission/*.json`), with trust badges taken from `checks`.
2. **r–t strata plot** for the winner (`profiles` in the run detail: `t_ns, r_um, rho_gcc, material_idx, rhoR_t, laser_TW`).
3. **Convergence chart:** best-so-far vs evaluations, CMA vs random (`docs/figs`).
4. **Efficiency frontier:** ρR vs λ and E from `runs/efficiency.jsonl`.
5. **Agent panel:** question → plan card → Approve → live runs (SSE) → verdict.
6. **Compute pool:** PC (WSL, 5 workers) and VPS "oracle" (ARM, 2 workers). Runs are tagged by source file prefix (`vps_*`).

## Licence
`cockpit/sim/m150304.f95`, `multi.exe` and `tables/` are MULTI (CPC licence). This is OK while the repo stays private. Remove them before anything goes public.
