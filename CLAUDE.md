# nextexp-fusion: agent rules

Marvel Fusion hackathon challenge: maximise ρR of a laser-driven DT sphere in MULTI-IFE (1D rad-hydro) at 351, 527 and 1053 nm. The agentic BO loop proposes designs, and a physicist cockpit UI drives it.

- **Contract:** `contracts/types.ts` is the only interface between `nextexp/` (backend) and `web/` (frontend). Change it only via a PR labelled `contract`.
- **Rules:** `nextexp/fusion/rules.py` encodes the challenge rules. Every design passes `validate()` before it is simulated.
- **Ownership:**
  - Backend lives in `nextexp/` and is worked on in `be/*` branches.
  - Frontend lives in `web/` and is worked on in `fe/*` branches.
  - Coordinate via GitHub Issues: labels `frontend`, `backend`, `contract`, `blocked`, `question`.
- **Agents:**
  - Use Sonnet subagents for coding.
  - Use `codegraph_explore` before grep or reading files.
  - Keep diffs small.
- **Secrets:** never commit `.env` (OPENAI_API_KEY).
- **MULTI-IFE** is under the CPC licence: it is NOT committed. Get it with `scripts/get_multi.sh` into `ext/multi/`, and build it in WSL with `gfortran -O2 m150304.f95`.

Run:
```
python contracts/mock_server.py              # mock API :8000 (stdlib only)
uv run python -m nextexp.api                 # real API :8000 (once built)
cd web && npm i && npm run dev               # UI :5173
uv run pytest -q
```
