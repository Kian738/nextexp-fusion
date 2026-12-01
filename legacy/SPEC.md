# nextexp — MVP interface contract (keep every file small, numpy/sklearn only)

Package dir: `nextexp/`. Python 3.13, numpy, pandas, scikit-learn, matplotlib available. No BoTorch.

## Oracle data format (written by data builder, read by everyone)
`data/<name>/oracle.csv` — one row per fully-enumerated candidate; feature columns + `y` (float, HIGHER IS BETTER).
`data/<name>/meta.json` — `{"name":..., "features":[...], "categorical":[...], "objective":"y", "noise_sd": float, "synthetic": bool, "source":..., "license":...}`

## Modules
- `space.py`: `class Space(df_candidates, features, categorical)`; `encode(df)->np.ndarray` (one-hot categoricals, min-max numerics); `validate(proposals: list[dict]) -> (valid_df, rejects: list[dict])` — reject if feature missing/unknown value/out of range/not in enumerated set/already measured; each reject carries `"reason"`.
- `surrogates.py`: `GPSurrogate` (sklearn GP, Matern+WhiteKernel, normalize_y) and `EnsembleSurrogate` (10 bootstrap RandomForest/ExtraTrees). Both: `fit(X,y)`, `predict(X)->(mu, sd)`.
- `acquisition.py`: `ucb(mu,sd,beta)`, `ei(mu,sd,best)`; `select_batch(X_pool, scores, q, min_dist)` greedy top-score with diversity (skip candidates within min_dist of already chosen; fallback fill).
- `qc.py`: `clean(df_results) -> (clean_df, flags)` — drop NaN/inf, flag failed runs, robust z outlier flag (MAD>5), average replicates. `z_prime(pos, neg)` = 1 - 3(sd_p+sd_n)/|mu_p-mu_n|.
- `proposer.py`: `propose(history_df, space, n, rng) -> list[dict]` with `{"params":{...}, "reasoning": str}`. Uses OpenAI (`gpt-4o-mini`, JSON output) iff `OPENAI_API_KEY` set and `openai` importable; else `MockProposer`: perturbs top observed points + random, and deliberately emits ~10% invalid proposals so the validator is exercised.
- `loop.py`: `run(oracle_df, meta, strategy, n_init, q, n_rounds, seed, shuffle=False, log_path=None) -> np.array best_so_far per round`. strategy in {"random","gp_ucb","ens_ucb","llm+gp"}. Observations = oracle y + Gaussian noise(meta.noise_sd). `shuffle=True` permutes observed y before fitting each round (control). Logs every round as JSONL (proposals, rejects+reason, chosen, y, model preds).
- `benchmark.py`: CLI `python -m nextexp.benchmark --data data/<name> --seeds 10` → runs all strategies + `gp_ucb` with shuffle, saves `results/<name>.csv` and `results/<name>.png` (mean best-so-far ±95% CI = 1.96·sd/sqrt(n) — or t-based, vs number of experiments; also normalised regret/“fraction of top-1% found”).
