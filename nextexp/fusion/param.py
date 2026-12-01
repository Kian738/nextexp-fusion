"""Map x in [0,1]^d to a valid Design (radius, layer thicknesses, foot + power-law-ramp pulse)."""
import numpy as np

from . import rules

RECIPES = {"Be": ["Be"], "Al": ["Al"], "C": ["C"], "Al+C": ["Al", "C"], "C+Al": ["C", "Al"]}
N_PULSE = 5  # P_f, t_f, alpha, P_peak, t_end


def dim(recipe):
    return 1 + len(RECIPES[recipe]) + N_PULSE


def _lg(u, lo, hi):
    return float(np.exp(np.log(lo) + u * (np.log(hi) - np.log(lo))))


def _lin(u, lo, hi):
    return float(lo + u * (hi - lo))


def pulse_from(u, wavelength_nm, n_knots=32):
    pf, tf, al, pk, te = u
    P_f = _lg(pf, 1, 60)
    t_f = _lin(tf, 1, 12)
    alpha = _lin(al, 0.5, 4)
    P_pk = _lin(pk, 50, 330)
    t_end = _lin(te, t_f + 0.5, 14.8)
    t_c = t_end + 0.3
    S = t_end - t_f
    # ramp knots log-spaced in distance to t_end (dense near the end), spacing >= 0.1 ns
    ts = [0.0, 0.1, t_f]
    for v in np.geomspace(0.1, S, n_knots - 4)[::-1][:-1]:
        t = t_end - v
        if t - ts[-1] >= 0.1 + 1e-6 and t_end - t >= 0.1 + 1e-6:
            ts.append(float(t))
    ts += [t_end, t_end + 0.2]
    ts = np.array(ts)
    P = np.zeros_like(ts)
    P[1] = P_f
    mid = ts[2:-1]
    P[2:-1] = np.minimum(P_pk, P_f * ((t_c - t_f) / (t_c - mid)) ** alpha)
    P[-1] = 0.0
    B = rules.WAVELENGTHS[wavelength_nm]
    cap = rules.P_MAX_TW * 0.9995
    for _ in range(40):  # rescale to budget; clip at the power cap and redistribute
        P = np.minimum(P * B / rules.pulse_energy_MJ(ts, P), cap)
        if abs(rules.pulse_energy_MJ(ts, P) - B) < 0.002 * B:
            break
    return {"t_ns": [round(float(x), 5) for x in ts], "P_TW": [float(x) for x in P]}


def to_design(x, wavelength_nm, recipe):
    """-> valid design dict, or None."""
    x = np.clip(np.asarray(x, float), 0.0, 1.0)
    mats = RECIPES[recipe]
    n = len(mats)
    d = {"wavelength_nm": wavelength_nm, "dt_radius_um": _lg(x[0], 300, 3000),
         "layers": [{"material": m, "thickness_um": _lg(x[1 + i], 2, 200)} for i, m in enumerate(mats)],
         "pulse": pulse_from(x[1 + n:1 + n + N_PULSE], wavelength_nm)}
    return d if rules.validate(d)["ok"] else None
