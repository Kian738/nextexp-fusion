# RESULTS: final normalised regret after 48 experiments (8 init + 10 rounds × q=4), lower is better
Paired Wilcoxon test vs random over seeds. Plots: `results/<name>.png` (mean ± 95% t-CI). Run: `python -m nextexp.benchmark --data data/<name> --seeds N`, then `python summarize.py results/<name>.csv`.

| Dataset | Seeds | random | gp_ucb | llm+gp (mock LLM) | gp_ucb **shuffled** |
|---|---|---|---|---|---|
| GB1 (149k variants, real) | 10 | 0.771 | **0.453** (p=0.002) | 0.586 (p=0.010)* | 0.774 (≈ random, p=0.64) |
| Shields arylation (1728, real) | 30 | baseline | −0.060 vs random (p=0.004) | **−0.077 vs random (p<1e-4)** | +0.121 vs random (worse, p<1e-3) |
| Two-fidelity toy (synthetic) | 10 | 0.004 | 0.002 (p=0.08) | 0.002 | 0.005 |

*The GB1 llm+gp run happened partly before the reserved-slot fix; rerun before quoting it.

**Shuffle test passes:** permuting the outcomes destroys the advantage (GB1: it collapses to random; Shields: it is worse than random). The loop learns from feedback, which is the failure that Gupta et al. 2025 (arXiv 2509.21403) report for LLM-only agents.

**Sim-to-real arm (`mf_gp`, real ≈ a + ρ·sim + GP correction): INCONCLUSIVE.** v1 of the toy had a negligible simulator bias (trusting the sim alone gave 0 regret), so even the shuffled control "won". In v2 the simulator has a false peak: on 20 seeds with 18 experiments, mf_gp is slightly *worse* than random (+0.011, p=0.01). The 2D toy is too easy for random to be beaten (random regret ≈ 0.01). Redesign it in higher dimension once the Marvel Fusion brief is known.

Caveats: the LLM arm used the **mock** proposer (no OpenAI key or package here). Real datasets were run with noise_sd=0. The toy is too easy to separate the methods, and its multi-fidelity model (ρ·sim+δ) is not built yet.
