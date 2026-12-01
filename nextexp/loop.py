"""Closed-loop simulation against a fully enumerated oracle."""
import json

import numpy as np
import pandas as pd

from .acquisition import select_batch, ucb
from .space import Space
from .surrogates import DiscrepancySurrogate, EnsembleSurrogate, GPSurrogate

STRATEGIES = ("random", "gp_ucb", "ens_ucb", "llm+gp", "mf_gp")
N_INIT, Q, N_ROUNDS = 8, 4, 10
BETA = 2.0
MIN_DIST = 0.5


def _surrogate(strategy, seed):
    return EnsembleSurrogate(seed=seed) if strategy == "ens_ucb" else GPSurrogate(seed=seed)


def run(oracle_df, meta, strategy, n_init=N_INIT, q=Q, n_rounds=N_ROUNDS, seed=0,
        shuffle=False, log_path=None):
    """Returns np.array of best-so-far TRUE y, length n_rounds+1 (index 0 = after init)."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    features = list(meta["features"])
    cat = list(meta.get("categorical", []))
    noise = float(meta.get("noise_sd", 0.0))
    df = oracle_df.reset_index(drop=True)
    y_true = df["y"].to_numpy(float)
    space = Space(df, features, cat)
    X = space.encode(df)
    sim = df["y_sim"].to_numpy(float) if "y_sim" in df.columns else None
    if strategy == "mf_gp" and sim is None:
        raise ValueError("mf_gp needs a y_sim column in the oracle")
    rng = np.random.default_rng(seed)
    n = len(df)
    measured = np.zeros(n, bool)

    init = rng.choice(n, n_init, replace=False)
    obs_idx = [int(i) for i in init]
    obs_y = list(y_true[init] + rng.normal(0, noise, n_init))
    measured[init] = True
    space.mark_measured(obs_idx)
    best = [float(y_true[init].max())]

    log = open(log_path, "w", encoding="utf-8") if log_path else None
    for r in range(1, n_rounds + 1):
        pool = np.flatnonzero(~measured)
        if len(pool) == 0:
            best.append(best[-1])
            continue
        rec = {"round": r, "strategy": strategy}
        if strategy == "random":
            chosen = rng.choice(pool, min(q, len(pool)), replace=False)
        else:
            oi = np.array(obs_idx)
            oy = np.array(obs_y)
            y_fit = rng.permutation(oy) if shuffle else oy
            cand = pool
            if strategy == "llm+gp":
                from . import proposer  # lazy: only needed for this strategy
                hist = df.iloc[oi][features].assign(y=oy)
                props = proposer.propose(hist, space, 3 * q, rng)
                valid_df, rejects = space.validate(props)
                llm_idx = np.array([space.index_of(p) for p in valid_df.to_dict("records")],
                                   dtype=int)
                rec["proposals"] = props
                rec["rejects"] = rejects
                llm_idx = np.unique(llm_idx[~measured[llm_idx]]) if len(llm_idx) else llm_idx
            if strategy == "mf_gp":
                model = DiscrepancySurrogate(seed=seed).fit(X[oi], y_fit, sim[oi])
                rec["rho"] = float(model.rho)
                rec["a"] = float(model.a)
                predict = lambda idx: model.predict(X[idx], sim[idx])  # noqa: E731
            else:
                model = _surrogate(strategy, seed).fit(X[oi], y_fit)
                predict = lambda idx: model.predict(X[idx])  # noqa: E731
            mu, sd = predict(cand)
            score = ucb(mu, sd, BETA)
            reserved = np.array([], dtype=int)
            if strategy == "llm+gp" and len(llm_idx):
                # LLM proposes, GP vetoes: keep proposals scoring in the pool's top 20% of UCB,
                # then reserve up to q//2 slots for the best of them (diverse via select_batch).
                lmu, lsd = predict(llm_idx)
                lscore = ucb(lmu, lsd, BETA)
                ok = lscore >= np.quantile(score, 0.8)
                rec["llm_vetoed"] = int((~ok).sum())
                if ok.any():
                    keep = llm_idx[ok]
                    rs = select_batch(X[keep], lscore[ok], min(q // 2, ok.sum()), MIN_DIST)
                    reserved = keep[rs]
            rest = ~np.isin(cand, reserved)
            sel = select_batch(X[cand][rest], score[rest], q - len(reserved), MIN_DIST)
            chosen = np.concatenate([reserved, cand[rest][sel]])
            rec["llm_chosen"] = reserved.tolist()
            pm, ps = predict(chosen)
            rec["model_mu"] = pm.tolist()
            rec["model_sd"] = ps.tolist()
        chosen = np.asarray(chosen, dtype=int)
        if len(chosen) == 0:
            best.append(best[-1])
            continue
        y_obs = y_true[chosen] + rng.normal(0, noise, len(chosen))
        measured[chosen] = True
        space.mark_measured(chosen.tolist())
        obs_idx += chosen.tolist()
        obs_y += y_obs.tolist()
        best.append(max(best[-1], float(y_true[chosen].max())))
        if log:
            rec.update(chosen=chosen.tolist(), y_obs=y_obs.tolist(),
                       y_true=y_true[chosen].tolist())
            log.write(json.dumps(rec, default=str) + "\n")
    if log:
        log.close()
    return np.array(best)
