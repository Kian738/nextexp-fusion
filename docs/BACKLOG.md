# Backlog (prioritised). Decks due 15:30; pitch 16:15.

## Now (compression)
- [x] 3-layer runs: no gain over Al+C
- [ ] Scoring-fidelity polish (351 at 0.938, 527 and 1053 running)
- [ ] **15:05 (auto, runs/switchover.sh): stop polishes → `scripts/finalize.py --wl 351/527/1053 --top 6`** (re-score at scoring fidelity, calibrate energy, robustness)
- [x] Commit `submission/` and write `docs/SUBMISSION.md` (design table, checks, decks)
- [x] Efficiency answer table plus physics explanation (cap/window binding, n_c ∝ λ⁻², IB-only caveat) in SUBMISSION.md

## Pitch (by 15:30)
- [ ] Figures:
  - [x] CMA vs random (done, in docs/figs)
  - [x] r–t plot of the winners
  - [x] efficiency frontier
  - [x] architecture diagram (optimiser → fidelity ladder → physics checks → LLM triage → human approve)
- [x] Agent demo script: Ask → Plan → Approve → Run → Explain
- [x] README: how to run (API, cockpit, campaigns, VPS worker)

## Frontend (friend: see docs/FRIEND_PROMPT.md)
- [ ] Haiku `fe/wow-touches`: element tiles, λ chips, ρR gauge, docs/UX_PLAN.md (running)
- [ ] Pitch deck `pitch/`
- [ ] Cockpit wired to `:8001` (leaderboard, implosion view, efficiency, agent, compute pool)
- [ ] Review the friend's PR `fe/cockpit-wiring`

## Later / optional
- [ ] BIPOP-CMA restarts for global search
- [ ] Surrogate MLP screening
- [ ] Platform-managed compute dispatch (SSH workers) instead of manual orchestration
- [ ] Remove the MULTI binary, source and tables from `cockpit/` before going public


## Done
- [x] Tungsten: Tungsten2015 (MULTI-3D 2026.2 mat_W-1.0, 30 groups) integrated; W combines with Be only. Tested on best Be (0.848 @351): W inner 0.05–0.5 µm → 0.80–0.81, W outer → 0.39–0.53. W hurts (mass + radiation), dropped
- [x] Picket pulse family (+1–7% at 527 and 1053 nm)
- [x] Physics plausibility flags; AI chat, plan/approve agent (backend)
- [x] VPS ARM worker (native MULTI, bit-identical)
- [x] API: host filter, gzip, profiles from data/profiles (30 snapshots, no MULTI needed), /leaderboard, /submission, /efficiency, /compute, runs?summary=1
