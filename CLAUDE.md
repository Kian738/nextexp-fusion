# nextexp-fusion: agent rules

Marvel Fusion hackathon: maximise ρR of a laser-driven DT sphere in MULTI-IFE at 351 / 527 / 1053 nm (1 / 1.5 / 2 MJ, P ≤ 330 TW, pulse in 0–15 ns, no CH/HDC). See README.md and docs/ARCHITECTURE.md.

- `nextexp/fusion/rules.py` encodes the rules; every design passes `validate()` before it is simulated.
- `nextexp/api.py` (port 8001) is the backend; `cockpit/app` is the web frontend (port 8050); `pitch/` is the deck.
- The LLM plans, explains and triages. It never sets a score: MULTI does.
- Final numbers come only from scoring-fidelity runs (`scripts/finalize.py`).
- Secrets: never commit `.env` (OPENAI_API_KEY).
- MULTI-IFE is CPC-licensed: `ext/` is gitignored. Remove `cockpit/sim/` before the repo goes public.

```
python -m nextexp.api 8001
python cockpit/app/server.py --port 8050
python tests/test_fusion.py
```
