"""GP and bootstrap-ensemble surrogates with fit(X, y) and predict(X) -> (mu, sd)."""
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel

CHUNK = 5000      # predict in chunks above this many rows
MAX_TRAIN = 500   # subsample training data above this size


def _chunks(n):
    for s in range(0, n, CHUNK):
        yield slice(s, min(s + CHUNK, n))


class GPSurrogate:
    def __init__(self, seed=0):
        self.seed = seed
        self.gp = GaussianProcessRegressor(
            kernel=ConstantKernel(1.0) * Matern(length_scale=1.0, nu=2.5) + WhiteKernel(1e-2),
            normalize_y=True, n_restarts_optimizer=0, random_state=seed)

    def fit(self, X, y):
        X = np.asarray(X, float)
        y = np.asarray(y, float)
        if len(y) > MAX_TRAIN:
            idx = np.random.default_rng(self.seed).choice(len(y), MAX_TRAIN, replace=False)
            X, y = X[idx], y[idx]
        self.gp.fit(X, y)
        return self

    def predict(self, X):
        X = np.asarray(X, float)
        mu = np.empty(len(X))
        sd = np.empty(len(X))
        for s in _chunks(len(X)):
            mu[s], sd[s] = self.gp.predict(X[s], return_std=True)
        return mu, sd


class DiscrepancySurrogate:
    """Kennedy-O'Hagan style: y = a + rho*sim + delta(x), delta ~ GP. fit(X, y, sim)."""

    def __init__(self, seed=0):
        self.gp = GPSurrogate(seed=seed)
        self.a = 0.0
        self.rho = 0.0

    def fit(self, X, y, sim):
        y = np.asarray(y, float)
        sim = np.asarray(sim, float)
        A = np.column_stack([np.ones_like(sim), sim])
        (self.a, self.rho), *_ = np.linalg.lstsq(A, y, rcond=None)
        self.gp.fit(X, y - (self.a + self.rho * sim))
        return self

    def predict(self, X, sim):
        gmu, gsd = self.gp.predict(X)
        return self.a + self.rho * np.asarray(sim, float) + gmu, gsd


class EnsembleSurrogate:
    def __init__(self, n_models=10, seed=0):
        self.n_models = n_models
        self.seed = seed
        self.models = []

    def fit(self, X, y):
        X = np.asarray(X, float)
        y = np.asarray(y, float)
        rng = np.random.default_rng(self.seed)
        n = len(y)
        self.models = []
        for i in range(self.n_models):
            idx = rng.integers(0, n, n)
            cls = RandomForestRegressor if i % 2 == 0 else ExtraTreesRegressor
            m = cls(n_estimators=50, random_state=self.seed * 100 + i, n_jobs=1)
            self.models.append(m.fit(X[idx], y[idx]))
        return self

    def predict(self, X):
        X = np.asarray(X, float)
        mu = np.empty(len(X))
        sd = np.empty(len(X))
        for s in _chunks(len(X)):
            P = np.stack([m.predict(X[s]) for m in self.models])
            mu[s] = P.mean(0)
            sd[s] = P.std(0, ddof=1) + 1e-6
        return mu, sd
