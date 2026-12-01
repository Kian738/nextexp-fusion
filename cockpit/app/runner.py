"""Design form -> MULTI-IFE run -> score + animation data. Reuses sim/mf toolkit."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))
from mf import core, pulses  # noqa: E402

import llm  # noqa: E402

APP_RUNS = core.RUNS_DIR / "app"
APP_RUNS.mkdir(parents=True, exist_ok=True)
MAX_PARALLEL = 4
_sem = threading.Semaphore(MAX_PARALLEL)
JOBS: dict[str, dict] = {}

# ---------------------------------------------------------------------------
# Parameter catalogue (extracted from Hackathon_furtherdetails.pdf)
# ---------------------------------------------------------------------------
PARAMS = {
    "free": [
        {"key": "wavelength_nm", "label": "Laser wavelength (design slot)", "unit": "nm",
         "note": "one design each: 351 nm/1.0 MJ, 527 nm/1.5 MJ, 1053 nm/2.0 MJ"},
        {"key": "r_dt_um", "label": "Solid DT sphere radius", "unit": "um",
         "note": "free; outer radius R0 = R_DT + ablator layers"},
        {"key": "layers", "label": "Ablator layers (number, order, material, thickness)",
         "unit": "um", "note": "Be, Al or C (MULTI tables); no CH, no HDC; Be not mixable with Al/C"},
        {"key": "pulse", "label": "Laser power history P(t)", "unit": "TW",
         "note": "any shape in 0-15 ns, starts/ends at 0, spacing >= 0.1 ns, <= 330 TW, "
                 "energy = budget"},
        {"key": "zoning", "label": "Zoning (own runs)", "unit": "",
         "note": "free for exploration; jury re-runs 400 DT cells, ablator dx <= 0.15 um"},
        {"key": "time", "label": "Time step / output / end time", "unit": "",
         "note": "any"},
    ],
    "fixed": [
        ["Laser energy", "351 nm: 1.0 MJ, 527 nm: 1.5 MJ, 1053 nm: 2.0 MJ (delivered)"],
        ["Max. laser power", "330 TW at any time"],
        ["Pulse window", "0-15 ns, laser off afterwards, simulation to 100 ns"],
        ["Fuel", "cryogenic DT ice, 0.225 g/cc, solid (no gas, no gaps)"],
        ["Code", "MULTI-IFE m150304, unmodified"],
        ["Geometry / physics", "igeo=3, Spitzer-Haerm flf=0.06, model=0, zmin=0.1, iradia=1"],
        ["Laser absorption", "3D ray tracing itype 4, 100 rays, super-Gauss 8, "
                             "fwhm=1.78 R0, rmax=3.55 R0"],
        ["Boundaries", "ileft=1 (centre symmetric), iright=0 (free, no radiation bath)"],
    ],
    "materials": ["Be", "Al", "C"],
    "budget_mj": core.BUDGET_MJ,
    "pmax_tw": core.PMAX_TW,
}


# ---------------------------------------------------------------------------
# Form -> Design
# ---------------------------------------------------------------------------

def _multi_cmd(rdir):
    """Windows: the bundled multi.exe needs libgfortran DLLs that are not installed, so run the Linux build in WSL."""
    import os
    if os.name != "nt":
        return [str(core.BINARY)]
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from nextexp.fusion import runner as NR  # noqa: E402
    NR._setup()
    return ["wsl", "-d", NR.DISTRO, "--", "bash", "-c", f"cd {NR._wslpath(rdir)} && {NR.BASE}/multi"]

def _f(d, k, default):
    v = d.get(k, default)
    return default if v in (None, "") else float(v)


def build_design(form: dict) -> core.Design:
    wl = int(form["wavelength_nm"])
    E = core.BUDGET_MJ[wl] * 1000
    p = form.get("pulse") or {}
    mode = p.get("mode", "kidder")
    if mode == "kidder":
        pulse = pulses.kidder(E, t_end=_f(p, "t_end", 15), tau_frac=_f(p, "tau_frac", 1.08),
                              expo=_f(p, "expo", 1.25), p_foot=_f(p, "p_foot", 1.0),
                              picket_t=_f(p, "picket_t", 0), picket_p=_f(p, "picket_p", 0),
                              picket_w=_f(p, "picket_w", 0.5), t_start=_f(p, "t_start", 0.1))
    elif mode == "foot_ramp":
        pulse = pulses.foot_ramp(E, t_foot=_f(p, "t_foot", 6), p_foot_frac=_f(p, "p_foot_frac", 0.03),
                                 t_ramp=_f(p, "t_ramp", 3), t_flat=_f(p, "t_flat", 2),
                                 t_start=_f(p, "t_start", 0.1),
                                 picket_p_frac=_f(p, "picket_p_frac", 0),
                                 picket_w=_f(p, "picket_w", 0.4))
    elif mode == "table":
        pulse = [(round(float(t), 4), round(float(P), 4)) for t, P in p.get("table", [])]
    else:
        raise ValueError(f"unknown pulse mode {mode}")
    layers = [(str(L["material"]), float(L["thickness_um"])) for L in form.get("layers", [])]
    d = core.Design(wl, float(form["r_dt_um"]), layers, pulse, note=str(form.get("name", ""))[:60])
    if mode == "table" and p.get("scale_to_budget") and len(pulse) >= 3 and d.energy_kj() > 0:
        core.scale_to_budget(d)
        d.pulse = [(t, round(P, 4)) for t, P in d.pulse]
    return d


def ilambda2(d: core.Design) -> float:
    pmax = max((P for _, P in d.pulse), default=0)
    r0_cm = d.r0_um * 1e-4
    return pmax * 1e12 / (4 * math.pi * r0_cm ** 2) * (d.wavelength_nm / 1000) ** 2


def preview(form: dict) -> dict:
    try:
        d = build_design(form)
    except Exception as e:  # noqa: BLE001
        return {"errors": [f"{type(e).__name__}: {e}"], "warnings": [], "pulse": []}
    try:
        errs, warns = core.check(d)
    except Exception as e:  # noqa: BLE001 - e.g. zero outer radius -> ZeroDivisionError
        errs, warns = [f"{type(e).__name__}: {e}"], []
        if d.r0_um <= 0:
            errs = ["DT radius must be > 0"]
    z = form.get("zoning") or {}
    if isinstance(z, dict) and z.get("mode") == "custom":
        try:
            if _f(z, "n_dt", 100) < 10:
                errs.append("need >= 10 DT cells")
            if _f(z, "abl_dx_um", 0.6) <= 0:
                errs.append("ablator cell size must be > 0")
        except (TypeError, ValueError):
            errs.append("custom zoning values must be numbers")
    mass_mg = 4 / 3 * math.pi * (max(d.r_dt_um, 0.0) * 1e-4) ** 3 * core.RHO["DT"] * 1e3
    try:
        il2 = ilambda2(d) if d.r0_um > 0 else None
    except Exception:  # noqa: BLE001
        il2 = None
    try:
        energy = round(d.energy_kj(), 2)
    except Exception:  # noqa: BLE001
        energy = None
    return {"errors": errs, "warnings": warns, "pulse": d.pulse,
            "energy_kj": energy,
            "budget_kj": core.BUDGET_MJ[d.wavelength_nm] * 1000,
            "pmax_tw": round(max((P for _, P in d.pulse), default=0), 2),
            "r0_um": round(d.r0_um, 3), "dt_mass_mg": round(mass_mg, 4),
            "ilambda2": il2}


# ---------------------------------------------------------------------------
# fort.11 streaming parser (x, v, rho, te per snapshot)
# ---------------------------------------------------------------------------
def iter_snapshots(path: Path):
    t, rows = None, []
    with open(path, "r") as f:
        for line in f:
            if "time=" in line and "step=" in line:
                if t is not None and rows:
                    yield t, rows
                t = core.ffloat(line.split("time=")[1].strip())
                rows = []
            else:
                s = line.split()
                if len(s) >= 3 and s[0].isdigit():
                    rows.append(s)
    if t is not None and rows:
        yield t, rows


def _arrays(rows, n):
    x = np.array([core.ffloat(r[1]) for r in rows[: n + 1]])
    v = np.array([core.ffloat(r[2]) for r in rows[:n]])
    rho = np.array([core.ffloat(r[3]) for r in rows[:n]])
    te = np.array([core.ffloat(r[4]) for r in rows[:n]])
    return x, v, rho, te


def _pick_bounds(nfuel, n, k_dt=90, k_abl=40):
    """Indices of cell boundaries to keep for visualisation (always 0, nfuel, n)."""
    b = set(np.linspace(0, nfuel, min(k_dt, nfuel) + 1).round().astype(int))
    if n > nfuel:
        b |= set(np.linspace(nfuel, n, min(k_abl, n - nfuel) + 1).round().astype(int))
    return np.array(sorted(b))


def analyse_output(rdir: Path, nfuel: int, max_frames: int = 220) -> dict:
    f11 = rdir / "fort.11"
    snaps = []        # (t_ns, score, R_um, massfrac, rho_max, vmin_kms) for every snapshot
    frames = []       # sampled frames for animation
    best = (0.0, 0.0, 0.0, 0.0, -1)
    n = None
    raw = []          # keep every snapshot lightly so we can sample frames afterwards
    for i, (t, rows) in enumerate(iter_snapshots(f11)):
        if n is None:
            n = len(rows) - 1
        if len(rows) < n + 1:
            continue
        x, v, rho, te = _arrays(rows, n)
        s, R, mf = core.rhor_avg_profile(x, rho, nfuel)
        tns = t * 1e9
        snaps.append([round(tns, 4), s, R * 1e4, mf, float(rho[:nfuel].max()),
                      float(v[:nfuel].min()) * 1e-5])
        if s > best[0]:
            best = (s, tns, R * 1e4, mf, len(snaps) - 1)
        raw.append((tns, x, rho, te))
    if not snaps:
        return {"error": "no snapshots in fort.11"}
    bounds = _pick_bounds(nfuel, n)
    idx = {int(k) for k in np.linspace(0, len(raw) - 1, min(max_frames, len(raw))).round().astype(int)}
    if best[4] >= 0:
        idx.add(best[4])
    for i in sorted(idx):
        tns, x, rho, te = raw[i]
        vol = 4 / 3 * math.pi * (x[1:] ** 3 - x[:-1] ** 3)
        m = vol * rho
        cm = np.concatenate([[0], np.cumsum(m)])
        cmte = np.concatenate([[0], np.cumsum(m * te)])
        xb = x[bounds]
        mb = np.diff(cm[bounds])
        vb = 4 / 3 * math.pi * np.diff(xb ** 3)
        frames.append({"t": round(tns, 4),
                       "r": [round(float(a) * 1e4, 3) for a in xb],
                       "rho": [float(f"{a:.4g}") for a in mb / np.maximum(vb, 1e-300)],
                       "te": [float(f"{a:.4g}") for a in np.diff(cmte[bounds]) / np.maximum(mb, 1e-300)]})
    nfb = int(np.searchsorted(bounds, nfuel))   # index of DT/ablator interface in bounds
    step = max(1, len(snaps) // 1500)
    hist = snaps[::step]
    if best[4] >= 0 and snaps[best[4]] not in hist:
        hist.append(snaps[best[4]])
        hist.sort(key=lambda r: r[0])
    vimp = min(s[5] for s in snaps)
    return {"score": best[0], "t_peak_ns": best[1], "r_peak_um": best[2], "mass_frac": best[3],
            "rho_max": max(s[4] for s in snaps), "v_imp_kms": abs(vimp),
            "history": [[round(a, 4), round(b, 5), round(c, 2), round(d, 3), round(e, 3), round(f, 2)]
                        for a, b, c, d, e, f in hist],
            "frames": frames, "n_dt_bounds": nfb, "n_cells": n}


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
def _zoning_kwargs(z: dict) -> tuple[str, dict]:
    mode = z.get("mode", "coarse")
    if mode == "scoring":
        return "scoring", {"dt_out_ps": _f(z, "dt_out_ps", 20)}
    if mode == "custom":
        return "coarse", {"n_dt": int(_f(z, "n_dt", 100)), "abl_dx_um": _f(z, "abl_dx_um", 0.6),
                          "texit_ns": _f(z, "texit_ns", 30), "dt_out_ps": _f(z, "dt_out_ps", 20)}
    return "coarse", {}


def summary_for_ai(meta: dict) -> dict:
    d = meta["design"]
    r = meta.get("result", {})
    P = [p[1] for p in d["pulse"]]
    t = [p[0] for p in d["pulse"]]
    k = max(1, len(P) // 25)
    return {"name": meta.get("name"), "wavelength_nm": d["wavelength_nm"],
            "budget_MJ": core.BUDGET_MJ[d["wavelength_nm"]],
            "r_dt_um": d["r_dt_um"], "layers_inner_to_outer": d["layers"],
            "pulse_samples_t_ns_P_TW": [[t[i], round(P[i], 1)] for i in sorted(set(range(0, len(P), k)) | {len(P) - 1})],
            "pulse_table_total_points_(samples_shown_are_a_subset)": len(P), "pulse_first_last_P_TW": [P[0], P[-1]],
            "pulse_peak_TW": round(max(P), 1), "pulse_energy_kJ_trapz": meta.get("energy_kj"),
            "I_lambda2_W_um2_cm2": f"{meta.get('ilambda2', 0):.3g}",
            "zoning": meta.get("zoning"), "hypothesis": meta.get("hypothesis", ""),
            **({"result": {k2: r[k2] for k2 in ("score_g_cm2", "t_peak_ns", "r_peak_um",
                                                 "mass_frac", "rho_max_g_cc", "v_imp_kms",
                                                 "laser_MJ_reported", "normal_end", "errors")
                           if k2 in r}} if r else {})}


def submit(form: dict, ai_validation: bool = True) -> dict:
    d = build_design(form)
    errs, warns = core.check(d)
    if errs:
        return {"error": "design violates rules", "errors": errs}
    rid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    zoning_form = form.get("zoning") or {}
    zmode, zkw = _zoning_kwargs(zoning_form)
    meta = {"id": rid, "name": form.get("name") or f"{d.wavelength_nm} nm design",
            "created": time.time(), "status": "queued", "design": d.to_json(),
            "zoning": {"mode": zoning_form.get("mode", "coarse"), **zkw},
            "hypothesis": form.get("hypothesis", ""), "warnings": warns,
            "energy_kj": round(d.energy_kj(), 2), "ilambda2": ilambda2(d), "form": form}
    rdir = APP_RUNS / rid
    rdir.mkdir(parents=True)
    _save(rdir, meta)
    JOBS[rid] = meta
    threading.Thread(target=_job, args=(rid, d, zmode, zkw, ai_validation), daemon=True).start()
    return {"id": rid}


def _save(rdir: Path, meta: dict):
    tmp = rdir / "meta.json.tmp"
    tmp.write_text(json.dumps(meta))
    tmp.replace(rdir / "meta.json")


def _job(rid, d, zmode, zkw, ai_validation):
    rdir = APP_RUNS / rid
    meta = JOBS[rid]
    try:
        if ai_validation:
            meta["status"] = "AI validation"
            _save(rdir, meta)
            c, g = llm.ai_validate(summary_for_ai(meta))
            meta["ai_validation"] = {"claude": c, "gpt": g}
        meta["status"] = "waiting for CPU slot"
        _save(rdir, meta)
        with _sem:
            meta["status"] = "running MULTI-IFE"
            _save(rdir, meta)
            text, nfuel = core.write_input(d, mode=zmode, tables_prefix="../../../tables/", **zkw)
            (rdir / "fort.12").write_text(text)
            t0 = time.time()
            with open(rdir / "stdout.txt", "w") as so:
                subprocess.run(_multi_cmd(rdir), cwd=rdir, stdout=so,
                               stderr=subprocess.STDOUT, timeout=3600)
            runtime = time.time() - t0
        meta["status"] = "parsing output"
        _save(rdir, meta)
        info = core.parse_stdout(rdir / "stdout.txt")
        out = analyse_output(rdir, nfuel)
        errors = []
        if "error" in out:
            errors.append(out["error"])
            out = {}
        if not info.get("normal_end"):
            errors.append("abnormal termination of MULTI")
        if "NaN" in (rdir / "stdout.txt").read_text(errors="ignore"):
            errors.append("NaN in simulation")
        laser_mj = info.get("laser", 0.0) * 1e-13
        budget = core.BUDGET_MJ[d.wavelength_nm]
        if laser_mj and abs(laser_mj - budget) / budget > 1e-3:
            meta["warnings"].append(f"MULTI reports {laser_mj:.5f} MJ vs budget {budget} MJ")
        viz = {"frames": out.pop("frames", []), "history": out.pop("history", []),
               "n_dt_bounds": out.pop("n_dt_bounds", 0)}
        (rdir / "viz.json").write_text(json.dumps(viz))
        meta["result"] = {"score_g_cm2": out.get("score", 0.0), "t_peak_ns": out.get("t_peak_ns"),
                          "r_peak_um": out.get("r_peak_um"), "mass_frac": out.get("mass_frac"),
                          "rho_max_g_cc": out.get("rho_max"), "v_imp_kms": out.get("v_imp_kms"),
                          "laser_MJ_reported": laser_mj, "normal_end": info.get("normal_end", False),
                          "runtime_s": round(runtime, 1), "errors": errors,
                          "n_cells": out.get("n_cells")}
        meta["ok"] = not errors and out.get("score", 0) > 0
        for fn in ("fort.10", "fort.11", "block"):
            (rdir / fn).unlink(missing_ok=True)
        meta["status"] = "AI analysis"
        _save(rdir, meta)
        c, g = llm.ai_analyse(summary_for_ai(meta))
        meta["ai_analysis"] = {"claude": c, "gpt": g}
        meta["status"] = "done"
    except Exception as e:  # noqa: BLE001
        meta["status"] = "failed"
        meta.setdefault("result", {})["errors"] = [f"{type(e).__name__}: {e}"]
        meta["ok"] = False
    _save(rdir, meta)


def load_meta(rid: str) -> dict | None:
    if rid in JOBS:
        return JOBS[rid]
    p = APP_RUNS / rid / "meta.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def leaderboard() -> list[dict]:
    rows = []
    for p in APP_RUNS.glob("*/meta.json"):
        try:
            m = JOBS.get(p.parent.name) or json.loads(p.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        try:
            r = m.get("result") or {}
            vc = (m.get("ai_analysis") or {}).get("claude", {})
            rows.append({"id": m["id"], "name": m["name"], "wavelength_nm": m["design"]["wavelength_nm"],
                         "score": r.get("score_g_cm2"), "t_peak_ns": r.get("t_peak_ns"),
                         "rho_max": r.get("rho_max_g_cc"), "zoning": m["zoning"]["mode"],
                         "status": m["status"], "ok": bool(m.get("ok", False)), "created": m["created"],
                         "r_dt_um": m["design"]["r_dt_um"],
                         "ai_valid": vc.get("valid") if isinstance(vc, dict) else None})
        except (KeyError, TypeError, AttributeError):
            continue
    rows.sort(key=lambda r: (r["ok"], r["score"] or 0), reverse=True)
    return rows


def recover():
    """Mark runs interrupted by a server restart as failed."""
    for p in APP_RUNS.glob("*/meta.json"):
        try:
            m = json.loads(p.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if m.get("status") not in ("done", "failed"):
            m["status"] = "failed"
            m.setdefault("result", {})["errors"] = ["interrupted (server restarted)"]
            m["ok"] = False
            _save(p.parent, m)
