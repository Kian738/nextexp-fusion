# RESEARCH.md: choosing the next experiment (sweep 2026-12-01)

Legend: ✅ = abstract opened and checked by the main model's verification pass · ⚠️ = from a subagent summary only, so check before putting it on a slide.

## Headline evidence for our architecture (LLM proposes → GP selects)
- ✅ **Gupta et al., "LLMs for Bayesian Optimization in Scientific Domains: Are We There Yet?"** (arXiv 2509.21403, Sep 2025, EMNLP Findings). The abstract says that replacing true outcomes with **randomly permuted labels has no impact** on LLM-agent performance, and that linear bandits and GP optimisation **consistently outperform LLM agents**. → This is the paper behind our **shuffle test**: we run the same test on our own loop and show that ours *does* degrade when we shuffle outcomes.
- ✅ **LLAMBO** (Liu et al., arXiv 2402.03921, ICLR 2024 poster): an LLM used as warm-start, surrogate and sampler inside BO. Code: github.com/tennisonliu/LLAMBO (MIT ⚠️).
- ✅ **BORA** (Cissé et al., arXiv 2501.16224, IJCAI 2025): the GP stays in charge, and the LLM contextualises BO and suggests regions, with a limited number of LLM calls. A 2026 Digital Discovery follow-up ⚠️.
- ❌ arXiv 2607.04508 does **not** support "LLAMBO-style agents fail to use feedback" (it is a self-driving-lab paper). Don't cite it for that.

## Ranked shortlist: 5 methods worth implementing today
1. **LLM proposer + validator + GP/ensemble selector with diversity (our core loop)**
   *Why it impresses:* it answers the known failure mode head-on: LLMs bring priors and reasons, statistics decides, and every rejection is logged with its reason. The shuffle test is the falsification control scientists respect.
   *Risk:* on enumerated benchmarks the LLM adds little beyond GP+pool, so it has to be framed as "priors plus explanations, never trusted blindly". It also costs API time.
2. **Batch UCB/EI with greedy diversity penalty (local-penalisation style)** for plate-based screening (UniteLabs).
   *Why:* labs run 96-well plates, not one experiment at a time; q-batch selection maps directly onto that.
   *Risk:* diversity radius is a tuning knob. Show an ablation.
3. **Multi-fidelity / sim-to-real discrepancy model: y_real ≈ ρ·sim + δ(x), with δ as a GP** (Kennedy & O'Hagan 2001 ⚠️). For Marvel Fusion.
   ✅ Irshad et al. 2022/23 (arXiv 2210.03484), MO+MF BO for laser-plasma acceleration, cut optimisation time "by an order of magnitude". Shalloo et al. 2020 Nat Commun (BO of a laser wakefield accelerator) is ⚠️ (paywall blocked verification).
   *Why:* few expensive shots plus many biased simulations is exactly their problem.
   *Risk:* our toy is synthetic; say so loudly.
4. **Protein-LM embeddings + low-N batch active learning** (EVOLVEpro, Science 2025 ⚠️; ALDE, Nat Commun 2025 ⚠️; ✅ FolDE arXiv 2510.24053: "23% more top 10% mutants than the best baseline ALDE method" over 20 targets). ESM-2 650M in fp16 ≈ 1.3 GB of weights, so it fits a 6 GB card (our arithmetic). For TUM.ai triage.
   *Why:* this is today's state of the art for "models propose more than labs can test".
   *Risk:* embedding 150k GB1 variants takes time; use 35M/150M or one-hot as fallback.
5. **Foundation-model surrogate: TabPFN / PFN-based BO** (PFNs4BO, ICML 2023 ⚠️; ✅ IQS-BO arXiv 2610.01269, Oct 2026: predicts "the probability that each candidate is the best in the set", with no acquisition optimisation; the ">10x faster" figure is **not** in the abstract).
   *Why:* new (2026) and a strong wildcard; it needs no GP hyperparameter fitting at low N.
   *Risk:* TabPFN needs about 8 GB VRAM per README ⚠️, so 6 GB is marginal (CPU works for small n). The weights' licence is non-commercial ⚠️.

## Noisy-lab-data QC (UniteLabs)
- Z′ = 1 − 3(σ_p + σ_n)/|μ_p − μ_n| (Zhang, Chung & Oldenburg, J Biomol Screen 1999). Z′ > 0.5 excellent, 0 to 0.5 marginal, < 0 unusable ⚠️ (GraphPad/IUPAC summaries).
- B-score: per-plate median polish for row/column effects, residual/MAD (Brideau 2003 ⚠️).
- Failed-experiment / unknown-constraint classifier: Anubis/Atlas (Hickman et al., Digital Discovery 2025 ⚠️; github.com/aspuru-guzik-group/atlas, MIT).
- Heteroscedastic BO: Griffiths et al. (arXiv 1910.07779 ⚠️).

## Autonomous labs context (for the intro slide) ⚠️
Coscientist (Nature 2023), ChemCrow (NMI 2024, repo MIT), Google AI co-scientist (2025, Elo-tournament ranking of hypotheses, no code), Sakana AI Scientist-v2 (2025), FutureHouse Robin (2025, Apache-2.0). Almost all of them pick the next experiment by **LLM reasoning alone**. That is the gap that Gupta et al. 2025 exposes and our design closes.

## DeepMind / Google ⚠️
AlphaEvolve and FunSearch: no official code, and OpenEvolve (Apache-2.0) is the open re-implementation. AlphaFold 3 needs an A100-class GPU, so it is **not runnable on a 6 GB card**. GNoME: the data is in Materials Project.

## Tooling
BoTorch (MIT, active, `optimize_acqf_discrete` for enumerated pools) is fastest if we need it; BayBE (Apache-2.0) is easiest for discrete spaces. For the MVP we use sklearn only, which means no install risk on venue wifi. Olympus/Summit are stale (last commits 2023/2024 ⚠️).
