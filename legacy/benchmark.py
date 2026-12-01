"""CLI: python -m nextexp.benchmark --data data/<name> --seeds 10
Writes results/<name>.csv and results/<name>.png."""
import argparse
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import loop  # noqa: E402

ARMS = [("random", False), ("gp_ucb", False), ("ens_ucb", False), ("llm+gp", False),
        ("gp_ucb", True)]
MF_ARMS = [("mf_gp", False), ("mf_gp", True)]  # only when oracle has y_sim


def _ci(a):
    k = a.shape[0]
    sd = a.std(0, ddof=1) if k > 1 else np.zeros(a.shape[1])
    return a.mean(0), 1.96 * sd / np.sqrt(k)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--out", default="results")
    ap.add_argument("--q", type=int, default=loop.Q)
    ap.add_argument("--rounds", type=int, default=loop.N_ROUNDS)
    ap.add_argument("--n_init", type=int, default=loop.N_INIT)
    args = ap.parse_args(argv)

    data = Path(args.data)
    oracle = pd.read_csv(data / "oracle.csv")
    meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
    name = meta.get("name", data.name)
    opt, lo = float(oracle["y"].max()), float(oracle["y"].min())
    n_exp = args.n_init + args.q * np.arange(args.rounds + 1)
    arms = ARMS + (MF_ARMS if "y_sim" in oracle.columns else [])

    results, rows = {}, []
    for strat, shuffled in arms:
        label = strat + ("_shuffled" if shuffled else "")
        runs = []
        for _ in [0]:
            try:
                from joblib import Parallel, delayed  # seeds in parallel across all cores
                runs = Parallel(n_jobs=-1)(delayed(loop.run)(
                    oracle, meta, strat, n_init=args.n_init, q=args.q, n_rounds=args.rounds,
                    seed=s, shuffle=shuffled) for s in range(args.seeds))
            except ImportError as e:
                print(f"skip {label}: {e}")
                break
        if not runs:
            continue
        B = np.array(runs)
        R = (opt - B) / (opt - lo) if opt > lo else np.zeros_like(B)
        for s, (b, r) in enumerate(zip(B, R)):
            for t, (bb, rr) in enumerate(zip(b, r)):
                rows.append({"strategy": label, "seed": s, "n_experiments": int(n_exp[t]),
                             "best": bb, "regret": rr})
        results[label] = (B, R)

    os.makedirs(args.out, exist_ok=True)
    csv_path = os.path.join(args.out, f"{name}.csv")
    png_path = os.path.join(args.out, f"{name}.png")
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for label, (B, R) in results.items():
        m, ci = _ci(B)
        axes[0].plot(n_exp, m, label=label)
        axes[0].fill_between(n_exp, m - ci, m + ci, alpha=0.15)
        m, ci = _ci(R)
        axes[1].plot(n_exp, m, label=label)
        axes[1].fill_between(n_exp, m - ci, m + ci, alpha=0.15)
    axes[0].set(title="Best-so-far (true y), mean ±95% CI", xlabel="experiments", ylabel="y")
    axes[1].set(title="Normalised regret (lower is better)", xlabel="experiments",
                ylabel="regret")
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(png_path, dpi=120)
    plt.close(fig)
    print(f"wrote {csv_path}\nwrote {png_path}")


if __name__ == "__main__":
    main()
