"""Design form -> MULTI-IFE run -> score + animation data. Reuses sim/mf toolkit."""
from __future__ import annotations

import inspect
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
import physics  # noqa: E402

APP_RUNS = core.RUNS_DIR / "app"
APP_RUNS.mkdir(parents=True, exist_ok=True)
MAX_PARALLEL = 4
_sem = threading.Semaphore(MAX_PARALLEL)
JOBS: dict[str, dict] = {}

# Default relative tolerance of the trapezoid pulse-energy rule check (0.1 %).
ENERGY_TOL_DEFAULT = 1e-3
# Imported designs are replayed with a looser trapezoid check: the jury uses the energy
# MULTI itself reports, which can differ from our trapezoid integral of the table.
REPLAY_ENERGY_TOL = 0.02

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
         "unit": "um", "note": "Be, Al or C (MULTI tables; C = graphite-like 2.0 g/cc 'Carbon' "
                               "table, not HDC); no CH; Be cannot be mixed with Al/C"},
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


def _check_supports_energy_tol() -> bool:
    try:
        params = inspect.signature(core.check).parameters
    except (TypeError, ValueError):
        return False
    return "energy_tol" in params or any(p.kind == p.VAR_KEYWORD for p in params.values())


def check_design(d: core.Design, energy_tol: float = ENERGY_TOL_DEFAULT) -> tuple[list, list]:
    """core.check with a configurable relative tolerance on the trapezoid pulse energy.

    All other rule checks (power, window, spacing, materials) are unaffected."""
    if _check_supports_energy_tol():
        return core.check(d, energy_tol=energy_tol)
    errs, warns = core.check(d)
    if energy_tol <= ENERGY_TOL_DEFAULT:
        return errs, warns
    # Fallback for a core.check without energy_tol: replace its energy-vs-budget error
    # by our own check with the looser tolerance.
    errs = [e for e in errs if not ("energy" in str(e).lower() and "budget" in str(e).lower())]
    budget = core.BUDGET_MJ[d.wavelength_nm] * 1000
    try:
        e_kj = d.energy_kj()
    except Exception:  # noqa: BLE001
        e_kj = None
    if e_kj is None or abs(e_kj - budget) / budget > energy_tol:
        shown = "?" if e_kj is None else f"{e_kj:.1f}"
        errs.append(f"pulse energy {shown} kJ != budget {budget:.0f} kJ "
                    f"(tolerance {energy_tol * 100:.1f}%)")
    return errs, warns


def ilambda2(d: core.Design) -> float:
    pmax = max((P for _, P in d.pulse), default=0)
    r0_cm = d.r0_um * 1e-4
    return pmax * 1e12 / (4 * math.pi * r0_cm ** 2) * (d.wavelength_nm / 1000) ** 2


def preview(form: dict) -> dict:
    try:
        d = build_design(form)
    except Exception as e:  # noqa: BLE001
        return {"errors": [f"{type(e).__name__}: {e}"], "warnings": [], "pulse": [], "physics": []}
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
    phys = physics.assess_design(d, zoning=z if isinstance(z, dict) else None)
    return {"errors": errs, "warnings": warns, "pulse": d.pulse,
            "energy_kj": energy,
            "budget_kj": core.BUDGET_MJ[d.wavelength_nm] * 1000,
            "pmax_tw": round(max((P for _, P in d.pulse), default=0), 2),
            "r0_um": round(d.r0_um, 3), "dt_mass_mg": round(mass_mg, 4),
            "ilambda2": il2, "physics": phys}


# ---------------------------------------------------------------------------
# AI design with physics-rule feedback loop
# ---------------------------------------------------------------------------
_WAVELENGTHS = (351, 527, 1053)
_ALLOWED_MATERIALS = ("Be", "Al", "C")
_MAX_DESIGN_ROUNDS = 3


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _wl_dict(value) -> dict | None:
    """Return {351: x, 527: y, 1053: z} if `value` is a numeric dict keyed by the three wavelengths."""
    if not isinstance(value, dict):
        return None
    out = {}
    for k, v in value.items():
        try:
            kk = int(float(k))
        except (TypeError, ValueError):
            continue
        fv = _num(v)
        if fv is not None:
            out[kk] = fv
    if all(w in out for w in _WAVELENGTHS):
        return {w: out[w] for w in _WAVELENGTHS}
    return None


def _physics_constants() -> dict:
    """Module-level UPPERCASE numeric constants (and wavelength dicts) of physics.py."""
    consts = {}
    for name, value in vars(physics).items():
        if not name.isupper() or name.startswith("_"):
            continue
        if isinstance(value, bool):
            continue
        fv = _num(value)
        if fv is not None:
            consts[name] = fv
            continue
        wd = _wl_dict(value)
        if wd is not None:
            consts[name] = wd
    return consts


def _find_intensity_caps(consts: dict) -> tuple[str | None, dict | None]:
    """Pick the per-wavelength peak-intensity cap dict (W/cm^2) from physics constants."""
    best, best_score = None, -1
    for name, v in consts.items():
        if not isinstance(v, dict):
            continue
        if not all(1e12 <= v[w] <= 1e18 for w in _WAVELENGTHS):
            continue
        n = name.upper()
        score = 0
        if n.startswith("I") or "INTENS" in n:
            score += 2
        if any(s in n for s in ("CAP", "MAX", "LIM")):
            score += 2
        if "L2" in n or "LAMBDA" in n:
            score -= 3
        if score > best_score:
            best, best_score = name, score
    return (best, consts[best]) if best else (None, None)


def _find_il2_cap(consts: dict) -> tuple[str | None, float | None]:
    """Pick the I*lambda^2 cap (W um^2/cm^2) from physics constants."""
    best, best_score = None, -1
    for name, v in consts.items():
        if isinstance(v, dict) or not (1e13 <= v <= 1e17):
            continue
        n = name.upper()
        if not ("L2" in n or "LAMBDA" in n or "LAM2" in n):
            continue
        score = 1 + (2 if any(s in n for s in ("CAP", "MAX", "LIM")) else 0)
        if score > best_score:
            best, best_score = name, score
    return (best, consts[best]) if best else (None, None)


def _r0_min_um(p_tw: float, i_cap_w_cm2: float) -> float:
    return math.sqrt(p_tw * 1e12 / (4 * math.pi * i_cap_w_cm2)) * 1e4


def _physics_rules_text() -> str:
    """Compact list of the physics rules, built from the constants in physics.py."""
    consts = _physics_constants()
    lines = ["PHYSICS FEASIBILITY RULES (from the cockpit's physics.py screen; a design with an "
             "'impossible' finding is marked invalid by the post-run verification):"]
    cap_name, caps = _find_intensity_caps(consts)
    il2_name, il2 = _find_il2_cap(consts)
    pmax = float(core.PMAX_TW)
    lines.append("- Peak laser intensity on the INITIAL outer surface: I = P_max / (4*pi*R0^2), "
                 "R0 = R_DT + sum(ablator thicknesses), P_max = peak power of the pulse.")
    if caps:
        lines.append(f"- Per-wavelength peak-intensity caps ({cap_name}, W/cm^2): "
                     + ", ".join(f"{w} nm: {caps[w]:.3g}" for w in _WAVELENGTHS))
    if il2 is not None:
        lines.append(f"- I*lambda^2 cap ({il2_name}): {il2:.3g} W um^2/cm^2 "
                     "(lambda in um; 0.351, 0.527, 1.053).")
    if caps or il2 is not None:
        lines.append("- Minimum outer radius for a given peak power: R0_min = sqrt(P / (4*pi*I_cap)), "
                     "with I_cap the stricter of the wavelength cap and I*lambda^2 cap / lambda^2.")
        for w in _WAVELENGTHS:
            lam = w / 1000
            cands = []
            if caps:
                cands.append(caps[w])
            if il2 is not None:
                cands.append(il2 / lam ** 2)
            icap = min(cands)
            r_full = _r0_min_um(pmax, icap)
            r_half = _r0_min_um(pmax / 2, icap)
            lines.append(f"  {w} nm: effective I_cap = {icap:.3g} W/cm^2 -> R0_min = {r_full:.0f} um at "
                         f"{pmax:.0f} TW, {r_half:.0f} um at {pmax / 2:.0f} TW peak.")
    other = {k: v for k, v in consts.items() if k not in (cap_name, il2_name)}
    if other:
        lines.append("- Other constants defined in physics.py (name = value): "
                     + "; ".join(f"{k} = {_fmt_const(v)}" for k, v in list(other.items())[:40]))
    lines.append("- Hard rules: energy is auto-scaled to the wavelength budget; power is clipped at "
                 f"{pmax:.0f} TW; pulse within 0-15 ns starting and ending at 0. So capping peak power "
                 "requires spreading the energy over time (longer, flatter pulse) or a larger R0.")
    lines.append("- Ablator materials allowed in this cockpit: Be, Al or C (carbon at graphite-like "
                 "2.0 g/cc, MULTI 'Carbon' table). Be cannot be combined with Al or C; Al and C may "
                 "be combined.")
    return "\n".join(lines)


def _fmt_const(v) -> str:
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {x:.4g}" for k, x in v.items()) + "}"
    return f"{v:.4g}"


def _schema_text() -> str:
    s = getattr(llm, "DESIGN_SCHEMA", "")
    if isinstance(s, str):
        return s
    try:
        return json.dumps(s, indent=1)
    except (TypeError, ValueError):
        return str(s)


def _call_llm(fn, prompt: str, system: str, **kwargs):
    """Call fn through llm.safe, passing (system, prompt) only if fn requires two positional args."""
    n_required = 0
    try:
        for prm in inspect.signature(fn).parameters.values():
            if prm.kind in (prm.POSITIONAL_ONLY, prm.POSITIONAL_OR_KEYWORD) and prm.default is prm.empty:
                n_required += 1
    except (TypeError, ValueError):
        n_required = 1
    args = (system, prompt) if n_required >= 2 else (prompt,)
    try:
        return llm.safe(fn, *args, **kwargs)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def _parse_json_text(text: str):
    if not isinstance(text, str):
        return None
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(t[a:b + 1])
    except json.JSONDecodeError:
        return None


def _looks_like_design(d) -> bool:
    return isinstance(d, dict) and ("r_dt_um" in d or "layers" in d or "pulse" in d)


def _extract_design(res):
    """Pull the design JSON out of whatever llm.safe(llm.claude, as_json=True) returned."""
    if isinstance(res, str):
        res = _parse_json_text(res)
    if not isinstance(res, dict):
        return None
    if _looks_like_design(res):
        return res
    for key in ("design", "json", "data", "parsed", "result", "content"):
        v = res.get(key)
        if _looks_like_design(v):
            return v
        if isinstance(v, str):
            pv = _parse_json_text(v)
            if _looks_like_design(pv):
                return pv
            if isinstance(pv, dict) and _looks_like_design(pv.get("design")):
                return pv["design"]
        if isinstance(v, dict) and _looks_like_design(v.get("design")):
            return v["design"]
    if isinstance(res.get("text"), str):
        pv = _parse_json_text(res["text"])
        if _looks_like_design(pv):
            return pv
        if isinstance(pv, dict) and _looks_like_design(pv.get("design")):
            return pv["design"]
    return None


def _model_name(res, attr_names, default):
    if isinstance(res, dict) and res.get("model"):
        return str(res["model"])
    for a in attr_names:
        v = getattr(llm, a, None)
        if isinstance(v, str) and v:
            return v
    return default


def design_to_form(design: dict, wavelength: int, hypothesis: str = "") -> tuple[dict, list[str]]:
    """Convert an AI design JSON to a cockpit form exactly like the frontend does."""
    problems = []
    layers = []
    for L in design.get("layers") or []:
        if isinstance(L, dict):
            mat, th = L.get("material"), L.get("thickness_um")
        elif isinstance(L, (list, tuple)) and len(L) >= 2:
            mat, th = L[0], L[1]
        else:
            problems.append(f"unreadable layer entry {L!r}")
            continue
        mat = str(mat or "").strip()
        norm = {m.lower(): m for m in _ALLOWED_MATERIALS}.get(mat.lower())
        if norm is None:
            problems.append(f"ablator material '{mat}' not allowed (Be, Al or C only)")
            norm = mat
        thv = _num(th)
        if thv is None:
            problems.append(f"layer thickness '{th}' is not a number")
            thv = 0.0
        layers.append({"material": norm, "thickness_um": thv})
    mats = {L["material"] for L in layers}
    if "Be" in mats and ("Al" in mats or "C" in mats):
        problems.append("Be must not be mixed with Al or C in one design")

    p_in = design.get("pulse") or {}
    if not isinstance(p_in, dict):
        p_in = {}
        problems.append("pulse must be an object with a mode")
    mode = str(p_in.get("mode") or "kidder")
    pulse: dict = {"mode": mode}
    if mode == "kidder":
        keys = ("t_start", "t_end", "tau_frac", "expo", "p_foot", "picket_p", "picket_t", "picket_w")
    elif mode == "foot_ramp":
        keys = ("t_start", "t_foot", "p_foot_frac", "t_ramp", "t_flat", "picket_p_frac", "picket_w")
    elif mode == "table":
        keys = ()
        table = []
        for row in p_in.get("table") or []:
            if isinstance(row, (list, tuple)) and len(row) >= 2:
                t, P = _num(row[0]), _num(row[1])
            elif isinstance(row, dict):
                t, P = _num(row.get("t_ns", row.get("t"))), _num(row.get("P_TW", row.get("P")))
            else:
                t, P = None, None
            if t is not None and P is not None:
                table.append([t, P])
        pulse["table"] = table
        sb = p_in.get("scale_to_budget")
        pulse["scale_to_budget"] = True if sb is None else bool(sb)
    else:
        keys = ()
        problems.append(f"unknown pulse mode '{mode}' (use kidder, foot_ramp or table)")
    for k in keys:
        v = _num(p_in.get(k))
        if v is not None:
            pulse[k] = v

    r_dt = _num(design.get("r_dt_um"))
    if r_dt is None:
        problems.append("r_dt_um missing or not a number")
        r_dt = 0.0
    form = {"name": str(design.get("name") or f"AI design {wavelength} nm")[:80],
            "hypothesis": hypothesis or "",
            "wavelength_nm": int(wavelength),
            "r_dt_um": r_dt,
            "layers": layers,
            "pulse": pulse,
            "zoning": {"mode": "coarse"}}
    return form, problems


def _finding_text(f: dict) -> str:
    return f"{f.get('title', '')}: {f.get('detail', '')}".strip(": ")


def _design_prompt(hypothesis: str, wavelength: int, context: str, rules: str) -> str:
    budget = core.BUDGET_MJ[wavelength]
    return (
        f"{getattr(llm, 'BRIEF', '')}\n\n"
        f"TASK: propose ONE complete target design for the {wavelength} nm slot "
        f"(energy budget {budget} MJ, power cap {core.PMAX_TW:.0f} TW).\n"
        f"Hypothesis from the physicist: {hypothesis or '(none - use your best judgement)'}\n\n"
        f"Best existing runs at this wavelength:\n{context or '(none)'}\n\n"
        f"{rules}\n\n"
        "The design MUST satisfy every rule above (check I = P_max/(4 pi R0^2) and I*lambda^2 "
        "yourself before answering). Pulse modes: 'kidder' (t_start, t_end, tau_frac, expo, p_foot, "
        "picket_p, picket_t, picket_w), 'foot_ramp' (t_start, t_foot, p_foot_frac, t_ramp, t_flat, "
        "picket_p_frac, picket_w) or 'table' (table: [[t_ns, P_TW], ...], scale_to_budget). "
        "Layers are listed inner -> outer as {\"material\": \"Be\"|\"Al\"|\"C\", \"thickness_um\": number}.\n\n"
        f"Answer with a single JSON object following this schema:\n{_schema_text()}\n"
        f"Set wavelength_nm to {wavelength}. Include 'name' and 'rationale'. JSON only, no prose."
    )


def _fix_prompt(prev: dict, wavelength: int, errors: list[str], impossible: list[str],
                warnings: list[str], stats: dict, rules: str) -> str:
    return (
        f"{getattr(llm, 'BRIEF', '')}\n\n"
        f"Your previous design for the {wavelength} nm slot was REJECTED by the rule/physics checks.\n\n"
        f"Previous design JSON:\n{json.dumps(prev, indent=1, default=str)}\n\n"
        f"Computed by the cockpit for that design: {json.dumps(stats, default=str)}\n\n"
        "Rule violations (must fix):\n" + ("\n".join(f"- {e}" for e in errors) or "- none") + "\n\n"
        "Physics findings with level 'impossible' (must fix):\n"
        + ("\n".join(f"- {e}" for e in impossible) or "- none") + "\n\n"
        "Warnings (fix if possible):\n" + ("\n".join(f"- {e}" for e in warnings) or "- none") + "\n\n"
        f"{rules}\n\n"
        "Produce a CORRECTED design. Remember: the pulse energy is auto-scaled to the budget and power "
        f"is clipped at {core.PMAX_TW:.0f} TW, so to lower the peak intensity you must either increase "
        "R0 (larger R_DT and/or thicker ablator) or spread the energy over time with a lower peak power "
        "(kidder: lower expo and/or longer t_end, or tau_frac further above 1; or foot_ramp with a "
        "longer t_flat / t_ramp so the flat power is lower). Keep the physicist's hypothesis where "
        "possible. Ablator materials: Be, Al or C (Be never together with Al or C).\n\n"
        f"Answer with a single JSON object following this schema:\n{_schema_text()}\n"
        f"Set wavelength_nm to {wavelength}. Include 'name' and 'rationale' (mention what you changed). "
        "JSON only, no prose."
    )


def _critique_prompt(design: dict, wavelength: int, hypothesis: str, stats: dict) -> str:
    template = None
    for name in ("DESIGN_CRITIQUE_PROMPT", "CRITIQUE_PROMPT", "GPT_CRITIQUE_PROMPT", "CRITIQUE"):
        v = getattr(llm, name, None)
        if isinstance(v, str) and v.strip():
            template = v
            break
    head = template or (
        "You are a sceptical inertial-fusion physicist reviewing a proposed 1D laser-direct-drive "
        "target design (MULTI-IFE, solid DT sphere + Be/Al/C ablator, score = mass-averaged rhoR of the "
        "DT fuel at peak compression). Critique it concisely in markdown bullets: implosion physics "
        "(adiabat, shock timing, implosion velocity, in-flight aspect ratio), laser-plasma limits, "
        "what is likely to go wrong, and 2-3 concrete parameter changes worth trying.")
    return (f"{getattr(llm, 'BRIEF', '')}\n\n{head}\n\n"
            f"Wavelength slot: {wavelength} nm, budget {core.BUDGET_MJ[wavelength]} MJ.\n"
            f"Hypothesis: {hypothesis or '(none)'}\n"
            f"Design JSON:\n{json.dumps(design, indent=1, default=str)}\n\n"
            f"Cockpit-computed quantities: {json.dumps(stats, default=str)}")


def _gpt_critique(design: dict, wavelength: int, hypothesis: str, stats: dict) -> dict:
    fn = getattr(llm, "gpt", None)
    model_default = _model_name(None, ("GPT_MODEL", "OPENAI_MODEL"), "GPT-5.5")
    if not callable(fn):
        return {"error": "GPT client not available", "model": model_default}
    res = _call_llm(fn, _critique_prompt(design, wavelength, hypothesis, stats),
                    "You are a critical reviewer of ICF target designs.", max_tokens=4000)
    model = _model_name(res, ("GPT_MODEL", "OPENAI_MODEL"), "GPT-5.5")
    if isinstance(res, str):
        return {"text": res, "model": model}
    if isinstance(res, dict):
        if res.get("error"):
            return {"error": str(res["error"]), "model": model}
        for key in ("text", "content", "output", "result"):
            if isinstance(res.get(key), str):
                return {"text": res[key], "model": model}
    return {"error": "unexpected GPT response", "model": model}


def ai_design_validated(hypothesis: str, wavelength: int, context: str) -> dict:
    """Claude designs, preview()/physics screen checks, Claude corrects (<= 3 rounds), GPT critiques."""
    wavelength = int(wavelength)
    if wavelength not in core.BUDGET_MJ:
        raise ValueError(f"unknown wavelength {wavelength}")
    rules = _physics_rules_text()
    claude_model = _model_name(None, ("CLAUDE_MODEL", "ANTHROPIC_MODEL"), "Claude Opus 5.5")
    rounds: list[dict] = []
    design = None
    final_form = None
    final_stats: dict = {}
    claude_info: dict = {"model": claude_model}
    feasible = False
    prompt = _design_prompt(hypothesis, wavelength, context, rules)
    system = "You are an expert laser-direct-drive ICF target designer. Reply with JSON only."

    for rnd in range(1, _MAX_DESIGN_ROUNDS + 1):
        res = _call_llm(llm.claude, prompt, system, as_json=True, max_tokens=8000)
        claude_model = _model_name(res, ("CLAUDE_MODEL", "ANTHROPIC_MODEL"), claude_model)
        claude_info["model"] = claude_model
        cand = _extract_design(res)
        if cand is None:
            err = res.get("error") if isinstance(res, dict) else None
            msg = f"Claude call failed: {err}" if err else "Claude returned no usable design JSON"
            rounds.append({"round": rnd, "errors": [msg], "impossible": [], "warnings": []})
            claude_info["error"] = msg
            break
        claude_info.pop("error", None)
        cand = dict(cand)
        cand["wavelength_nm"] = wavelength
        design = cand
        form, problems = design_to_form(cand, wavelength, hypothesis)
        final_form = form
        try:
            pv = preview(form)
        except Exception as e:  # noqa: BLE001
            pv = {"errors": [f"{type(e).__name__}: {e}"], "warnings": [], "physics": []}
        errors = list(problems) + [str(e) for e in pv.get("errors") or []]
        findings = [f for f in pv.get("physics") or [] if isinstance(f, dict)]
        impossible = [_finding_text(f) for f in findings if f.get("level") == "impossible"]
        warnings = [str(w) for w in pv.get("warnings") or []] + \
                   [f"[{f.get('level')}] {_finding_text(f)}" for f in findings
                    if f.get("level") not in ("impossible", "ok", "info", None)]
        final_stats = {k: pv.get(k) for k in ("energy_kj", "budget_kj", "pmax_tw", "r0_um",
                                              "dt_mass_mg", "ilambda2")}
        rounds.append({"round": rnd, "errors": errors, "impossible": impossible, "warnings": warnings})
        if not errors and not impossible:
            feasible = True
            break
        prev = {k: v for k, v in cand.items() if k != "model"}
        prompt = _fix_prompt(prev, wavelength, errors, impossible, warnings, final_stats, rules)

    if design is not None:
        design.setdefault("name", (final_form or {}).get("name") or f"AI design {wavelength} nm")
        design.setdefault("rationale", "")
        design["model"] = claude_model
        if final_form is not None:
            design["layers"] = final_form["layers"]
            design["pulse"] = final_form["pulse"]
            design["r_dt_um"] = final_form["r_dt_um"]
        claude_info["rationale"] = design.get("rationale", "")
        gpt = _gpt_critique({k: v for k, v in design.items() if k != "model"},
                            wavelength, hypothesis, final_stats)
    else:
        gpt = {"error": "no design to critique",
               "model": _model_name(None, ("GPT_MODEL", "OPENAI_MODEL"), "GPT-5.5")}

    return {"design": design, "claude": claude_info, "gpt": gpt,
            "rounds": rounds, "feasible": feasible, "preview": final_stats, "rules": rules}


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
                          "texit_ns": _f(z, "texit_ns", 100), "dt_out_ps": _f(z, "dt_out_ps", 20)}
    # coarse: simulate to 100 ns like the brief so large targets reach stagnation
    return "coarse", {"texit_ns": 100.0, "dt_out_ps": 50.0}


def _phys_lines(findings) -> list[str]:
    """Compact text form of physics findings for the AI prompts."""
    out = []
    for f in findings or []:
        if isinstance(f, dict):
            out.append(f"[{str(f.get('level', '?')).upper()}] {f.get('id', '')} {f.get('title', '')}: "
                       f"{f.get('detail', '')}")
    return out


def summary_for_ai(meta: dict) -> dict:
    d = meta["design"]
    r = meta.get("result", {})
    P = [p[1] for p in d["pulse"]]
    t = [p[0] for p in d["pulse"]]
    k = max(1, len(P) // 25)
    phys = {"physics_feasibility_note": "rule-based screen (LPI/intensity limits, pulse-shaping hardware, "
                                        "fabrication, 1D credibility); advisory, runs are not blocked",
            "physics_feasibility_pre_run": _phys_lines(meta.get("physics"))}
    if meta.get("physics_result") is not None:
        phys["physics_feasibility_post_run"] = _phys_lines(meta.get("physics_result"))
    return {"name": meta.get("name"), "wavelength_nm": d["wavelength_nm"],
            "budget_MJ": core.BUDGET_MJ[d["wavelength_nm"]],
            "r_dt_um": d["r_dt_um"], "layers_inner_to_outer": d["layers"],
            "pulse_samples_t_ns_P_TW": [[t[i], round(P[i], 1)] for i in sorted(set(range(0, len(P), k)) | {len(P) - 1})],
            "pulse_table_total_points_(samples_shown_are_a_subset)": len(P), "pulse_first_last_P_TW": [P[0], P[-1]],
            "pulse_peak_TW": round(max(P), 1), "pulse_energy_kJ_trapz": meta.get("energy_kj"),
            "I_lambda2_W_um2_cm2": f"{meta.get('ilambda2', 0):.3g}",
            "zoning": meta.get("zoning"), "hypothesis": meta.get("hypothesis", ""),
            **phys,
            **({"result": {k2: r[k2] for k2 in ("score_g_cm2", "t_peak_ns", "r_peak_um",
                                                 "mass_frac", "rho_max_g_cc", "v_imp_kms",
                                                 "laser_MJ_reported", "normal_end", "errors")
                           if k2 in r}} if r else {})}


def submit(form: dict, ai_validation: bool = True, extra_meta: dict | None = None,
           energy_tol: float = ENERGY_TOL_DEFAULT, extra_warnings: list[str] | None = None) -> dict:
    d = build_design(form)
    errs, warns = check_design(d, energy_tol=energy_tol)
    if errs:
        return {"error": "design violates rules", "errors": errs}
    warns = list(warns) + [str(w) for w in (extra_warnings or [])]
    rid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    zoning_form = form.get("zoning") or {}
    zmode, zkw = _zoning_kwargs(zoning_form)
    meta = {"id": rid, "name": form.get("name") or f"{d.wavelength_nm} nm design",
            "created": time.time(), "status": "queued", "design": d.to_json(),
            "zoning": {"mode": zoning_form.get("mode", "coarse"), **zkw},
            "hypothesis": form.get("hypothesis", ""), "warnings": warns,
            "energy_kj": round(d.energy_kj(), 2), "ilambda2": ilambda2(d), "form": form,
            "physics": physics.assess_design(d, zoning=zoning_form if isinstance(zoning_form, dict) else None)}
    if extra_meta:
        meta.update(extra_meta)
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
        meta["physics_result"] = physics.assess_result(d, meta["result"], zoning=meta.get("zoning"))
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
    if meta.get("status") == "failed" and meta.get("replay_of"):
        _forget_replay(str(meta["replay_of"]), rid)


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


def _phys_impossible(m: dict) -> bool:
    found = []
    for key in ("physics", "physics_result"):
        lst = m.get(key)
        if isinstance(lst, list):
            found.extend(lst)
    return any(isinstance(f, dict) and f.get("level") == "impossible" for f in found)


def _phys_counts(m: dict) -> tuple[int, list]:
    """(number of 'warning' findings, titles of 'impossible' findings) over pre- and post-run checks."""
    warns, reasons = 0, []
    for key in ("physics", "physics_result"):
        for f in m.get(key) or []:
            if not isinstance(f, dict):
                continue
            if f.get("level") == "impossible":
                reasons.append(str(f.get("title") or f.get("id") or "physics rule violated"))
            elif f.get("level") == "warning":
                warns += 1
    return warns, reasons


def _design_summary(d: dict) -> dict:
    """Layer text, materials and peak power of a stored design (for leaderboard rows)."""
    parts, mats = [], set()
    for L in d.get("layers") or []:
        try:
            mat, th = str(L[0]), float(L[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        mats.add(mat)
        parts.append(f"{mat} {th:.1f}")
    peak = None
    for p in d.get("pulse") or []:
        try:
            P = float(p[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if math.isfinite(P) and (peak is None or P > peak):
            peak = P
    return {"layers": " / ".join(parts), "materials": sorted(mats), "peak_tw": peak}


def leaderboard() -> list[dict]:
    rows = []
    for p in APP_RUNS.glob("*/meta.json"):
        try:
            m = JOBS.get(p.parent.name) or json.loads(p.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(m, dict) and m.get("replay_of"):
            continue
        try:
            r = m.get("result") or {}
            vc = (m.get("ai_analysis") or {}).get("claude", {})
            ds = _design_summary(m["design"])
            rows.append({"id": m["id"], "name": m["name"], "wavelength_nm": m["design"]["wavelength_nm"],
                         "score": r.get("score_g_cm2"), "t_peak_ns": r.get("t_peak_ns"),
                         "rho_max": r.get("rho_max_g_cc"), "zoning": m["zoning"]["mode"],
                         "status": m["status"], "ok": bool(m.get("ok", False)), "created": m["created"],
                         "r_dt_um": m["design"]["r_dt_um"],
                         "ai_valid": vc.get("valid") if isinstance(vc, dict) else None,
                         "phys_impossible": _phys_impossible(m),
                         "phys_warnings": _phys_counts(m)[0], "phys_reasons": _phys_counts(m)[1],
                         "source": "cockpit", "campaign": None, "recipe": None, "tag": None,
                         "gen": None, "host": "local", "checks": None,
                         "layers": ds["layers"], "materials": ds["materials"],
                         "peak_tw": ds["peak_tw"], "ilambda2": m.get("ilambda2")})
        except (KeyError, TypeError, AttributeError, ValueError, IndexError):
            continue
    try:
        import importer  # noqa: PLC0415 - optional optimiser data
        rows.extend(importer.load_imported())
    except Exception as e:  # noqa: BLE001
        print(f"[leaderboard] importer failed: {type(e).__name__}: {e}", file=sys.stderr)
    rows.sort(key=lambda r: (bool(r.get("ok")), r.get("score") or 0), reverse=True)
    return rows


def recover():
    """Mark runs interrupted by a server restart as failed."""
    for p in APP_RUNS.glob("*/meta.json"):
        try:
            m = json.loads(p.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(m, dict):
            continue
        if m.get("status") not in ("done", "failed"):
            m["status"] = "failed"
            m.setdefault("result", {})["errors"] = ["interrupted (server restarted)"]
            m["ok"] = False
            _save(p.parent, m)
        if m.get("status") == "failed" and m.get("replay_of"):
            _forget_replay(str(m["replay_of"]), p.parent.name)


# ---------------------------------------------------------------------------
# Replays of imported optimiser / submission runs
# ---------------------------------------------------------------------------
REPLAYS_FILE = APP_RUNS / "replays.json"
_REPLAY_LOCK = threading.Lock()


def _is_cockpit_rid(rid) -> bool:
    return isinstance(rid, str) and bool(rid) and all(c.isalnum() or c in "_-" for c in rid)


def _load_replays() -> dict:
    try:
        d = json.loads(REPLAYS_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}


def _save_replays(mapping: dict):
    tmp = APP_RUNS / "replays.json.tmp"
    tmp.write_text(json.dumps(mapping, indent=1))
    tmp.replace(REPLAYS_FILE)


def _forget_replay(imported_id: str, rid: str | None = None):
    """Drop the stored replay mapping of `imported_id` (only if it still points to `rid`)."""
    try:
        with _REPLAY_LOCK:
            mapping = _load_replays()
            if imported_id in mapping and (rid is None or mapping[imported_id] == rid):
                del mapping[imported_id]
                _save_replays(mapping)
    except OSError as e:
        print(f"[replay] cannot update replays.json: {e}", file=sys.stderr)


def replay_id(imported_id: str) -> str | None:
    """Cockpit run id of an existing, not failed replay of `imported_id`, or None."""
    with _REPLAY_LOCK:
        rid = _load_replays().get(imported_id)
    if not _is_cockpit_rid(rid):
        if rid is not None:
            _forget_replay(imported_id, rid)
        return None
    m = load_meta(rid)
    if m is None or m.get("status") == "failed":
        _forget_replay(imported_id, rid)
        return None
    return rid


def _replay_form(rec: dict, imported_id: str) -> dict:
    d = rec.get("design") or {}
    wl = d.get("wavelength_nm") or rec.get("wavelength_nm")
    if wl is None or d.get("r_dt_um") is None:
        raise ValueError("imported run has no complete design")
    layers = [{"material": str(L[0]), "thickness_um": float(L[1])} for L in d.get("layers") or []]
    table = [[float(p[0]), float(p[1])] for p in d.get("pulse") or []]
    if len(table) < 3:
        raise ValueError("imported run has no usable pulse table")
    return {"name": f"{rec.get('name') or imported_id} (replay)",
            "hypothesis": f"Replay of imported run {imported_id}",
            "wavelength_nm": int(wl), "r_dt_um": float(d["r_dt_um"]), "layers": layers,
            "pulse": {"mode": "table", "table": table, "scale_to_budget": False},
            "zoning": {"mode": "scoring" if rec.get("source") == "submission" else "coarse"}}


def _replay_energy_warnings(form: dict) -> list[str]:
    """Warn when the trapezoid energy of an imported table differs from the budget by > 0.1 %."""
    d = build_design(form)
    budget = core.BUDGET_MJ[d.wavelength_nm] * 1000
    e_kj = d.energy_kj()
    if abs(e_kj - budget) / budget > ENERGY_TOL_DEFAULT:
        return [f"Imported pulse table: trapezoid energy {e_kj:.1f} kJ vs budget {budget:.0f} kJ; "
                "MULTI-reported energy is authoritative"]
    return []


def replay(imported_id: str) -> dict:
    """Re-simulate an imported run in the cockpit. Returns {"id": rid} or {"error", "errors"}."""
    import importer  # noqa: PLC0415 - optional optimiser data
    with _REPLAY_LOCK:
        mapping = _load_replays()
        old = mapping.get(imported_id)
        if old is not None:
            m = load_meta(old) if _is_cockpit_rid(old) else None
            if m is not None and m.get("status") != "failed":
                return {"id": old}
            # stale / failed replay: forget it so this click retries
            del mapping[imported_id]
            _save_replays(mapping)
        rec = importer.get_imported(imported_id)
        if rec is None:
            return {"error": "imported run not found", "errors": [f"no imported run {imported_id}"],
                    "not_found": True}
        try:
            form = _replay_form(rec, imported_id)
            extra_warns = _replay_energy_warnings(form)
            res = submit(form, ai_validation=True, extra_meta={"replay_of": imported_id},
                         energy_tol=REPLAY_ENERGY_TOL, extra_warnings=extra_warns)
        except (KeyError, ValueError, TypeError, IndexError, ZeroDivisionError) as e:
            return {"error": "cannot replay this run", "errors": [f"{type(e).__name__}: {e}"]}
        if not isinstance(res, dict) or not res.get("id"):
            res = res if isinstance(res, dict) else {}
            return {"error": res.get("error") or "design violates rules",
                    "errors": list(res.get("errors") or [])}
        rid = res["id"]
        m = load_meta(rid)
        if m is not None and m.get("status") == "failed":
            # job already failed (it could not unregister itself while we held the lock)
            return {"id": rid}
        mapping[imported_id] = rid
        _save_replays(mapping)
        return {"id": rid}
