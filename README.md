# Fusion Cockpit — agentic design of laser-driven DT compression (MULTI-IFE)

A physicist states a hypothesis in plain language. An LLM agent proposes laser-target designs, a rules validator rejects infeasible ones, and MULTI-IFE (1D radiation-hydrodynamics) runs in parallel on the survivors. An optimiser learns from the results and proposes the next batch, while a live visual cockpit shows the loop as it runs.

## Layout

- `nextexp/` — optimisation backend (loop, surrogates, acquisition, QC, proposer)
- `nextexp/fusion/` — MULTI wrapper, design rules, and score
- `contracts/` — API contract and mock server
- `web/` — frontend cockpit
- `docs/` — documentation
- `legacy/` — earlier generic batch-BO work (GB1, Shields arylation)

## Quickstart

```
python contracts/mock_server.py              # mock API :8000 (stdlib only)
uv run python -m nextexp.api                 # real API :8000 (once built)
cd web && npm i && npm run dev               # UI :5173
uv run pytest -q
```
