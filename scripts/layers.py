"""Layer-recipe exploration: warm-start each new recipe from the best 2-layer design, adding thin extra layers.
python scripts/layers.py --wl 351 --recipes Al+C+Be,C+Al+C [--picket] [--evals 96] [--n-jobs 2]
"""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C, param  # noqa: E402

THIN = 0.15  # x of a new thin layer (~4 um on the 2-200 um log scale)


def best(wl, recipe):
    b = (0, None)
    for f in C.OUT.glob("*.jsonl"):
        for l in open(f):
            r = json.loads(l)
            if r.get("wl") == wl and r.get("recipe") == recipe and (r.get("rhoR") or 0) > b[0]:
                b = (r["rhoR"], r["x"])
    return b


def transfer(x, src, dst):
    ms, md = param.RECIPES[param._base(src)], param.RECIPES[param._base(dst)]
    th = dict(zip(ms, x[1:1 + len(ms)]))
    used, new = set(), []
    for m in md:
        new.append(th[m] if m in th and m not in used else THIN)
        used.add(m)
    return [x[0]] + new + list(x[1 + len(ms):])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wl", type=int, required=True)
    ap.add_argument("--recipes", required=True)
    ap.add_argument("--picket", action="store_true")
    ap.add_argument("--evals", type=int, default=96)
    ap.add_argument("--sigma", type=float, default=0.06)
    ap.add_argument("--popsize", type=int, default=8)
    ap.add_argument("--n-jobs", type=int, default=2)
    a = ap.parse_args()
    src = ("p" if a.picket else "") + "Al+C"
    r0, x0 = best(a.wl, src)
    print("source", src, r0, flush=True)
    for rec in a.recipes.split(","):
        rec = ("p" if a.picket else "") + rec
        xs = transfer(x0, src, rec)
        log = C.Log(C.OUT / f"layers_{a.wl}_{rec.replace('+', '')}_{time.strftime('%m%d_%H%M%S')}.jsonl")
        r_x = C.evaluate([xs], a.wl, rec, 1)
        log.write(a.wl, rec, [xs], r_x, 0, "transfer")
        camp = C.Campaign(a.wl, rec, a.popsize, 3, a.n_jobs, xs, log)
        camp.cma.sigma = a.sigma
        camp.best, camp.best_x = r_x[0][0], xs
        while camp.n < a.evals:
            camp.run(a.popsize)
        print(f"[{a.wl}] {rec}: transfer {r_x[0][0]:.4f} -> best {camp.best:.4f}", flush=True)
