# Backlog

## Open
- [ ] 351 nm ρR ≥ 1.0 not reached (best 0.941). Next: BIPOP restarts and a free-form pulse at scoring fidelity.
- [ ] Remove the MULTI-IFE binary, source and tables (`cockpit/sim/`) before the repo goes public. The CPC licence forbids it.
- [ ] Correct "Be ≫ Al" in `cockpit/PLAN.md`. With an optimised pulse, Al (inner) + C (outer) wins at every wavelength.
- [ ] BIPOP-CMA restarts for global search.
- [ ] Surrogate MLP screening of candidate designs.
- [ ] Platform-managed compute dispatch (SSH workers) instead of manual orchestration.

## Done
- [x] Final scores at scoring fidelity: 351 nm **0.941**, 527 nm **0.813**, 1053 nm **0.554** g/cm². Energy calibrated, ±1% robust. About 5.1k MULTI runs.
- [x] Board page (`cockpit/app/static/board.html`) reads the nextexp API on `:8001` (`?api=` overrides); element tiles styled.
- [x] Repo cleanup: legacy optimiser, old prompts and dead tests removed; AGENTS.md and CLAUDE.md current.
- [x] Submission decks for 351, 527 and 1053 nm, re-scored at scoring fidelity (`submission/`). See [SUBMISSION.md](SUBMISSION.md).
- [x] Efficiency study: best ρR per wavelength and energy, with physics explanation (`runs/efficiency.jsonl`).
- [x] Agent flow: ask, plan, approve, run, explain.
- [x] Physics checks on every run: convergence ratio, late stagnation, absorption bounds, single-dump spikes.
- [x] Picket pulse family: +1–7% ρR at 527 and 1053 nm.
- [x] Tungsten layer tested (Tungsten2015, MULTI-3D, 30 groups). W combines only with Be. On the best Be design at 351 nm, a W inner layer gave 0.80–0.81 and a W outer layer gave 0.39–0.53. W hurts. Dropped.
- [x] VPS ARM worker with a native MULTI build. Results match the PC build bit for bit.
- [x] API: host filter, gzip, profiles served from `data/profiles/` (no MULTI needed), `/api/leaderboard`, `/api/submission`, `/api/efficiency`, `/api/compute`, and `runs?summary=1`.
- [x] Figures in `docs/figs/`: CMA-ES vs random, r–t winners, efficiency frontier.
- [x] Offline HTML pitch deck in `pitch/`.
