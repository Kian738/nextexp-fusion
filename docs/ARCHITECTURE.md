# Architecture

## System overview

The project maximises the fuel compression (ρR) of a laser-driven DT sphere. MULTI-IFE, a 1D radiation-hydrodynamics code, scores each design. CMA-ES searches target and pulse designs. An LLM agent plans runs, explains results and flags suspicious ones. The LLM never scores. MULTI does.

| Part | Path | Role |
|---|---|---|
| Rules | `nextexp/fusion/rules.py` | Challenge limits. Every design passes `validate()` before it runs. |
| Deck and runner | `nextexp/fusion/deck.py`, `runner.py` | Writes MULTI decks and runs them through WSL (PC) or natively (VPS). Caches results by deck hash. |
| Parametrisation and campaigns | `nextexp/fusion/param.py`, `campaign.py`, `scripts/` | Pulse and target parameters, CMA-ES campaigns, polish, finalize. |
| Agent and triage | `nextexp/agent.py` | Plan, run and chat tools. Physics triage. |
| API | `nextexp/api.py` | HTTP and SSE server on port 8001. |
| Cockpit | `cockpit/` | Web UI for the API. |
| Contracts | `contracts/` | `types.ts` (API types) and `mock_server.py`. |
| Pitch | `pitch/` | Offline HTML deck built by `pitch/build.py`. |

## Optimiser

CMA-ES. One campaign per wavelength and layer recipe, run in parallel. A random-search baseline runs at the same budget for comparison. Pulse parameters are a foot, a power-law ramp and an optional picket. The pulse is rescaled to the energy budget, so the search does not spend runs on invalid pulses. Restarts are not yet implemented (see `BACKLOG.md`).

Foundation models for black-box optimisation were considered and rejected. They suit tens of evaluations. This project runs thousands of cheap ones.

## Fidelity ladder

Two fidelities exist. Search runs use quick settings. Final decisions use scoring settings.

| Setting | Quick (search) | Scoring (final) |
|---|---|---|
| DT cells | 120 | 400 |
| Ablator cell size | default | ≤ 0.15 µm |
| Output interval | 0.4 ns | 0.05 ns |
| Used for | CMA-ES campaigns, efficiency study | Top-k re-scoring, submission decks |

Quick runs can overstate ρR by a few percent. Rank candidates at scoring fidelity only.

## Agent workflow

1. **Plan.** `POST /api/agent` with `mode: "plan"`. The agent validates each proposed run and returns a plan. Nothing launches.
2. **Approve.** `POST /api/agent/approve`. The plan's runs start. Progress streams on `/api/events`.
3. **Run.** Campaign workers append results to `runs/campaigns/*.jsonl`.
4. **Triage.** `GET /api/triage` flags runs as suspicious, promising or novel. Add `?llm=1` for an LLM explanation.
5. **Finalize.** `scripts/polish.py` and `scripts/finalize.py` re-score the top designs at scoring fidelity, calibrate the energy and write `submission/`.

## API

Start with `python -m nextexp.api 8001`. The server ingests `runs/campaigns/*.jsonl` at startup.

GET:
- `/api/health`: backend status and MULTI availability.
- `/api/rules`: challenge rules and limits.
- `/api/materials`: material properties.
- `/api/runs`: all runs. Filters: `campaign_id`, `wavelength_nm`, `host`, `limit`, `summary=1`.
- `/api/runs/{id}`: one run, including its pulse.
- `/api/runs/{id}/profiles`: r–t profiles. Returns 404 until the run is done.
- `/api/leaderboard`: best distinct designs per wavelength. Filter: `host`.
- `/api/submission`: final designs with their checks.
- `/api/efficiency`: wavelength × energy study from `runs/efficiency.jsonl`.
- `/api/compute`: status of the PC and VPS workers.
- `/api/campaigns`: all campaigns.
- `/api/campaigns/{id}`: one campaign.
- `/api/agent/plan/{id}`: one plan.
- `/api/triage`: physics flags per run. Add `?llm=1` for an LLM explanation.
- `/api/events`: server-sent events (`run`, `campaign`, `log`, `plan`).

POST:
- `/api/validate`: check a design against the rules.
- `/api/runs`: start one run. Returns 422 for an invalid design.
- `/api/hypotheses`: turn a hypothesis into candidate designs.
- `/api/agent`: start the agent. With `mode: "plan"`, it returns a plan.
- `/api/agent/approve`: approve a plan and start its runs.
- `/api/chat`: ask a question about the run data. Needs `OPENAI_API_KEY`.
- `/api/campaigns`: start a campaign. Strategy: `bo`, `random` or `llm+bo`.
- `/api/campaigns/{id}/stop`: stop a campaign.

## Data locations

- `runs/campaigns/*.jsonl`: one JSON record per simulation. This is the database. Fields include `wl`, `recipe`, `tag`, `gen`, `x`, `rhoR`, `status` and `design`. Files prefixed `vps_` come from the VPS worker.
- `runs/efficiency.jsonl`: wavelength × energy study.
- `data/profiles/*.json.gz`: r–t profiles of the top designs. The API serves them without MULTI.
- `submission/<wl>.json` and `submission/<wl>_fort.12`: final designs, checks and MULTI decks for 351, 527 and 1053 nm.
- `ext/multi/`: MULTI-IFE build. Not committed.

## Workers

- **PC.** MULTI runs in WSL with 5 workers. Build it in WSL with `gfortran -O2 m150304.f95`. Get the source with `scripts/get_multi.sh`.
- **VPS.** An ARM server runs a native MULTI build with 2 workers. Copy `nextexp/`, `scripts/` and `ext/multi/m` to the server, then run the same scripts. Its runs appear with host `vps` in `/api/compute`.

Both workers append to `runs/campaigns/*.jsonl`. The API merges the files.

## Physics and rules

- **Target.** A DT sphere with ablator layers of Be, Al, C or W. Tested with up to three layers. CH and HDC are banned.
- **Pulse.** P(t) inside the 0–15 ns window, capped at 330 TW. An optional picket adds a short pre-pulse.
- **Energy.** Fixed per wavelength: 1.0 MJ at 351 nm, 1.5 MJ at 527 nm, 2.0 MJ at 1053 nm.
- **Opacity groups.** Be and W use 30 groups. Al and C use 20 groups. The two sets stay apart in a design.
- **Carbon.** The C layer uses graphite density (2.0 g/cc), not HDC.

## Licence

MULTI-IFE is CPC-licensed. Its binary, source and tables sit in `cockpit/sim/`. Remove them before the repo goes public.
