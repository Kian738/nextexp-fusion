import sys, pandas as pd, numpy as np
from scipy import stats
for f in sys.argv[1:]:
    d = pd.read_csv(f); print("\n==", f)
    for n in sorted(d.n_experiments.unique())[2::3] + [d.n_experiments.max()]:
        s = d[d.n_experiments == n].groupby("strategy").regret
        row = {k: f"{v.mean():.3f}±{stats.t.ppf(.975, len(v)-1)*v.std(ddof=1)/np.sqrt(len(v)):.3f}" for k, v in s}
        print(n, row)
    last = d[d.n_experiments == d.n_experiments.max()].pivot(index="seed", columns="strategy", values="regret")
    for a in [c for c in last.columns if c != "random"]:
        p = stats.wilcoxon(last[a], last["random"]).pvalue if (last[a]-last["random"]).abs().sum() > 0 else 1
        print(f"  {a} vs random final regret: diff {np.mean(last[a]-last['random']):+.3f}, Wilcoxon p={p:.3g}")
