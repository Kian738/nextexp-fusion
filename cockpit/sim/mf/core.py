"""Core toolkit for the Marvel Fusion MULTI-IFE challenge.

Design  -> MULTI-IFE input file (fort.12)  -> run unmodified m150304 binary
        -> parse fort.11 snapshots -> exact jury objective (volume-averaged rhoR).

All fixed settings from the brief live in FIXED and are never exposed as knobs.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np

SIM_DIR = Path(__file__).resolve().parent.parent
BINARY = SIM_DIR / "multi.exe"
RUNS_DIR = SIM_DIR / "runs"

# --------------------------------------------------------------------------
# Fixed settings from the brief (Hackathon_furtherdetails.pdf)
# --------------------------------------------------------------------------
BUDGET_MJ = {351: 1.0, 527: 1.5, 1053: 2.0}  # delivered laser energy
PMAX_TW = 330.0
T_WINDOW_NS = 15.0
T_SIM_NS = 100.0
MIN_DT_NS = 0.1  # pulse table point spacing
MAX_TABLE = 100  # Fortran array size of ttab/ptab
SCORING_DT_CELLS = 400
SCORING_ABL_DX_UM = 0.15

# Material densities (g/cc) at cryogenic / solid conditions
RHO = {"DT": 0.225, "Be": 1.85, "Al": 2.70, "C": 2.0}

# Two consistent opacity families (group counts must match within a run):
#   "be": 30-group tables (DT20keV, Be20keV)   -> DT + Be
#   "al": 20-group tables (DT, Al, Carbon)     -> DT + Al and/or C
# Carbon: graphite-like 2.0 g/cc with MULTI's distributed 'Carbon' tables (not HDC)
FAMILY_OF = {"Be": "be", "Al": "al", "C": "al"}

MATERIAL_BLOCKS = {
    ("DT", "be"): """&material
   name        = 'DT',
   zi          = 1,
   ai          = 2.5,
   eeos_id     = 52711,
   eeos_file   = '{T}DT',
   ieos_id     = 52712,
   ieos_file   = '{T}DT',
   z_id        = -1,
   planck_file = '{T}DT20keV.PLANCK',
   ross_file   = '{T}DT20keV.ROSS',
   eps_id      = -1,
/""",
    ("DT", "al"): """&material
   name        = 'DT',
   zi          = 1,
   ai          = 2.5,
   eeos_id     = 52711,
   eeos_file   = '{T}DT',
   ieos_id     = 52712,
   ieos_file   = '{T}DT',
   z_id        = -1,
   planck_id   = 10003000,
   planck_file = '{T}DT',
   ross_id     = 10004000,
   ross_file   = '{T}DT',
   eps_id      = -1,
/""",
    ("Be", "be"): """&material
   name        = 'Be',
   zi          = 4.,
   ai          = 9.012,
   eeos_file   = '{T}BE_eos_e',
   ieos_file   = '{T}BE_eos_i',
   z_id        = -1,
   planck_file = '{T}Be20keV.PLANCK',
   ross_file   = '{T}Be20keV.ROSS',
   eps_id      = -1,
/""",
    ("Al", "al"): """&material
   name        = 'Al',
   zi          = 13.,
   ai          = 26.98,
   eeos_id     = 10000304,
   eeos_file   = '{T}Al',
   ieos_id     = 10000305,
   ieos_file   = '{T}Al',
   z_id        = 10002000,
   z_file      = '{T}Al',
   planck_id   = 10003000,
   planck_file = '{T}Al',
   ross_id     = 10004000,
   ross_file   = '{T}Al',
   eps_id      = -1,
/""",
    ("C", "al"): """&material
   name        = 'C',
   zi          = 6.,
   ai          = 12.011,
   eeos_id     = 50001001,
   eeos_file   = '{T}Carbon',
   ieos_id     = 50001002,
   ieos_file   = '{T}Carbon',
   z_id        = 50002000,
   z_file      = '{T}Carbon',
   planck_id   = 50003000,
   planck_file = '{T}Carbon',
   ross_id     = 50004000,
   ross_file   = '{T}Carbon',
   eps_id      = -1,
/""",
}


@dataclass
class Design:
    wavelength_nm: int
    r_dt_um: float                       # radius of the solid DT sphere
    layers: list                         # [(material, thickness_um)], inner -> outer
    pulse: list                          # [(t_ns, P_TW)], starts and ends at P=0
    note: str = ""

    @property
    def family(self) -> str:
        fams = {FAMILY_OF[m] for m, _ in self.layers}
        return fams.pop() if len(fams) == 1 else "mixed"

    @property
    def r0_um(self) -> float:
        return self.r_dt_um + sum(t for _, t in self.layers)

    def energy_kj(self) -> float:
        t = np.array([p[0] for p in self.pulse])
        P = np.array([p[1] for p in self.pulse])
        return float(np.trapezoid(P, t))  # TW*ns = kJ

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(d: dict) -> "Design":
        return Design(d["wavelength_nm"], d["r_dt_um"],
                      [tuple(x) for x in d["layers"]],
                      [tuple(x) for x in d["pulse"]], d.get("note", ""))


# --------------------------------------------------------------------------
# Rule checker: mirrors the jury's checks + physics-plausibility guard rails
# --------------------------------------------------------------------------
def check(d: Design, max_ilambda2: float | None = None, energy_tol: float = 1e-3):
    """Return (errors, warnings). errors => design is invalid for submission."""
    err, warn = [], []
    if d.wavelength_nm not in BUDGET_MJ:
        err.append(f"wavelength {d.wavelength_nm} nm not allowed")
        return err, warn
    if d.r_dt_um <= 0:
        err.append("DT radius must be > 0")
    if not d.layers:
        warn.append("no ablator layer (bare DT)")
    for m, th in d.layers:
        if m not in FAMILY_OF:
            err.append(f"material {m} not available (allowed: {list(FAMILY_OF)})")
        if th <= 0:
            err.append(f"layer {m} thickness must be > 0")
    if d.family == "mixed":
        err.append("Be vs Al/C: Be (30-group) and Al/C (20-group) tables have different "
                   "opacity group counts; cannot mix Be with Al or C")
    t = [p[0] for p in d.pulse]
    P = [p[1] for p in d.pulse]
    if len(t) < 3:
        err.append("pulse table needs >= 3 points")
    if len(t) > MAX_TABLE:
        err.append(f"pulse table has {len(t)} > {MAX_TABLE} points")
    if P and (P[0] != 0 or P[-1] != 0):
        err.append("pulse must start and end with P = 0")
    if t and (t[0] < 0 or t[-1] > T_WINDOW_NS + 1e-9):
        err.append(f"pulse outside 0-{T_WINDOW_NS} ns window")
    dts = np.diff(t)
    if len(dts) and dts.min() < MIN_DT_NS - 1e-9:
        err.append(f"pulse point spacing {dts.min():.3f} ns < {MIN_DT_NS} ns")
    if P and max(P) > PMAX_TW + 1e-9:
        err.append(f"peak power {max(P):.1f} TW > {PMAX_TW} TW")
    if P and min(P) < 0:
        err.append("negative power")
    e_kj = d.energy_kj()
    target = BUDGET_MJ[d.wavelength_nm] * 1000
    if abs(e_kj - target) / target > energy_tol:
        err.append(f"pulse energy {e_kj:.1f} kJ != budget {target:.0f} kJ")
    # physics plausibility: laser-plasma instability threshold on I*lambda^2
    if P:
        r0_cm = d.r0_um * 1e-4
        imax = max(P) * 1e12 / (4 * math.pi * r0_cm**2)  # W/cm^2 on initial surface
        il2 = imax * (d.wavelength_nm / 1000) ** 2
        if max_ilambda2 and il2 > max_ilambda2:
            err.append(f"I*lambda^2 = {il2:.2e} W um^2/cm^2 > plausibility cap {max_ilambda2:.1e}")
        elif il2 > 1e15:
            warn.append(f"I*lambda^2 = {il2:.2e} W um^2/cm^2 is high (LPI / hot electrons)")
    return err, warn


def scale_to_budget(d: Design) -> Design:
    """Rescale pulse power so the energy matches the budget exactly (if under the cap)."""
    target = BUDGET_MJ[d.wavelength_nm] * 1000
    f = target / d.energy_kj()
    d.pulse = [(t, P * f) for t, P in d.pulse]
    return d


# --------------------------------------------------------------------------
# Input file writer
# --------------------------------------------------------------------------
def write_input(d: Design, mode: str = "coarse", texit_ns: float | None = None,
                dt_out_ps: float = 20.0, tables_prefix: str = "tables/",
                n_dt: int | None = None, abl_dx_um: float | None = None) -> tuple[str, int]:
    """Return (fort.12 text, nfuel). mode: 'coarse' (exploration) or 'scoring'."""
    if mode == "scoring":
        n_dt = SCORING_DT_CELLS
        abl_dx_um = abl_dx_um or 0.15
        texit_ns = texit_ns or T_SIM_NS
    else:
        n_dt = n_dt or 100
        abl_dx_um = abl_dx_um or 0.6
        texit_ns = texit_ns or 30.0
    fam = d.family
    lines = []
    lines.append(f"! Marvel Fusion hackathon design ({mode} zoning)")
    lines.append(f"! wavelength {d.wavelength_nm} nm, R_DT {d.r_dt_um:.2f} um, "
                 f"layers {d.layers}, R0 {d.r0_um:.2f} um")
    if d.note:
        lines.append(f"! {d.note}")
    lines.append(f"""&parameters
   igeo        = 3,
   xmin        = 0.,
   texit       = {texit_ns*1e-9:.6e},
   nfuel       = {n_dt},
   iright      = 0,
   ileft       = 1,
   alphal      = 0.,
   alphar      = 0.,
   betal       = 0.,
   betar       = 0.,
   itype       = 2,
   tau         = 0.,
   trad        = 0.,
   iradia      = 1,
   ihydro      = 1,
   iheation    = 1,
   model       = 0,
   fheat       = 8.0,
   fei         = 2.0,
   flaser      = 26.0,
   zmin        = 0.1,
   flf         = 0.06,
   inegpre     = 1,
   nsplit      = 5,
   dtmin       = 1e-18,
   dtmax       = 20e-12,
   dtinit      = 1e-12,
   dtrvar      = 0.1,
   dttevar     = 1.e12,
   dttivar     = 1.e12,
   dtbreak     = 2.,
   dtfactor    = 1.5,
   nexit       = 50000000,
   iwctrl      = 1,
   dt_aout     = {dt_out_ps*1e-12:.6e},
   ns_aout     = 1000000000,
   dt_bout     = 1.,
   ns_bout     = 1000000000,
   irad_left   = 1,
   irad_right  = 100000,
   nreduce     = 1,
/""")
    # DT sphere, uniform
    lines.append(f"""&layer
   nc          = {n_dt},
   thick       = {d.r_dt_um*1e-4:.8e},
   r0          = {RHO['DT']},
   te0         = 0.00001,
   ti0         = 0.00001,
   zonpar      = 1.0,
   material    = 'DT',
/""")
    for m, th in d.layers:
        nc = max(2, math.ceil(th / abl_dx_um - 1e-9))
        lines.append(f"""&layer
   nc          = {nc},
   thick       = {th*1e-4:.8e},
   r0          = {RHO[m]},
   te0         = 0.00001,
   ti0         = 0.00001,
   zonpar      = 1.0,
   material    = '{m}',
/""")
    used = ["DT"] + sorted({m for m, _ in d.layers})
    for m in used:
        lines.append(MATERIAL_BLOCKS[(m, fam)].replace("{T}", tables_prefix))
    r0_cm = d.r0_um * 1e-4
    lines.append(f"""&pulse_3d
   pimax       = 1e19,
   pitime      = 1e-9,
   wl          = {d.wavelength_nm*1e-7:.6e},
   itype       = 4,
   nr          = 100,
   rmax        = {3.55*r0_cm:.6e},
   fwhm        = {1.78*r0_cm:.6e},
   bexp        = 8.0,
/""")
    # MULTI's namelist pre-reader truncates long lines -> max 6 values per line
    def _fmt(vals):
        s = [f"{v:.4f}" for v in vals]
        rows = [", ".join(s[i:i + 6]) for i in range(0, len(s), 6)]
        return ",\n                 ".join(rows)
    tt = _fmt([t for t, _ in d.pulse])
    pp = _fmt([P for _, P in d.pulse])
    lines.append(f"""&pulse_shape
   ntab        = {len(d.pulse)},
   mtab        = 1,
   expo        = 1,
   ttab        = {tt},
   ptab        = {pp},
/""")
    out_lines = []
    for ln in "\n".join(lines).splitlines():
        if len(ln) > 79:
            if ln.lstrip().startswith("!"):
                ln = ln[:79]
            else:
                raise ValueError(f"input line > 79 chars (MULTI truncates): {ln[:60]}")
        out_lines.append(ln)
    return "\n".join(out_lines) + "\n", n_dt


# --------------------------------------------------------------------------
# Output parsing and the exact jury objective
# --------------------------------------------------------------------------
_FEXP = re.compile(r"(\d)([+-]\d{3})$")


def ffloat(tok: str) -> float:
    """Fortran float; handles 3-digit exponents written without 'E' (0.12-176)."""
    try:
        return float(tok)
    except ValueError:
        return float(_FEXP.sub(lambda m: m.group(1) + "E" + m.group(2), tok))


_STEP_RE = re.compile(r"step=\s*(\d+)\s+time=\s*([-\d.E+]+)", re.I)


def parse_fort11(path: Path, n_cells: int):
    """Yield (time_s, x[n+1], rho[n]) for each snapshot in fort.11."""
    with open(path, "r") as f:
        text = f.read()
    blocks = text.split(" subroutine  ascii_ouput")
    for b in blocks[1:]:
        m = _STEP_RE.search(b)
        if not m:
            continue
        t = float(m.group(2))
        body = b[m.end():]
        rows = []
        for line in body.splitlines():
            s = line.split()
            if len(s) >= 3 and s[0].isdigit():
                rows.append(s)
        if len(rows) < n_cells + 1:
            continue  # truncated final block
        x = np.array([ffloat(r[1]) for r in rows[: n_cells + 1]])
        rho = np.array([ffloat(r[3]) for r in rows[:n_cells]])
        yield t, x, rho


def rhor_avg_profile(x: np.ndarray, rho: np.ndarray, nfuel: int):
    """Jury objective at one time: max over R of 3 M(R)/(4 pi R^2), M(R)>=M_DT/2."""
    xd = x[: nfuel + 1]
    dm = 4.0 / 3.0 * math.pi * (xd[1:] ** 3 - xd[:-1] ** 3) * rho[:nfuel]
    M = np.cumsum(dm)
    R = xd[1:]
    ok = M >= 0.5 * M[-1]
    vals = np.where(ok, 3 * M / (4 * math.pi * R**2), 0.0)
    k = int(np.argmax(vals))
    return float(vals[k]), float(R[k]), float(M[k] / M[-1])


def parse_stdout(path: Path) -> dict:
    out = {}
    try:
        txt = Path(path).read_text(errors="ignore")
    except FileNotFoundError:
        return out
    for key in ("laser", "fusion", "neutrons", "alphas"):
        m = list(re.finditer(rf"^\s*{key}\s*=\s*([-\d.E+]+)", txt, re.M | re.I))
        if m:
            out[key] = ffloat(m[-1].group(1))
    out["normal_end"] = "normal program termination" in txt
    return out


@dataclass
class Result:
    design: dict
    mode: str
    score: float = 0.0            # g/cm^2
    t_peak_ns: float = float("nan")
    r_peak_um: float = float("nan")
    mass_frac: float = float("nan")
    rho_max: float = 0.0
    laser_mj: float = 0.0
    ok: bool = False
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    runtime_s: float = 0.0
    run_dir: str = ""
    history: list = field(default_factory=list)   # [(t_ns, score_t)] for plotting


def run(d: Design, mode: str = "coarse", keep: bool = False, tag: str = "",
        timeout_s: float = 900, **kw) -> Result:
    errs, warns = check(d)
    res = Result(design=d.to_json(), mode=mode, errors=errs, warnings=warns)
    if errs:
        return res
    text, nfuel = write_input(d, mode=mode, tables_prefix="../../tables/", **kw)
    rid = f"{time.strftime('%H%M%S')}_{tag or 'run'}_{uuid.uuid4().hex[:6]}"
    rdir = RUNS_DIR / mode / rid
    rdir.mkdir(parents=True, exist_ok=True)
    # run dir is RUNS_DIR/mode/rid -> tables are at ../../../tables
    text = text.replace("'../../tables/", "'../../../tables/")
    (rdir / "fort.12").write_text(text)
    res.run_dir = str(rdir)
    t0 = time.time()
    try:
        with open(rdir / "stdout.txt", "w") as so:
            subprocess.run([str(BINARY)], cwd=rdir, stdout=so, stderr=subprocess.STDOUT,
                           timeout=timeout_s)
    except subprocess.TimeoutExpired:
        res.errors.append("timeout")
    res.runtime_s = time.time() - t0
    info = parse_stdout(rdir / "stdout.txt")
    res.laser_mj = info.get("laser", 0.0) * 1e-13  # erg -> MJ
    if not info.get("normal_end"):
        res.warnings.append("abnormal termination")
    if "NaN" in (rdir / "stdout.txt").read_text(errors="ignore"):
        res.errors.append("NaN in simulation")
    n_cells = None
    best = (0.0, 0, 0, 0)
    hist = []
    rho_max = 0.0
    # number of cells = nfuel + ablator cells; read from first block
    f11 = rdir / "fort.11"
    if f11.exists():
        n_tot = _count_cells(f11)
        for t, x, rho in parse_fort11(f11, n_tot):
            s, R, mf = rhor_avg_profile(x, rho, nfuel)
            hist.append((t * 1e9, s))
            rho_max = max(rho_max, float(rho[:nfuel].max()))
            if s > best[0]:
                best = (s, t * 1e9, R * 1e4, mf)
    res.score, res.t_peak_ns, res.r_peak_um, res.mass_frac = best
    res.rho_max = rho_max
    res.history = hist[:: max(1, len(hist) // 400)]
    res.ok = info.get("normal_end", False) and res.score > 0 and not res.errors
    (rdir / "result.json").write_text(json.dumps(asdict(res), indent=1))
    if not keep:
        for fn in ("fort.10", "fort.11", "block"):
            try:
                (rdir / fn).unlink()
            except FileNotFoundError:
                pass
    return res


def _count_cells(f11: Path) -> int:
    n = 0
    started = False
    with open(f11) as f:
        for line in f:
            s = line.split()
            if len(s) >= 6 and s[0].isdigit():
                started = True
                n = int(s[0])
            elif started:
                break
    return n  # last full row index = number of cells (n+1 row has only 3 cols)
