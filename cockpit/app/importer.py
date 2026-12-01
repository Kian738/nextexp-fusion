"""Import the optimiser's committed simulations into the cockpit leaderboard.

Sources (repo root = $NEXTEXP_REPO, default: parent folder of the cockpit dir):
  runs/**/*.jsonl       one JSON record per line; lines without a "design" key are
                        not runs (e.g. runs/efficiency.jsonl) and are skipped
  submission/<wl>.json  final designs at scoring fidelity (pinned as "submission")

Parsed files are cached by (path, mtime, size), so repeated calls are cheap.
Physics plausibility (mf.physics.assess_design) is evaluated once per run per
file version and only two light fields are kept in the leaderboard row
(phys_impossible, phys_warnings); full findings are computed on demand in
get_imported().
This module deliberately does not import runner (no circular import).
"""
from __future__ import annotations

import copy
import dataclasses
import json
import math
import os
import re
import sys
import threading
from pathlib import Path

COCKPIT_DIR = Path(__file__).resolve().parent.parent

_LOCK = threading.Lock()
# path -> (file key, light rows, {id: full record})
_FILE_CACHE: dict[str, tuple[tuple, list[dict], dict[str, dict]]] = {}
_ALL: dict = {"key": None, "rows": [], "index": {}}
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]+")

_PHYS_LOCK = threading.Lock()
_PHYS: dict = {"loaded": False, "core": None, "physics": None}


def repo_root() -> Path:
    env = os.environ.get("NEXTEXP_REPO", "").strip()
    return Path(env).expanduser() if env else COCKPIT_DIR.parent


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _safe(s) -> str:
    """Make a string usable inside a run id ([A-Za-z0-9_.-], no '..')."""
    out = _UNSAFE.sub("_", str(s))
    out = re.sub(r"\.{2,}", ".", out).strip(".")
    return out or "x"


def _fnum(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _int(v):
    f = _fnum(v)
    if f is None or not f.is_integer():
        return None
    return int(f)


def _norm_design(d, wl_fallback):
    """Optimiser design dict -> {wavelength_nm, r_dt_um, layers:[[mat, um]], pulse:[[t, P]]}."""
    if not isinstance(d, dict):
        return None
    wl = _int(d.get("wavelength_nm")) or wl_fallback
    r_dt = _fnum(d.get("dt_radius_um", d.get("r_dt_um")))
    layers = []
    raw_layers = d.get("layers")
    if isinstance(raw_layers, list):
        for L in raw_layers:
            if isinstance(L, dict):
                mat, th = L.get("material"), L.get("thickness_um")
            elif isinstance(L, (list, tuple)) and len(L) >= 2:
                mat, th = L[0], L[1]
            else:
                continue
            th = _fnum(th)
            if mat in (None, "") or th is None:
                continue
            layers.append([str(mat), th])
    pairs = []
    p = d.get("pulse")
    if isinstance(p, dict):
        ts, ps = p.get("t_ns"), p.get("P_TW")
        if isinstance(ts, list) and isinstance(ps, list):
            pairs = list(zip(ts, ps))
    elif isinstance(p, list):
        pairs = [(q[0], q[1]) for q in p if isinstance(q, (list, tuple)) and len(q) >= 2]
    pulse = []
    for t, P in pairs:
        t, P = _fnum(t), _fnum(P)
        if t is None or P is None:
            continue
        pulse.append([t, P])
    return {"wavelength_nm": wl, "r_dt_um": r_dt, "layers": layers, "pulse": pulse}


def _derive(design) -> dict:
    out = {"r_dt_um": None, "layers": "", "materials": [], "peak_tw": None,
           "ilambda2": None, "r0_um": None, "energy_kj": None}
    if not design:
        return out
    r_dt = design.get("r_dt_um")
    layers = design.get("layers") or []
    pulse = design.get("pulse") or []
    out["r_dt_um"] = r_dt
    out["layers"] = " / ".join(f"{m} {th:.1f}" for m, th in layers)
    out["materials"] = sorted({m for m, _ in layers})
    peak = max((P for _, P in pulse), default=None)
    out["peak_tw"] = peak
    if r_dt is not None:
        r0 = r_dt + sum(th for _, th in layers)
        out["r0_um"] = r0
        wl = design.get("wavelength_nm")
        if peak is not None and r0 > 0 and wl:
            r0_cm = r0 * 1e-4
            out["ilambda2"] = peak * 1e12 / (4 * math.pi * r0_cm ** 2) * (wl / 1000.0) ** 2
    if len(pulse) >= 2:
        out["energy_kj"] = sum(0.5 * (pulse[i][1] + pulse[i - 1][1]) * (pulse[i][0] - pulse[i - 1][0])
                               for i in range(1, len(pulse)))   # TW * ns = kJ
    return out


# ---------------------------------------------------------------------------
# physics plausibility (mf.core / mf.physics, optional)
# ---------------------------------------------------------------------------
def _phys_mods():
    """(core, physics) modules from the optimiser package, or (None, None)."""
    with _PHYS_LOCK:
        if _PHYS["loaded"]:
            return _PHYS["core"], _PHYS["physics"]
        _PHYS["loaded"] = True
        core = physics = None
        try:
            from mf import core as _core, physics as _physics  # type: ignore
            core, physics = _core, _physics
        except Exception:  # noqa: BLE001
            # The cockpit's own screen lives in app/physics.py (not mf.physics);
            # mf.core comes from sim/ (put on sys.path by runner).
            app_dir, sim_dir = str(COCKPIT_DIR / "app"), str(COCKPIT_DIR / "sim")
            for p in (app_dir, sim_dir):
                if p not in sys.path:
                    sys.path.append(p)
            try:
                from mf import core as _core  # type: ignore
                import physics as _physics  # type: ignore
                core, physics = _core, _physics
            except Exception as e:  # noqa: BLE001
                print(f"[importer] physics checks unavailable: {type(e).__name__}: {e}",
                      file=sys.stderr)
        _PHYS["core"], _PHYS["physics"] = core, physics
        return core, physics


def _make_design(design):
    """Normalised design dict -> core.Design, or None."""
    if not design:
        return None
    core, _ = _phys_mods()
    if core is None:
        return None
    wl = design.get("wavelength_nm")
    r_dt = design.get("r_dt_um")
    if not wl or r_dt is None:
        return None
    try:
        return core.Design(int(wl), float(r_dt),
                           [(str(m), float(th)) for m, th in (design.get("layers") or [])],
                           [(float(t), float(P)) for t, P in (design.get("pulse") or [])])
    except Exception:  # noqa: BLE001
        return None


def _level(f) -> str:
    lvl = f.get("level") if isinstance(f, dict) else getattr(f, "level", None)
    lvl = getattr(lvl, "value", lvl)
    return str(lvl).lower() if lvl is not None else ""


def _jsonable(findings):
    out = []
    for f in findings or []:
        if isinstance(f, dict):
            out.append(f)
        elif dataclasses.is_dataclass(f) and not isinstance(f, type):
            try:
                out.append(dataclasses.asdict(f))
            except Exception:  # noqa: BLE001
                out.append(str(f))
        elif hasattr(f, "__dict__"):
            out.append({k: v for k, v in vars(f).items() if not k.startswith("_")})
        else:
            out.append(f)
    return out


def _phys_summary(design) -> tuple[bool, int, list]:
    """(any finding 'impossible', number of 'warning' findings, titles of impossible findings)."""
    _, physics = _phys_mods()
    if physics is None:
        return False, 0, []
    d = _make_design(design)
    if d is None:
        return False, 0, []
    try:
        findings = physics.assess_design(d) or []
    except Exception:  # noqa: BLE001
        return False, 0, []
    reasons: list[str] = []
    warnings = 0
    for f in findings:
        lv = _level(f)
        if lv == "impossible":
            t = f.get("title") if isinstance(f, dict) else getattr(f, "title", None)
            reasons.append(str(t or "physics rule violated"))
        elif lv == "warning":
            warnings += 1
    return bool(reasons), warnings, reasons


# ---------------------------------------------------------------------------
# parsers
# ---------------------------------------------------------------------------
def _parse_jsonl(path: Path, campaign: str, stem: str, rel: str, mtime: float):
    rows: list[dict] = []
    index: dict[str, dict] = {}
    seen: set[str] = set()
    host = "vps" if stem.startswith("vps_") or campaign.startswith("vps_") else "pc"
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict) or "design" not in rec:
                continue
            try:
                n = _int(rec.get("n"))
                key = str(n) if n is not None and str(n) not in seen else f"L{lineno}"
                seen.add(key)
                rid = f"opt:{campaign}:{key}"
                wl = _int(rec.get("wl"))
                design = _norm_design(rec.get("design"), wl)
                if design and design.get("wavelength_nm"):
                    wl = design["wavelength_nm"]
                der = _derive(design)
                score = _fnum(rec.get("rhoR"))
                status = str(rec.get("status") or "unknown")
                ok = status == "done" and score is not None and score > 0
                recipe = str(rec["recipe"]) if rec.get("recipe") not in (None, "") else None
                tag = str(rec["tag"]) if rec.get("tag") not in (None, "") else None
                gen = _int(rec.get("gen"))
                label = " · ".join(x for x in (recipe, tag) if x) or campaign
                phys_imp, phys_warn, phys_reasons = _phys_summary(design)
                row = {
                    "id": rid, "name": f"{label} #{key}", "source": "optimiser",
                    "campaign": campaign, "recipe": recipe, "tag": tag, "gen": gen, "n": n,
                    "wavelength_nm": wl, "score": score, "status": status, "ok": ok,
                    "r_dt_um": der["r_dt_um"], "layers": der["layers"], "materials": der["materials"],
                    "created": mtime, "zoning": "coarse", "host": host, "checks": None,
                    "peak_tw": der["peak_tw"], "ilambda2": der["ilambda2"],
                    "t_peak_ns": None, "rho_max": None, "ai_valid": None,
                    "phys_impossible": phys_imp, "phys_warnings": phys_warn, "phys_reasons": phys_reasons,
                }
                full = dict(row)
                full.update({
                    "design": design, "r0_um": der["r0_um"], "energy_kj": der["energy_kj"],
                    "x": rec.get("x") if isinstance(rec.get("x"), list) else None,
                    "parent_best": _fnum(rec.get("parent_best")), "file": rel, "line": lineno,
                    "result": {"score_g_cm2": score, "errors": [],
                               "estimate": "coarse-grid estimate from the optimiser"},
                })
                rows.append(row)
                index[rid] = full
            except Exception:  # noqa: BLE001 - malformed record: ignore it
                continue
    return rows, index


def _parse_submission(path: Path, rel: str, mtime: float):
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    if not isinstance(data, dict) or "design" not in data:
        return [], {}
    wl = _int(data.get("wavelength_nm")) or _int(path.stem)
    design = _norm_design(data.get("design"), wl)
    if design and design.get("wavelength_nm"):
        wl = design["wavelength_nm"]
    der = _derive(design)
    score = _fnum(data.get("rhoR_gcm2", data.get("rhoR")))
    checks = data.get("checks") if isinstance(data.get("checks"), dict) else None
    valid = checks.get("valid") if checks else None
    ok = score is not None and score > 0 and valid is not False
    key = _safe(path.stem)
    rid = f"opt:submission:{key}"
    mats_in_order = [m for m, _ in (design or {}).get("layers", [])]
    phys_imp, phys_warn, phys_reasons = _phys_summary(design)
    row = {
        "id": rid, "name": f"Submission {wl} nm" if wl else f"Submission {key}",
        "source": "submission", "campaign": "submission",
        "recipe": "+".join(mats_in_order) or None, "tag": "submission", "gen": None, "n": None,
        "wavelength_nm": wl, "score": score, "status": "done" if valid is not False else "invalid",
        "ok": ok, "r_dt_um": der["r_dt_um"], "layers": der["layers"], "materials": der["materials"],
        "created": mtime, "zoning": "scoring", "host": "pc", "checks": checks,
        "peak_tw": der["peak_tw"], "ilambda2": der["ilambda2"],
        "t_peak_ns": _fnum(data.get("t_peak_ns")), "rho_max": None, "ai_valid": None,
        "phys_impossible": phys_imp, "phys_warnings": phys_warn, "phys_reasons": phys_reasons,
    }
    full = dict(row)
    full.update({
        "design": design, "r0_um": der["r0_um"], "energy_kj": der["energy_kj"],
        "x": None, "parent_best": None, "file": rel,
        "result": {"score_g_cm2": score, "t_peak_ns": _fnum(data.get("t_peak_ns")),
                   "r_peak_um": _fnum(data.get("R_peak_um")),
                   "laser_MJ_reported": _fnum(data.get("laser_MJ_reported")),
                   "absorbed_frac": _fnum(data.get("absorbed_frac")),
                   "t_last_ns": _fnum(data.get("t_last_ns")), "errors": []},
    })
    return [row], {rid: full}


# ---------------------------------------------------------------------------
# file discovery + cache
# ---------------------------------------------------------------------------
def _entries(root: Path) -> list[tuple[Path, str, str, str]]:
    """[(path, kind, campaign, stem)]"""
    out = []
    runs = root / "runs"
    if runs.is_dir():
        try:
            files = sorted(p for p in runs.rglob("*.jsonl") if p.is_file())
        except OSError:
            files = []
        counts: dict[str, int] = {}
        for p in files:
            counts[_safe(p.stem)] = counts.get(_safe(p.stem), 0) + 1
        for p in files:
            camp = _safe(p.stem)
            if counts[camp] > 1:
                camp = _safe(f"{p.parent.name}.{p.stem}")
            out.append((p, "jsonl", camp, p.stem))
    sub = root / "submission"
    if sub.is_dir():
        try:
            for p in sorted(sub.glob("*.json")):
                if p.is_file():
                    out.append((p, "submission", "submission", p.stem))
        except OSError:
            pass
    return out


def _refresh():
    root = repo_root()
    try:
        entries = _entries(root) if root.is_dir() else []
    except OSError:
        entries = []
    with _LOCK:
        keys = []
        live = set()
        for path, kind, camp, stem in entries:
            try:
                st = path.stat()
            except OSError:
                continue
            sp = str(path)
            fk = (kind, camp, st.st_mtime_ns, st.st_size)
            cached = _FILE_CACHE.get(sp)
            if cached is None or cached[0] != fk:
                try:
                    rel = path.relative_to(root).as_posix()
                except ValueError:
                    rel = path.name
                try:
                    if kind == "jsonl":
                        rows, index = _parse_jsonl(path, camp, stem, rel, st.st_mtime)
                    else:
                        rows, index = _parse_submission(path, rel, st.st_mtime)
                except Exception as e:  # noqa: BLE001 - unreadable file: skip it
                    print(f"[importer] skipping {path}: {type(e).__name__}: {e}", file=sys.stderr)
                    rows, index = [], {}
                _FILE_CACHE[sp] = (fk, rows, index)
            live.add(sp)
            keys.append((sp, fk))
        for sp in list(_FILE_CACHE):
            if sp not in live:
                del _FILE_CACHE[sp]
        key = tuple(keys)
        if key != _ALL["key"]:
            rows_all: list[dict] = []
            index_all: dict[str, dict] = {}
            for sp, _ in keys:
                _, rows, index = _FILE_CACHE[sp]
                rows_all.extend(rows)
                index_all.update(index)
            _ALL["key"] = key
            _ALL["rows"] = rows_all
            _ALL["index"] = index_all
        return _ALL["rows"], _ALL["index"]


def load_imported() -> list[dict]:
    """Light leaderboard rows for all optimiser runs and submissions (copies)."""
    try:
        rows, _ = _refresh()
    except Exception as e:  # noqa: BLE001
        print(f"[importer] {type(e).__name__}: {e}", file=sys.stderr)
        return []
    return [dict(r) for r in rows]


def get_imported(rid: str) -> dict | None:
    """Full record (incl. design + pulse + physics findings) for an imported id, or None."""
    if not isinstance(rid, str) or not rid.startswith("opt:"):
        return None
    try:
        _, index = _refresh()
    except Exception:  # noqa: BLE001
        return None
    rec = index.get(rid)
    if rec is None:
        return None
    meta = copy.deepcopy(rec)
    _, physics = _phys_mods()
    d = _make_design(meta.get("design"))
    phys: list = []
    phys_res: list = []
    if physics is not None and d is not None:
        try:
            phys = _jsonable(physics.assess_design(d))
        except Exception:  # noqa: BLE001
            phys = []
        try:
            phys_res = _jsonable(physics.assess_result(d, meta.get("result") or {}))
        except Exception:  # noqa: BLE001
            phys_res = []
    meta["physics"] = phys
    meta["physics_result"] = phys_res
    return meta
