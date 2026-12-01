"""Parse MULTI-IFE fort.10 and compute the challenge objective + downsampled profiles."""
import re

import numpy as np

_FIX = re.compile(r"(\d)([+-]\d{3})\s*$")


def _floats(lines):
    try:
        return np.array(lines, dtype=float)
    except ValueError:
        return np.array([float(_FIX.sub(r"\1E\2", s)) for s in lines])


def parse_fort10(path):
    """-> list of records, each {label: ndarray}; scalars have length 1. Labels of repeated vectors are unique per section."""
    with open(path, "r", errors="replace") as f:
        L = f.read().split("\n")
    if L and not L[-1].strip():
        L.pop()
    pos = 0
    n1 = int(L[pos]); pos += 1                   # section 1 (grid): labels, indices, values
    pos += 2 * n1 + n1
    n2 = int(L[pos]); pos += 1                   # section 2 (time record)
    labels = [s.strip() for s in L[pos:pos + n2]]; pos += 2 * n2
    spans, i = [], 0
    while i < n2:
        j = i
        while j < n2 and labels[j] == labels[i]:
            j += 1
        spans.append((labels[i], i, j)); i = j
    body = L[pos:]
    nrec = len(body) // n2
    vals = _floats(body[:nrec * n2]).reshape(nrec, n2)
    return [{k: v[a:b] for k, a, b in spans} for v in vals]


def objective(rec, n_dt):
    """rhoR_avg max over DT interfaces with M(R)>=50% of DT mass. -> (rhoR, R_cm)"""
    x, d = rec["X"], rec["R"]  # R = mass density (g/cc), X = interface radii (cm)
    m = np.cumsum(d[:n_dt] * 4 * np.pi / 3 * (x[1:n_dt + 1] ** 3 - x[:n_dt] ** 3))
    R = x[1:n_dt + 1]
    ok = m >= 0.5 * m[-1]
    r = 3 * m[ok] / (4 * np.pi * R[ok] ** 2)
    k = int(np.argmax(r))
    return float(r[k]), float(R[ok][k])


def _groups(ncs, budget=100):
    """merge-group sizes per layer so total <= budget (DT keeps the bulk)."""
    tot = sum(ncs)
    if tot <= budget:
        return [1] * len(ncs)
    g = [1] + [max(1, int(np.ceil(nc / 5))) for nc in ncs[1:]]
    ab = sum(-(-nc // gg) for nc, gg in zip(ncs[1:], g[1:]))
    g[0] = -(-ncs[0] // max(20, budget - ab))
    return g


def summarize(recs, plan, laser_fn=None, max_t=100, max_c=100):
    """plan: [(mat, thick_cm, ncells, rho)] inner->outer. Returns result dict incl. profiles."""
    n_dt = plan[0][2]
    ncs = [p[2] for p in plan]
    sc = np.array([objective(r, n_dt) for r in recs])
    t = np.array([r["TIME"][0] for r in recs])
    ip = int(np.argmax(sc[:, 0]))
    last = recs[-1]
    las = float(last["LASER"][0])
    res = dict(rhoR_gcm2=float(sc[ip, 0]), t_peak_ns=float(t[ip] * 1e9), R_peak_um=float(sc[ip, 1] * 1e4),
               laser_MJ_reported=las / 1e13, t_last_ns=float(t[-1] * 1e9), absorbed_frac=float(last["DELAS"][0] / las) if las > 0 else None)
    idx = sorted(set(np.linspace(0, len(recs) - 1, min(max_t, len(recs))).round().astype(int)) | {ip})
    if len(idx) > max_t:
        idx.remove(next(i for i in idx if i != ip and i != 0))
    g = _groups(ncs, max_c)
    edges, mat = [], []
    s = 0
    for k, (nc, gg) in enumerate(zip(ncs, g)):
        b = list(range(s, s + nc, gg)) + [s + nc]
        edges += [(b[i], b[i + 1]) for i in range(len(b) - 1)]
        mat += [k] * (len(b) - 1)
        s += nc
    def binavg(a):
        return [round(float(a[i:j].mean()), 6) for i, j in edges]
    r_um, rho, te = [], [], []
    for i in idx:
        rc = recs[i]
        xc = rc["XC"] * 1e4
        r_um.append([round(v, 3) for v in binavg(xc)]); rho.append(binavg(rc["R"])); te.append(binavg(rc["TE"]))
    tn = [round(float(t[i] * 1e9), 4) for i in idx]
    res["profiles"] = dict(t_ns=tn, r_um=r_um, rho_gcc=rho, Te_keV=te, material_idx=mat,
                           rhoR_t=[round(float(sc[i, 0]), 5) for i in idx],
                           laser_TW=[round(float(laser_fn(x)), 3) for x in tn] if laser_fn else [0.0] * len(tn))
    return res
