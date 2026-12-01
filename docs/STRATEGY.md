# Strategy: how we win (keep this short; cut from the bottom)

## Facts that decide everything
- One MULTI run is about 2 s, and we have 6 cores, so ~10,000 runs/hour. **Our data is our own run database.** We don't need external material data, because the challenge fixes the EOS/opacity tables (Be, Al, Carbon, W, DT).
- So we are *not* in the "expensive black box" regime where GP-BO or pretrained foundation models shine. Those methods are built for ~10–100 evaluations.

## Optimiser decision
- **Main engine: CMA-ES with restarts**, one per wavelength × layer recipe, run in parallel. It is robust at thousands of evaluations, has no hyperparameters to tune, and needs no GPU.
  - The friend's point that "tuning BO is overfitting" is right: tweaking the optimiser to our own benchmark is self-deception. Rule: default settings, fixed seeds, and always a random-search baseline at the same budget.
- **Kept, but for the cockpit:** GP plus an LLM proposer handle the *few-shot hypothesis* loop. A physicist's idea gets about 8 runs and the GP vetoes bad proposals. This is where sample-efficiency matters, so it is the right place for it.
- **Foundation models for black-box optimisation (BBO):**
  - The candidates are PFNs4BO, TabPFN-BO, GIT-BO and FIBO. They are transformers that do Bayesian inference *in context* in one forward pass. OptFormer and LLAMBO are the autoregressive ones.
  - They help when evaluations are scarce, which is not our case. Skip them; mention in the pitch that we considered and rejected them.
- **GPU surrogate (optional, cut first):** a small MLP ensemble trained on ≥2k runs. It is useful only for sensitivity maps ("which knob matters") and for the "screen 100k, verify 10" story.

## Physics parametrisation (≈8 dims, every knob has a meaning)
- **Target:**
  - DT radius R0.
  - 1–2 layers, each a material plus a thickness.
  - Material is categorical, so we use separate CMA runs per recipe: Be, Al, C, W, W-inner+Be-outer, and so on.
- **Pulse:** a foot at P_f for t_f, then a compression ramp P ∝ (1 − t/t_c)^(−α) capped at 330 TW, then a hold until t_end.
  - α is free. This is the Nuckolls/Kidder isentropic-compression family; the exact published exponents are not yet verified, which is exactly why α is searched rather than fixed.
  - The energy is fixed by rescaling to the budget, so the optimiser never wastes runs on invalid pulses.
- **Fidelity:** search on coarse zoning, then re-score the top-k at scoring zoning (400 DT cells, ablator ≤0.15 µm). Report the coarse-vs-fine gap.

## Differentiators (pick what survives the clock)
1. **Pulse Sculptor:** the physics basis above, shown in the UI as knobs with physical names.
2. **Wavelength frontier:** this answers the jury.
   - Compare the best ρR at each wavelength at its own budget, plus an *extra* study of ρR vs energy for each wavelength (0.5–2 MJ) to answer "does more energy pay off?".
   - Plot ρR per MJ and absorbed fraction.
3. **Red-team trust badge:** every claimed winner is re-run at scoring zoning, with a time-step refinement and a check of the 50%-mass rule. The cockpit shows "survived 3/3 attacks".
4. **Design lineage:** every run stores parent_id plus the hypothesis text, and the UI shows a tree. This is the "lab notebook" (frontend).
5. *(Optional)* GPU surrogate sensitivity map.

## Sparks from random keywords (kept only what is useful)
- **Tsunami shoaling and sumo timing → shock phase-focusing.** The pulse should make every shock reach the centre at the same instant. Score bonus: ρR is highest when shocks coalesce at stagnation. The UI marks shock arrival times on the r–t plot.
- **Kintsugi seam → a thin inner W "preheat shield"** under a Be ablator. High-Z blocks radiation preheat, which keeps DT on a low adiabat. Make it an explicit recipe in the search.
- **Nautilus growth → log-spaced pulse knots** that crowd toward t_c, where the power climbs fastest.
- **Bonsai training → warm-start transfer.** Seed the 527 and 1053 searches, and each energy-scan point, from the best design so far. This gives the *scaling* story: knowledge transfers across wavelength and energy.
- **Slime mold → portfolio search.** Run many small CMA populations (recipes) and kill the losers by successive halving.
- **Bebop substitution → material-swap moves.** Take the best design and swap the material in each layer. One click in the UI.
- **Ice-core stratigraphy → the r–t flow plot styled as strata,** one band per material.

## Order of work (realistic; we underestimate time)
1. The runner pipeline works end-to-end at real ρR. **(blocking)**
2. The pulse parametrisation plus CMA-ES campaign across 3 wavelengths in parallel. Get a first leaderboard.
3. Real API serving those runs to the friend's UI.
4. Scoring-zoning re-run of the winners, then the 3 submission decks. **Deadline: by 15:30.**
5. Energy-scan study, then the efficiency slide.
6. Red-team badge, lineage, surrogate: only if time is left.
