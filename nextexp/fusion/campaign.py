"""CMA-ES campaigns over param.to_design, objective rhoR_gcm2.
CLI: python -m nextexp.fusion.campaign --wl 351 --recipe Be --evals 300  [--portfolio | --random]
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

from . import param, runner

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs" / "campaigns"
RUN_KW = dict(dt_bout_ns=0.2)  # fast zoning (default n_dt=120), finer output spacing so the peak is not missed


class CMA:
    """Standard (mu/mu_w, lambda)-CMA-ES with rank-mu + rank-one updates, box handled by clipping."""

    def __init__(self, x0, sigma=0.25, lam=12, seed=0):
        n = self.n = len(x0)
        self.rng = np.random.default_rng(seed)
        self.m, self.sigma, self.lam = np.array(x0, float), sigma, lam
        mu = self.mu = lam // 2
        w = np.log(mu + 0.5) - np.log(np.arange(1, mu + 1))
        self.w = w / w.sum()
        self.mueff = 1 / (self.w ** 2).sum()
        self.cc = (4 + self.mueff / n) / (n + 4 + 2 * self.mueff / n)
        self.cs = (self.mueff + 2) / (n + self.mueff + 5)
        self.c1 = 2 / ((n + 1.3) ** 2 + self.mueff)
        self.cmu = min(1 - self.c1, 2 * (self.mueff - 2 + 1 / self.mueff) / ((n + 2) ** 2 + self.mueff))
        self.damps = 1 + 2 * max(0, np.sqrt((self.mueff - 1) / (n + 1)) - 1) + self.cs
        self.chiN = np.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n ** 2))
        self.pc, self.ps = np.zeros(n), np.zeros(n)
        self.C, self.B, self.D = np.eye(n), np.eye(n), np.ones(n)
        self.gen = 0

    def ask(self):
        z = self.rng.standard_normal((self.lam, self.n))
        return np.clip(self.m + self.sigma * (z * self.D) @ self.B.T, 0, 1)

    def tell(self, X, f):  # minimise f
        idx = np.argsort(f)[: self.mu]
        y = (X[idx] - self.m) / self.sigma  # repaired (clipped) points
        yw = self.w @ y
        self.m = self.m + self.sigma * yw
        inv_half = self.B @ np.diag(1 / self.D) @ self.B.T
        self.ps = (1 - self.cs) * self.ps + np.sqrt(self.cs * (2 - self.cs) * self.mueff) * (inv_half @ yw)
        self.gen += 1
        hs = np.linalg.norm(self.ps) / np.sqrt(1 - (1 - self.cs) ** (2 * self.gen)) / self.chiN < 1.4 + 2 / (self.n + 1)
        self.pc = (1 - self.cc) * self.pc + hs * np.sqrt(self.cc * (2 - self.cc) * self.mueff) * yw
        self.C = ((1 - self.c1 - self.cmu) * self.C
                  + self.c1 * (np.outer(self.pc, self.pc) + (1 - hs) * self.cc * (2 - self.cc) * self.C)
                  + self.cmu * (y.T * self.w) @ y)
        self.sigma = float(np.clip(self.sigma * np.exp((self.cs / self.damps) * (np.linalg.norm(self.ps) / self.chiN - 1)), 1e-3, 0.6))
        ev, self.B = np.linalg.eigh((self.C + self.C.T) / 2)
        self.D = np.sqrt(np.maximum(ev, 1e-14))


def evaluate(X, wl, recipe, n_jobs):
    ds = [param.to_design(x, wl, recipe) for x in X]
    ok = [i for i, d in enumerate(ds) if d is not None]
    res = runner.run_many([ds[i] for i in ok], n_jobs=n_jobs, **RUN_KW) if ok else []
    out = [(0.0, "invalid", None)] * len(X)
    for i, r in zip(ok, res):
        out[i] = (float(r.get("rhoR_gcm2", 0.0)) if r.get("status") == "done" else 0.0, r.get("status", "failed"), ds[i])
    return out


class Log:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.n, self.best = 0, 0.0

    def write(self, wl, recipe, X, res, gen, tag):
        with open(self.path, "a") as f:
            for x, (r, st, d) in zip(X, res):
                self.n += 1
                f.write(json.dumps(dict(n=self.n, wl=wl, recipe=recipe, tag=tag, gen=gen, x=[round(float(v), 5) for v in x], rhoR=r,
                                        status=st, parent_best=self.best, design=d)) + "\n")
                self.best = max(self.best, r)


class Campaign:
    def __init__(self, wl, recipe, popsize=12, seed=0, n_jobs=6, warm_start=None, log=None):
        self.wl, self.recipe, self.n_jobs, self.log = wl, recipe, n_jobs, log
        x0 = np.array(warm_start, float) if warm_start is not None else np.full(param.dim(recipe), 0.5)
        self.cma = CMA(x0, lam=popsize, seed=seed)
        self.best, self.best_x, self.n = 0.0, x0, 0

    def run(self, n_evals):
        end = self.n + n_evals
        while self.n < end:
            X = self.cma.ask()
            res = evaluate(X, self.wl, self.recipe, self.n_jobs)
            f = np.array([-r[0] for r in res])
            self.cma.tell(X, f)
            self.n += len(X)
            if self.log:
                self.log.write(self.wl, self.recipe, X, res, self.cma.gen, "cma")
            i = int(np.argmin(f))
            if -f[i] > self.best:
                self.best, self.best_x = float(-f[i]), X[i].copy()
        return self.best


def _id(wl, recipe, mode):
    return f"{mode}_{wl}_{recipe.replace('+', '')}_{time.strftime('%m%d_%H%M%S')}"


def run_campaign(wavelength_nm, recipe, budget_evals, popsize=12, seed=0, n_jobs=6, warm_start=None, out=None):
    log = Log(out or OUT / f"{_id(wavelength_nm, recipe, 'cma')}.jsonl")
    c = Campaign(wavelength_nm, recipe, popsize, seed, n_jobs, warm_start, log)
    c.run(budget_evals)
    return c.best, c.best_x, log.path


def random_baseline(wavelength_nm, recipe, budget_evals, seed=0, n_jobs=6, out=None, batch=12):
    log = Log(out or OUT / f"{_id(wavelength_nm, recipe, 'rand')}.jsonl")
    rng = np.random.default_rng(seed)
    done = 0
    while done < budget_evals:
        X = rng.random((min(batch, budget_evals - done), param.dim(recipe)))
        log.write(wavelength_nm, recipe, X, evaluate(X, wavelength_nm, recipe, n_jobs), 0, "rand")
        done += len(X)
    return log.best, log.path


def portfolio(wavelength_nm, budget_evals, popsize=12, seed=0, n_jobs=6, out=None):
    """Successive halving: each of the 5 recipes gets ~B/10, the best 2 split the remainder (resuming their CMA state)."""
    log = Log(out or OUT / f"portfolio_{wavelength_nm}_{time.strftime('%m%d_%H%M%S')}.jsonl")
    cs = {r: Campaign(wavelength_nm, r, popsize, seed, n_jobs, None, log) for r in param.RECIPES}
    b1 = -(-(budget_evals // 10) // popsize) * popsize
    for r, c in cs.items():
        c.run(b1)
        print(f"[{wavelength_nm}] stage1 {r}: {c.best:.4f}", flush=True)
    keep = sorted(cs, key=lambda r: -cs[r].best)[:2]
    b2 = max(popsize, (budget_evals - b1 * len(cs)) // 2)
    for r in keep:
        cs[r].run(b2)
        print(f"[{wavelength_nm}] stage2 {r}: {cs[r].best:.4f}", flush=True)
    r = max(keep, key=lambda r: cs[r].best)
    return r, cs[r].best, log.path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wl", type=int, default=351)
    ap.add_argument("--recipe", default="Be", choices=list(param.RECIPES))
    ap.add_argument("--evals", type=int, default=300)
    ap.add_argument("--popsize", type=int, default=12)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n-jobs", type=int, default=6)
    ap.add_argument("--portfolio", action="store_true")
    ap.add_argument("--random", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    if a.portfolio:
        print(portfolio(a.wl, a.evals, a.popsize, a.seed, a.n_jobs))
    elif a.random:
        print(random_baseline(a.wl, a.recipe, a.evals, a.seed, a.n_jobs))
    else:
        b, x, p = run_campaign(a.wl, a.recipe, a.evals, a.popsize, a.seed, a.n_jobs)
        print("best", b, p)
    print(f"elapsed {time.time() - t0:.0f}s")
