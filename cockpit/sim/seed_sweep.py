"""Seed sweep: physics-informed starting designs at all three wavelengths."""
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mf.core import Design, BUDGET_MJ
from mf import pulses
from mf.sweep import batch

designs = []
for wl in (351, 527, 1053):
    E = BUDGET_MJ[wl] * 1000
    pulse_set = {
        "kid1.0": pulses.kidder(E, expo=1.0),
        "kid1.25": pulses.kidder(E, expo=1.25),
        "kid1.6": pulses.kidder(E, expo=1.6, tau_frac=1.04),
        "foot3%": pulses.foot_ramp(E, p_foot_frac=0.03, t_foot=6, t_ramp=4, t_flat=3),
    }
    for r_dt, abl, (pname, p) in itertools.product(
            (250, 400, 600, 900, 1300), (("Be", 20), ("Be", 50), ("Al", 10)), pulse_set.items()):
        d = Design(wl, r_dt, [abl], p, note=f"seed {pname}")
        designs.append((d, {"tag": f"seed_{pname}", "source": "seed_sweep", "pulse": pname}))

print(len(designs), "designs")
res = batch(designs, "coarse", texit_ns=40)
for wl in (351, 527, 1053):
    best = sorted([r for r, m in res if r.ok and r.design["wavelength_nm"] == wl],
                  key=lambda r: -r.score)[:5]
    print(f"\n=== {wl} nm top 5")
    for r in best:
        d = r.design
        print(f"  {r.score:.3f} g/cm2  R_DT={d['r_dt_um']} {d['layers']} {d['note']} "
              f"t_peak={r.t_peak_ns:.2f} rho_max={r.rho_max:.0f}")
