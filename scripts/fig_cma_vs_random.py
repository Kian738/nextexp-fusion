"""Pitch figure: best-so-far rhoR vs number of MULTI runs, CMA-ES vs random search at 351 nm."""
import glob, json, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig, ax = plt.subplots(figsize=(7, 4))
for f in glob.glob("runs/campaigns/*351*.jsonl"):
    name = os.path.basename(f)
    if name.startswith("polish"):
        continue
    best, c = 0, []
    for line in open(f):
        best = max(best, json.loads(line)["rhoR"] or 0)
        c.append(best)
    rand = name.startswith("rand")
    ax.plot(c, color="grey" if rand else "#1f77b4", lw=2.2 if rand else 1.4,
            label="random search" if rand else "CMA-ES (physics parametrisation)")
h, l = ax.get_legend_handles_labels()
d = dict(zip(l, h))
ax.legend(d.values(), d.keys())
ax.set_xlabel("MULTI runs")
ax.set_ylabel("best ρR so far (g/cm²)")
ax.set_title("351 nm, 1 MJ: CMA-ES vs random search")
fig.tight_layout()
os.makedirs("docs/figs", exist_ok=True)
fig.savefig("docs/figs/cma_vs_random_351.png", dpi=130)
