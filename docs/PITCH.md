# Pitch notes (16:15, 5 min)

## 1. Result (30 s)
- Best ρR at scoring fidelity: 351 nm reaches about 0.94; 527 nm and 1053 nm are in the SUBMISSION table.
- All three decks have been checked:
  - energy is within budget (calibrated against what MULTI reports);
  - peak power is ≤ 330 TW;
  - the full 100 ns run completes;
  - ρR holds within ±1% when the radius is perturbed by ±1%.
- Figure: `docs/figs/rt_winners.png`, an r–t plot of the shells converging.

## 2. Efficiency answer (45 s)
- Figure: `docs/figs/efficiency_frontier.png`.
- **351 nm gives the most ρR per MJ.** Light is absorbed nearer the ablation front because n_c ∝ λ⁻², and ablation pressure scales as P_abl ∝ (I/λ)^{2/3}.
- **More energy does not help.** The 330 TW cap and the 15 ns window both bind, so extra energy only lengthens the foot, which preheats the fuel.
- **Caveat:** MULTI models inverse-bremsstrahlung absorption only, with no laser–plasma instabilities or hot electrons. Conversion losses (2ω about 75%, 3ω about 50%) are outside the budget.

## 3. How (90 s): agent workflow
```
Physicist question
   │
   ▼
LLM agent ── plan (recipes, pulse families, budget) ──► HUMAN APPROVES
   │
   ▼
CMA-ES portfolio ─ quick runs on the PC (5 WSL workers) + VPS (ARM) ─ ~5k MULTI runs
   │
   ▼
physics checks: convergence ratio, late stagnation, absorption ≤ 1, single-dump ρR spikes
   │
   ▼
LLM triage (suspicious / promising / novel + reason)     ← the LLM never scores
   │
   ▼
polish at scoring fidelity ─► finalize (energy calibration, robustness) ─► fort.12
```
- **Why this split:** quick runs overstate ρR by up to 10%, so every final decision is made at scoring fidelity.
- **The LLM's role:** it plans, explains and flags. MULTI does the scoring. A human approves before any compute is spent.

## 4. Live demo (60 s)
1. In the cockpit, ask: *"Does a high-Z inner layer help at 351 nm?"*
2. The agent proposes a plan: W+Be and Al+C, 8 runs each. **Approve** it.
3. Runs stream in. The leaderboard has a PC/VPS badge on each row.
4. The agent explains the result. **W makes ρR worse in every position tried** (radiative preheat and mass); Al as a thin inner layer works as a preheat shield.
5. Triage flags one quick-fidelity outlier as *suspicious*, a single-dump spike.

## 5. Scaling (30 s)
- Workers on any machine append JSONL files; the API merges them, and the frontend shows a combined view or one machine at a time.
- Next steps:
  - a surrogate model to pre-screen candidates;
  - free-form pulses, which are already implemented;
  - a cluster queue.

## Findings worth saying
- **Al inside, C outside.** The thin Al layer shields against preheat; the C layer is the ablator.
- **Pulse shape.** The best designs use a foot followed by a power-law ramp with α ≈ 2, close to Kidder's self-similar compression. At 527 and 1053 nm a picket helps.
- **Negative results:**
  - Three-layer stacks did not beat Al+C.
  - Be alone reached 0.85.
  - W lowered ρR in every position tried (0.39–0.81).
