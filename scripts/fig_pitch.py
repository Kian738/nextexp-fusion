"""Pitch figures: r-t implosion strata for the best design per wavelength + efficiency grid."""
import gzip, json, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs" / "figs"
best = {}
for f in (ROOT / "data" / "profiles").glob("*.json.gz"):
    wl = int(f.name.split("_")[1])
    p = json.loads(gzip.decompress(f.read_bytes()))
    v = max(p["rhoR_t"])
    if v > best.get(wl, (0,))[0]:
        best[wl] = (v, p, f.name)

fig, axes = plt.subplots(2, 3, figsize=(15, 7.5), gridspec_kw={"height_ratios": [3, 1.3]}, sharex="col")
for j, wl in enumerate(sorted(best)):
    v, p, name = best[wl]
    t, r, rho = np.array(p["t_ns"]), np.array(p["r_um"]), np.array(p["rho_gcc"])
    m = np.array(p["material_idx"])
    nc = r.shape[1] - 1 if r.shape[1] == rho.shape[1] + 1 else r.shape[1]
    ax = axes[0, j]
    cols = {0: "#1f77b4", 1: "#7f7f7f", 2: "#d62728", 3: "#2ca02c"}
    # boundaries between materials (cell edges where material index changes)
    edges = [0] + [i for i in range(1, len(m)) if m[i] != m[i - 1]] + [len(m)]
    for a, b in zip(edges[:-1], edges[1:]):
        lo = r[:, min(a, r.shape[1] - 1)]
        hi = r[:, min(b, r.shape[1] - 1)]
        ax.fill_between(t, lo, hi, color=cols.get(int(m[a]), "#999"), alpha=0.35, lw=0)
    for i in range(0, r.shape[1], max(1, r.shape[1] // 25)):
        ax.plot(t, r[:, i], color="k", lw=0.3, alpha=0.5)
    k = int(np.argmax(p["rhoR_t"]))
    ax.axvline(t[k], color="orange", ls="--", lw=1)
    ax.set_title(f"{wl} nm  ·  peak ρR {v:.3f} g/cm² (quick run)")
    ax.set_ylabel("radius (µm)"); ax.set_xlim(0, min(t[-1], t[k] * 1.25)); ax.set_ylim(0, 1.15 * r[0, -1])
    ax2 = axes[1, j]
    ax2.plot(t, p["rhoR_t"], color="orange", label="ρR(t)")
    ax2.set_ylabel("ρR (g/cm²)"); ax2.set_xlabel("time (ns)")
    ax3 = ax2.twinx(); ax3.plot(t, p["laser_TW"], color="purple", lw=1, label="laser"); ax3.set_ylabel("P (TW)")
axes[0, 0].legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c, alpha=0.35) for c in ("#1f77b4", "#7f7f7f", "#d62728")],
                  labels=["DT", "Al", "C"], loc="upper right")
fig.suptitle("Implosion r–t diagrams: best Al+C design per wavelength (stagnation marked)")
fig.tight_layout(); fig.savefig(FIG / "rt_winners.png", dpi=130)

eff = [json.loads(l) for l in open(ROOT / "runs" / "efficiency.jsonl")]
wls, Es = [351, 527, 1053], [1.0, 1.5, 2.0]
G = np.full((3, 3), np.nan)
for e in eff:
    G[wls.index(e["wl"]), Es.index(e["E_MJ"])] = e["best"]
fig, ax = plt.subplots(figsize=(6.5, 4.2))
for i, wl in enumerate(wls):
    ax.plot(Es, G[i], "o-", label=f"{wl} nm", lw=2)
    for E, g in zip(Es, G[i]):
        ax.annotate(f"{g:.2f}", (E, g), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8)
ax.set_xlabel("laser energy (MJ)"); ax.set_ylabel("best ρR (g/cm²)"); ax.set_xticks(Es)
ax.set_title("Shorter wavelength wins at every energy\n(330 TW cap + 15 ns window bind: more energy ≠ more ρR)", fontsize=10)
ax.legend(); ax.grid(alpha=0.3); fig.tight_layout(); fig.savefig(FIG / "efficiency_frontier.png", dpi=130)
print("ok", {k: (round(v[0], 3), v[2]) for k, v in best.items()})
