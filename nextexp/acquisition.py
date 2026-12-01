"""Acquisition functions (maximisation convention) and diverse batch selection."""
import math

import numpy as np

_erf = np.vectorize(math.erf)


def ucb(mu, sd, beta=2.0):
    return np.asarray(mu, float) + math.sqrt(beta) * np.asarray(sd, float)


def ei(mu, sd, best):
    mu = np.asarray(mu, float)
    sd = np.maximum(np.asarray(sd, float), 1e-12)
    z = (mu - best) / sd
    Phi = 0.5 * (1.0 + _erf(z / math.sqrt(2.0)))
    phi = np.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
    return (mu - best) * Phi + sd * phi


def select_batch(X_pool, scores, q, min_dist):
    """Greedy top-score pick skipping candidates within min_dist of chosen ones;
    falls back to plain top-score fill. Returns positions into X_pool."""
    X = np.asarray(X_pool, float)
    order = np.argsort(-np.asarray(scores, float), kind="stable")
    chosen = []
    for i in order:
        if len(chosen) >= q:
            break
        if not chosen or np.linalg.norm(X[chosen] - X[i], axis=1).min() >= min_dist:
            chosen.append(int(i))
    for i in order:
        if len(chosen) >= q:
            break
        if int(i) not in chosen:
            chosen.append(int(i))
    return np.array(chosen, dtype=int)
