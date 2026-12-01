# MULTI-IFE Cockpit

```
python app/server.py --port 8050      # then open http://localhost:8050
```
Needs: Python 3.12 with numpy, openai, anthropic (already installed). Keys come from `../.env`.

- **Design**: set every free parameter of the brief (wavelength slot, DT radius, ablator
  layers, laser pulse as Kidder / foot+ramp / free table, zoning). Live rule check.
  "Ask the AI": Claude Opus 5.5 drafts a design, GPT-5.5 critiques it.
- **Run**: Claude + GPT check the design before the run → unmodified MULTI-IFE (`sim/multi.exe`)
  → exact jury score (volume-averaged ρR, ≥50% DT mass) → Claude verifies the result, GPT analyses it.
- **Results**: animated target cross-section, ρ(r), r–t diagram, pulse, ρR(t). Download the input file.
- **Leaderboard**: best runs per wavelength. Click a row to open its full results.

Runs are stored in `sim/runs/app/<id>/`. Up to 4 MULTI runs execute in parallel (`runner.MAX_PARALLEL`).
Code generation and review through the APIs: `app/codegen/gen.py` (spec: `app/codegen/SPEC.md`).
