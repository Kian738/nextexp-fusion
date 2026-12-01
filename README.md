# nextexp: "which experiment should we run next?"

## In one sentence
An agent that proposes experiments, throws out impossible ones, picks the few that are most worth the lab's time, learns from the results, and repeats. Every decision is written to a log.

## How it works (one round)
1. **Propose:** an LLM (GPT, or a built-in stand-in when offline) suggests experiments, each with a one-line reason.
2. **Validate:** suggestions that can't be run (unknown reagent, out of range, already done) are rejected, and the reason is logged.
3. **Select:** a statistical model (a Gaussian process, GP) predicts each candidate's outcome *and how unsure it is*. We pick a batch that balances "probably good" against "we'd learn a lot". The batch is kept diverse, like filling a plate. The LLM gets at most half the slots, and only for ideas the model doesn't rate as poor.
4. **QC:** failed or NaN runs are flagged, outliers are detected, replicates are averaged, and there is a Z′ assay-quality score.
5. **Learn:** the model is refit on the new results, and the next round starts.

## How we know it works
We replay real published datasets in which *every* outcome is known (1,728 reactions; 149k protein variants), so the "lab" is simulated honestly. Over 10–30 repeats with different random starts:
- It beats random picking clearly on both real datasets (statistically significant).
- **Shuffle test:** if we scramble which result belongs to which experiment, the advantage disappears. So it is really learning from the data. A 2025 study found that LLM-only lab agents *fail* this test (Gupta et al., arXiv 2509.21403), which is why the statistics, not the LLM, make the final call.

## Map to the challenges
- **UniteLabs** (noisy plates): batch selection + QC module (Z′, outliers, replicates).
- **Marvel Fusion** (few real shots, biased simulations): a sim-to-real model, real ≈ ρ·simulation + learned correction (in progress, synthetic demo).
- **TUM.ai** (too many candidates): the GB1 protein benchmark already shows it. Next step is protein-language-model features (ESM-2, which fits on our GPU).

Files: `RESULTS.md` (numbers), `RESEARCH.md` (literature, with verified vs unverified claims marked), `DATA.md` (data sources and licences), `nextexp/` (code).
