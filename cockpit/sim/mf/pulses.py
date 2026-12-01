"""Pulse-shape families. Every builder returns a [(t_ns, P_TW)] table that
starts/ends at 0, has spacing >= 0.1 ns, sits in 0-15 ns, and is scaled to the
energy budget while never exceeding 330 TW (excess energy is redistributed)."""
from __future__ import annotations

import numpy as np

from .core import PMAX_TW, T_WINDOW_NS, MIN_DT_NS


def _finalize(t, P, energy_kj, n_max=95):
    t = np.asarray(t, float)
    P = np.clip(np.asarray(P, float), 0, None)
    # resample onto a grid with spacing >= MIN_DT_NS and <= n_max points
    t0, t1 = t[0], t[-1]
    n = int(min(n_max, max(5, (t1 - t0) / MIN_DT_NS)))
    tg = np.linspace(t0, t1, n)
    if n > 2 and (tg[1] - tg[0]) < MIN_DT_NS:
        n = int((t1 - t0) / MIN_DT_NS)
        tg = np.linspace(t0, t1, n)
    Pg = np.interp(tg, t, P)
    Pg[0] = 0.0
    Pg[-1] = 0.0
    # energy scaling with hard power cap: iterate (clipping moves energy around)
    for _ in range(60):
        e = np.trapezoid(Pg, tg)
        if e <= 0:
            break
        f = energy_kj / e
        Pn = np.minimum(Pg * f, PMAX_TW)
        if abs(np.trapezoid(Pn, tg) - energy_kj) < 1e-6 * energy_kj:
            Pg = Pn
            break
        if np.allclose(Pn, Pg * f):
            Pg = Pn
            break
        Pg = Pn
        if np.all((Pg >= PMAX_TW - 1e-9) | (Pg == 0) | (np.arange(len(Pg)) == 0) |
                  (np.arange(len(Pg)) == len(Pg) - 1)):
            break  # saturated everywhere: cannot fit budget
    return [(round(float(a), 4), round(float(b), 4)) for a, b in zip(tg, Pg)]


def feasible(pulse, energy_kj, tol=1e-3):
    t = np.array([p[0] for p in pulse]); P = np.array([p[1] for p in pulse])
    return abs(np.trapezoid(P, t) - energy_kj) / energy_kj < tol


def kidder(energy_kj, t_end=15.0, tau_frac=1.08, expo=1.25, p_foot=1.0,
           picket_t=0.0, picket_p=0.0, picket_w=0.5, t_start=0.1):
    """Kidder-style isentropic ramp: P ~ (1 - t/tau)^(-expo), tau slightly
    beyond the end of the pulse, plus an optional leading picket."""
    tau = t_end * tau_frac
    t = np.linspace(t_start, t_end - 0.1, 400)
    P = p_foot * (1 - t / tau) ** (-expo)
    if picket_p > 0:
        P = P + picket_p * np.exp(-0.5 * ((t - max(picket_t, t_start + picket_w)) / (picket_w / 2.355)) ** 2)
    t = np.concatenate([[0.0], t, [t_end]])
    P = np.concatenate([[0.0], P, [0.0]])
    return _finalize(t, P, energy_kj)


def foot_ramp(energy_kj, t_foot=6.0, p_foot_frac=0.03, t_ramp=3.0, t_flat=2.0,
              t_start=0.1, picket_p_frac=0.0, picket_w=0.4):
    """Classic direct-drive: (picket) + low foot + ramp + flat main pulse."""
    pts = [(0.0, 0.0), (t_start, 0.0)]
    t = t_start
    if picket_p_frac > 0:
        pts += [(t + 0.1, picket_p_frac), (t + 0.1 + picket_w, picket_p_frac),
                (t + 0.2 + picket_w, p_foot_frac)]
        t = t + 0.2 + picket_w
    else:
        pts += [(t + 0.2, p_foot_frac)]
        t = t + 0.2
    pts += [(t + t_foot, p_foot_frac), (t + t_foot + t_ramp, 1.0),
            (t + t_foot + t_ramp + t_flat, 1.0), (t + t_foot + t_ramp + t_flat + 0.2, 0.0)]
    tt = np.array([p[0] for p in pts]); PP = np.array([p[1] for p in pts])
    if tt[-1] > T_WINDOW_NS:
        tt = tt * (T_WINDOW_NS / tt[-1])
    PP = PP * PMAX_TW
    return _finalize(tt, PP, energy_kj)


def from_knots(energy_kj, knots_t, knots_p, t_end):
    """Free-form shape: monotone knot times (ns), relative powers (>=0)."""
    t = np.concatenate([[0.0], np.asarray(knots_t), [t_end]])
    P = np.concatenate([[0.0], np.asarray(knots_p), [0.0]])
    order = np.argsort(t)
    return _finalize(t[order], P[order], energy_kj)
