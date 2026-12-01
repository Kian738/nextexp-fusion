# Fusion Cockpit: agentic design of laser-driven DT compression (MULTI-IFE)

A physicist states a hypothesis in plain language. An LLM agent turns it into a plan of MULTI-IFE runs, and a human approves the plan. CMA-ES optimisers then search target and pulse designs on every machine available, with physics checks flagging implausible results. **The LLM plans, explains and triages; MULTI does the scoring.**

## Results (scoring fidelity; details in `docs/SUBMISSION.md`)

| λ | Energy | ρR (g/cm²) | Design |
|---|---|---|---|
| 351 nm | 1.0 MJ | see `submission/351.json` | Al (thin, inner) + C ablator, foot + ramp pulse |
| 527 nm | 1.5 MJ | see `submission/527.json` | Al + C, picket + foot + ramp |
| 1053 nm | 2.0 MJ | see `submission/1053.json` | Al + C, picket + foot + ramp |

**Efficiency:** the shortest wavelength wins at every energy (351 nm at 1 MJ gives 0.93; 1053 nm at 2 MJ gives 0.52). More energy does not help, because the 330 TW cap and the 15 ns window bind. Figures are in `docs/figs/`.

## Pipeline
```
question ──► LLM agent (plan) ──► human approve ──► CMA-ES portfolio (recipes × pulse families)
                                                     │  quick runs (PC: WSL ×5, VPS: ARM ×2)
                                                     ▼
                     physics checks (CR, late stagnation, absorption, single-dump spikes) ──► LLM triage
                                                     ▼
                     polish at scoring fidelity ──► finalize (energy calibration, ±1% robustness) ──► submission/
```

## Run it
```
python -m nextexp.api 8001                         # API + SSE; ingests runs/campaigns/*.jsonl, needs no MULTI to browse
python scripts/refine.py --wl 351 --recipe Al+C    # CMA campaign (needs MULTI in ext/multi/m, WSL on Windows)
python scripts/polish.py --wl 351 --src 'polish_351_*'   # CMA at scoring fidelity
python scripts/finalize.py --wl 351 --top 4        # re-score, calibrate, check, export submission/351_fort.12
python scripts/efficiency.py                       # wavelength × energy study
python scripts/fig_pitch.py                        # r–t and efficiency figures
python tests/test_fusion.py
```

**VPS worker:** copy `nextexp/`, `scripts/` and `ext/multi/m` (native build) to the server, then run the same scripts. Logs prefixed `vps_` are shown as the VPS host in `/api/compute`.

## Layout
- `nextexp/fusion/`: MULTI wrapper (deck, runner, cache), rules, parametrisation, CMA campaigns
- `nextexp/api.py`: HTTP API (leaderboard, runs, profiles, submission, efficiency, compute, agent, chat, triage)
- `cockpit/`: web frontend. `contracts/`: API types
- `runs/campaigns/`: every run (JSONL). `data/profiles/`: r–t snapshots. `submission/`: final decks
- `docs/`: SUBMISSION, cockpit integration, backlog, figures

MULTI-IFE is CPC-licensed and is not part of this repo's licence. Remove `cockpit/sim/` before going public.
