# Prompt for the cockpit (frontend) agent

Paste everything below the line into your Claude Code session in the repo (after `git pull`).

---

You are wiring the `cockpit/` web app to the real optimiser backend. **Hard deadline: demo-ready by 15:15. Decks are due at 15:30 and the pitch is at 16:15.** Keep the existing look and feel. Don't rewrite anything; add to it.

## Backend (already exists; don't reimplement it)
Start it from the repo root with:
```
python -m nextexp.api 8001
```
No MULTI needed on your machine: run logs are committed in `runs/campaigns/`, and r–t profiles for the top 10 designs per wavelength are in `data/profiles/` (served by `/profiles`). It serves on `http://localhost:8001` with CORS enabled and ingests all runs from `runs/campaigns/*.jsonl` (about 3.8k MULTI runs). Request and response types are in `contracts/types.ts`.

| Endpoint | Use |
|---|---|
| `GET /api/leaderboard?n=20[&host=pc\|vps]` | `{351:[…],527:[…],1053:[…]}`: top distinct designs as light rows (id, host, dt_radius_um, layers, rhoR_gcm2) |
| `GET /api/runs?summary=1&wavelength_nm=351[&host=pc\|vps]&limit=500` | light rows for scatter plots and history (1.5 MB for all runs, 0.3 s) |
| `GET /api/runs/<id>` | full design, including the pulse `{t_ns, P_TW}` |
| `GET /api/runs/<id>/profiles` | r–t data: `t_ns, r_um[t][cell], rho_gcc, Te_keV, material_idx[cell], rhoR_t, laser_TW` |
| `GET /api/submission` | the 3 final designs, with `checks` (valid, reached_100ns, energy_ok, peak_TW, robustness_R_pm1pct) |
| `GET /api/efficiency` | ρR at 351/527/1053 nm × 1.0/1.5/2.0 MJ (`best` per cell, `transfer` per source design) |
| `GET /api/compute` | compute pool: PC (WSL, 5 workers) and VPS (ARM, 2 workers), with run counts and best ρR per wavelength |
| `GET /api/campaigns` | optimiser campaigns (CMA-ES runs) |
| `GET /api/triage` | flags per run: suspicious / promising / novel, plus physics checks (convergence ratio, late stagnation, absorption) |
| `GET /api/events` (SSE) | live events: `run`, `campaign`, `log`, `plan` |
| `POST /api/agent {text, wavelength_nm, mode:"plan"}` | the AI turns a question into a plan (N runs, compute estimate). Response: `plan_id`, then `GET /api/agent/plan/<id>` |
| `POST /api/agent/approve {plan_id}` | the human approves and the runs start. Progress streams over SSE |
| `POST /api/chat {question, history}` | "ask the physicist" chat, grounded in our run data. Returns `{answer}` |

## Views to build, in priority order
1. **Results / leaderboard per wavelength** from `/api/leaderboard`, with the final design pinned on top from `/api/submission`. Show **trust badges** from `checks`: re-run at scoring fidelity ✓, energy ≤ budget ✓, peak ≤ 330 TW ✓, reached 100 ns ✓, ±1% radius robust ✓.
2. **Implosion view** for any run (`/profiles`):
   - an r–t "strata" plot, with each material as a coloured band from `material_idx` and density as shading;
   - ρR(t) under it, with the laser pulse overlaid;
   - the stagnation point marked.
   Reuse your existing animated result view if it fits.
3. **Efficiency frontier:** a 3×3 grid or line chart of ρR vs λ and energy from `/api/efficiency`. Headline: at equal 1 MJ, 351 nm gives 0.93, 527 nm 0.77 and 1053 nm 0.53, so the shortest wavelength wins.
4. **Agent panel (hero demo):** text box → `POST /api/agent mode=plan` → plan card (variations, est. time) → **Approve** button → live runs over SSE → verdict. Add a chat box on `/api/chat` next to it.
5. **Compute pool panel** from `/api/compute`: two host cards (PC and VPS) with workers, run counts and best ρR. Poll every 10 s. **Machine selector** (All / PC / VPS): pass `host=` to `/api/leaderboard` and `/api/runs`. "All" (no `host`) is the combined view with only the best distinct designs across machines.
6. **Optimiser story:** best-so-far vs evaluations for one campaign (`/api/runs?summary=1&campaign_id=…`, cumulative max). Static figures are in `docs/figs/`.

## Facts to show correctly
- The winners are **Al (thin, inner) + C (outer)** ablators, not Be. Be can't be combined with Al or C because their opacity groups differ. Fix `cockpit/PLAN.md` where it says "Be ≫ Al".
- The LLM never scores; MULTI does. The AI plans, explains and flags.
- Pickets (a short pre-pulse) help at 527 and 1053 nm but hurt at 351 nm.

## Don'ts
- Never put the OpenAI key in the frontend. LLM calls go through the backend only.
- Don't commit `.env`, `runs/`, or new MULTI binaries or tables. MULTI is CPC-licensed: `cockpit/sim/multi.exe`, `m150304.f95` and `tables/` must be removed before the repo goes public.
- Don't change `nextexp/` or `contracts/` without telling us. If you need a backend change, ask.

When it works, commit to a branch `fe/cockpit-wiring` and open a PR into main.
