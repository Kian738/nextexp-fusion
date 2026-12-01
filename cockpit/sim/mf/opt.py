"""CMA-ES optimiser over (sphere size, ablator, free-form pulse) for each wavelength.

Search vector x in [0,1]^D:
  0 r_dt   150..2000 um (log)
  1 abl    5..150 um (log), material fixed per run (Be by default)
  2 t_end  6..15 ns
  3.. K knot powers, log10 relative 10^-2.5..1 at times t_end*(k/K)^0.6
Energy is normalised to the budget, power clipped at 330 TW (pulses._finalize).
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import cma
import numpy as np

from .core import Design, BUDGET_MJ, RUNS_DIR, check
from . import pulses
from .sweep import batch

K = 8
D = 3 + K
ILAMBDA2_CAP = 1e15  # W um^2 / cm^2, physics plausibility guard (physicist knob)


def decode(x, wl, material="Be"):
    x = np.clip(np.asarray(x, float), 0, 1)
    r_dt = 150 * (2000 / 150) ** x[0]
    abl = 5 * (150 / 5) ** x[1]
    t_end = 6 + 9 * x[2]
    kt = [max(0.2, t_end * ((k + 1) / K) ** 0.6) - 0.05 for k in range(K)]
    kt[-1] = t_end - 0.15
    kp = 10 ** (-2.5 + 3.5 * x[3:3 + K])
    E = BUDGET_MJ[wl] * 1000
    p = pulses.from_knots(E, [0.1] + kt, [0.0] + list(kp), t_end)
    return Design(wl, round(float(r_dt), 2), [(material, round(float(abl), 3))], p, note="cma")


def encode_guess(r_dt, abl, t_end, rel_powers):
    x = np.zeros(D)
    x[0] = math.log(r_dt / 150) / math.log(2000 / 150)
    x[1] = math.log(abl / 5) / math.log(150 / 5)
    x[2] = (t_end - 6) / 9
    rp = np.clip(np.asarray(rel_powers, float), 10 ** -2.5, 10)
    x[3:] = (np.log10(rp) + 2.5) / 3.5
    return np.clip(x, 0, 1)


def il2(d: Design):
    r0 = d.r0_um * 1e-4
    pmax = max(P for _, P in d.pulse)
    return pmax * 1e12 / (4 * math.pi * r0 ** 2) * (d.wavelength_nm / 1000) ** 2


def penalty(d: Design):
    v = il2(d)
    return 0.0 if v <= ILAMBDA2_CAP else 0.2 * math.log(v / ILAMBDA2_CAP) + 0.05


def main(gens=200, popsize=10, wls=(351, 527, 1053), sigma0=0.2):
    # start from the best seed (R~900, Be 20, foot+ramp) shape
    foot = [0.03] * 4 + [0.15, 0.5, 1.0, 1.0]
    x0 = encode_guess(900, 20, 13.5, foot)
    es = {wl: cma.CMAEvolutionStrategy(x0, sigma0, {"bounds": [0, 1], "popsize": popsize,
                                                     "seed": wl, "verbose": -9})
          for wl in wls}
    best = {wl: (-1, None) for wl in wls}
    out = RUNS_DIR / "opt"
    out.mkdir(parents=True, exist_ok=True)
    for g in range(gens):
        jobs, idx = [], []
        asked = {wl: es[wl].ask() for wl in wls}
        for wl in wls:
            for i, x in enumerate(asked[wl]):
                d = decode(x, wl)
                jobs.append((d, {"tag": f"cma{wl}_g{g}", "source": "cma", "gen": g,
                                 "x": list(map(float, x))}))
                idx.append((wl, i))
        t0 = time.time()
        res = batch(jobs, "coarse", verbose=False, texit_ns=40)
        fit = {wl: [0.0] * popsize for wl in wls}
        lookup = {json.dumps(m["x"]): (r, m) for r, m in res}
        for (wl, i), (d, meta) in zip(idx, jobs):
            r, _ = lookup.get(json.dumps(meta["x"]), (None, None))
            score = r.score if (r is not None and r.ok) else 0.0
            f = -(score - penalty(d))
            fit[wl][i] = f
            if r is not None and r.ok and penalty(d) == 0 and score > best[wl][0]:
                best[wl] = (score, r)
                (out / f"best_{wl}.json").write_text(json.dumps(
                    {"score": score, "design": r.design, "t_peak_ns": r.t_peak_ns,
                     "rho_max": r.rho_max, "il2": il2(d), "gen": g}, indent=1))
        for wl in wls:
            es[wl].tell(asked[wl], fit[wl])
        line = " | ".join(f"{wl}: best {best[wl][0]:.3f} gen-max {-min(fit[wl]):.3f}" for wl in wls)
        print(f"gen {g:3d} ({time.time()-t0:.0f}s) {line}", flush=True)
        with open(out / "progress.jsonl", "a") as f:
            f.write(json.dumps({"gen": g, "t": time.time(),
                                **{str(wl): best[wl][0] for wl in wls},
                                **{f"{wl}_genmax": -min(fit[wl]) for wl in wls}}) + "\n")


if __name__ == "__main__":
    main(gens=int(sys.argv[1]) if len(sys.argv) > 1 else 200)
