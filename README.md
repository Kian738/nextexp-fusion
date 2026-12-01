# Fusion Cockpit

An agent-driven search for laser-driven DT compression designs in MULTI-IFE, a 1D radiation-hydrodynamics code. A physicist states a hypothesis. The agent plans simulation runs, and a human approves them. CMA-ES then searches the target and pulse designs on every available machine. Physics checks flag implausible results. **The LLM plans, explains and triages. MULTI does the scoring.**

## Results

Final designs are scored at scoring fidelity. See [`docs/SUBMISSION.md`](docs/SUBMISSION.md) for checks and details.

| Wavelength | Energy | Design | ρR (g/cm²) |
|---|---|---|---|
| 351 nm | 1.0 MJ | Al 22 µm (inner) + C 70 µm, foot and ramp pulse | **0.941** |
| 527 nm | 1.5 MJ | Al 59 µm + C 27 µm, picket, foot and ramp pulse | **0.813** |
| 1053 nm | 2.0 MJ | Al 61 µm + C 57 µm, picket, foot and ramp pulse | **0.554** |

**Efficiency (quick-run fidelity):** the shortest wavelength gives the most ρR at every energy. At 1 MJ, 351 nm gives 0.93 g/cm². At 2 MJ, 1053 nm gives 0.52 g/cm². More energy does not help. The 330 TW power cap and the 15 ns window both bind. Figures are in [`docs/figs/`](docs/figs).

## Pipeline

```
question ─► agent (plan) ─► human approves ─► CMA-ES portfolio (PC + VPS workers)
                                                     │
                                                     ▼
          physics checks ─► LLM triage ─► polish at scoring fidelity ─► finalize ─► submission/
```

## Quick start

```
python scripts/demo.py                # pitch: API :8001 + cockpit :8050 + deck :8090, opens all
python -m nextexp.api 8001            # API and SSE on :8001. Browses runs without MULTI.
python tests/test_fusion.py           # tests
```

These scripts need MULTI-IFE in `ext/multi/`. On Windows they run it through WSL.

```
python scripts/refine.py --wl 351 --recipe Al+C          # CMA-ES campaign
python scripts/polish.py --wl 351 --src 'polish_351_*'   # re-run at scoring fidelity
python scripts/finalize.py --wl 351 --top 4              # calibrate energy, check, write submission/
python scripts/efficiency.py                             # wavelength × energy study
python scripts/fig_pitch.py                              # figures
```

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): system design, API, data locations, fidelity ladder, agent workflow, workers
- [`docs/SUBMISSION.md`](docs/SUBMISSION.md): final designs, checks, material choices, efficiency study
- [`docs/PITCH.md`](docs/PITCH.md): pitch notes
- [`docs/BACKLOG.md`](docs/BACKLOG.md): open work and completed milestones
- [`docs/figs/`](docs/figs): figures

## Layout

- `nextexp/`: optimiser, MULTI wrapper, rules, agent, API
- `cockpit/`: web UI
- `contracts/`: API types and mock server
- `scripts/`: campaigns, polish, finalize, figures
- `runs/campaigns/`: every simulation, one JSON record per line
- `data/profiles/`: r–t profile snapshots
- `submission/`: final designs and decks
- `pitch/`: offline HTML deck

MULTI-IFE is CPC-licensed and is not covered by this repo's licence. Remove `cockpit/sim/` before the repo goes public.
