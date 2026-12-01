"""Map x in [0,1]^d to a valid Design (radius, layer thicknesses, foot + power-law-ramp pulse)."""
import numpy as np

from . import rules

RECIPES = {"Be": ["Be"], "Al": ["Al"], "C": ["C"], "Al+C": ["Al", "C"], "C+Al": ["C", "Al"],
           "Al+C+Be": ["Al", "C", "Be"], "Al+Be+C": ["Al", "Be", "C"], "C+Al+C": ["C", "Al", "C"], "Be+Al+C": ["Be", "Al", "C"],
           "Al+C+Al": ["Al", "C", "Al"], "W+Be": ["W", "Be"], "Be+W+Be": ["Be", "W", "Be"]}  # W: 30 groups -> Be only
N_PULSE = 5  # P_f, t_f, alpha, P_peak, t_end
N_PICKET = 3  # picket power, picket width, pause after picket ("p" recipes: adiabat shaping, Skupsky/LLE style)


def _base(recipe):
    return recipe[1:] if recipe[:1] in "fp" else recipe


def dim(recipe):
    n = 1 + len(RECIPES[_base(recipe)])
    if recipe.startswith("f"):
        return n + FREE_K + 1
    return n + N_PULSE + (N_PICKET if recipe.startswith("p") else 0)


def _lg(u, lo, hi):
    return float(np.exp(np.log(lo) + u * (np.log(hi) - np.log(lo))))


def _lin(u, lo, hi):
    return float(lo + u * (hi - lo))


def pulse_from(u, wavelength_nm, n_knots=32, picket=None):
    pf, tf, al, pk, te = u
    pre_t, pre_P, s = [], [], 0.0
    if picket is not None:  # 0 -> P_p for w ns -> 0, pause g ns, then the foot+ramp pulse shifted by s
        P_p, w, g = _lg(picket[0], 5, 330), _lin(picket[1], 0.1, 1.0), _lin(picket[2], 0.1, 3.0)
        pre_t, pre_P, s = [0.0, 0.1, 0.1 + w, 0.2 + w], [0.0, P_p, P_p, 0.0], 0.2 + w + g
    t_max = 14.8 - s
    P_f = _lg(pf, 1, 60)
    t_f = _lin(tf, 1, min(12, t_max - 0.6))
    alpha = _lin(al, 0.5, 4)
    P_pk = _lin(pk, 50, 330)
    t_end = _lin(te, t_f + 0.5, t_max)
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
    if pre_t:
        ts, P = np.concatenate([pre_t, ts + s]), np.concatenate([pre_P, P])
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
    if recipe.startswith("f"):
        d = _free_design(x, wavelength_nm, recipe)
        return d if rules.validate(d)["ok"] else None
    mats = RECIPES[_base(recipe)]
    n = len(mats)
    pk = x[1 + n + N_PULSE:1 + n + N_PULSE + N_PICKET] if recipe.startswith("p") else None
    d = {"wavelength_nm": wavelength_nm, "dt_radius_um": _lg(x[0], 300, 3000),
         "layers": [{"material": m, "thickness_um": _lg(x[1 + i], 2, 200)} for i, m in enumerate(mats)],
         "pulse": pulse_from(x[1 + n:1 + n + N_PULSE], wavelength_nm, picket=pk)}
    return d if rules.validate(d)["ok"] else None


# ---------------------------------------------------------------- free-form pulse ("f" recipes, e.g. "fAl+C")
# x = [R_DT, thicknesses..., u_1..u_K (log power per knot, u<0.03 -> pause at 0 TW), t_end]
# Knots crowd toward t_end (quadratic time warp); energy is fitted to budget with the 330 TW cap.
FREE_K = 12
for _r in list(RECIPES):
    RECIPES["f" + _r] = RECIPES["p" + _r] = RECIPES[_r]
P_LO = 0.3


def _free_times(t_end):
    s = np.linspace(0, 1, FREE_K)
    return 0.1 + (t_end - 0.1) * (1 - (1 - s) ** 2)


def free_pulse(u, t_end, wavelength_nm):
    tk = _free_times(t_end)
    Pk = np.where(np.asarray(u) < 0.03, 0.0, np.exp(np.log(P_LO) + np.asarray(u) * (np.log(rules.P_MAX_TW) - np.log(P_LO))))
    ts = np.concatenate([[0.0], tk, [t_end + 0.15]])
    P = np.concatenate([[0.0], Pk, [0.0]])
    B, cap = rules.WAVELENGTHS[wavelength_nm], rules.P_MAX_TW * 0.9995
    for _ in range(40):
        E = rules.pulse_energy_MJ(ts, P)
        if E <= 0:
            break
        P = np.minimum(P * B / E, cap)
        if abs(rules.pulse_energy_MJ(ts, P) - B) < 0.002 * B:
            break
    return {"t_ns": [round(float(x), 5) for x in ts], "P_TW": [float(x) for x in P]}


def _free_design(x, wavelength_nm, recipe):
    mats = RECIPES[recipe]
    n = len(mats)
    t_end = _lin(x[-1], 6.0, 14.85)
    return {"wavelength_nm": wavelength_nm, "dt_radius_um": _lg(x[0], 300, 3000),
            "layers": [{"material": m, "thickness_um": _lg(x[1 + i], 0.5, 200)} for i, m in enumerate(mats)],
            "pulse": free_pulse(x[1 + n:1 + n + FREE_K], t_end, wavelength_nm)}


def free_x_from(design, recipe):
    """Inverse map (approx.): a design with any pulse -> x for an 'f' recipe (warm start)."""
    t, P = np.array(design["pulse"]["t_ns"]), np.array(design["pulse"]["P_TW"])
    nz = np.nonzero(P > 1e-6)[0]
    t_end = float(np.clip(t[nz[-1]], 6.0, 14.85))
    Pk = np.interp(_free_times(t_end), t, P)
    u = np.clip((np.log(np.maximum(Pk, P_LO)) - np.log(P_LO)) / (np.log(rules.P_MAX_TW) - np.log(P_LO)), 0.04, 1)
    inv_lg = lambda v, lo, hi: (np.log(v) - np.log(lo)) / (np.log(hi) - np.log(lo))  # noqa: E731
    th = [inv_lg(L["thickness_um"], 0.5, 200) for L in design["layers"]]
    return np.clip(np.concatenate([[inv_lg(design["dt_radius_um"], 300, 3000)], th, u, [(t_end - 6.0) / 8.85]]), 0, 1)
