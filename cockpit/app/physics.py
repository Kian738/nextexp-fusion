"""Physics feasibility screen for MULTI-IFE laser-direct-drive solid-DT designs.

Implements advisory pre-run rules A1-A22 (plus material rule MAT-C) and
post-run rules B1-B10 from app/PHYSICS_RULES.md for the Marvel Fusion
MULTI-IFE m150304 hackathon brief.

The screen is deliberately conservative about laser-plasma instability (LPI)
because MULTI-IFE does not model TPD, SRS, SBS, CBET, hot electrons, imprint or
hydrodynamic instability growth.

Findings are advisory and never block a run.

Levels
------
"impossible"
    Violates a brief/toolkit rule before a run, or enters a not-credible regime
    after a run. The latter means the 1D result exists but should not be trusted.
"warning"
    Outside a published or judgement threshold.
"info"
    Context, technology-readiness notes, or derate hints.

An OK rule produces no finding.

Each finding is a dict:
    {"level", "id", "title", "detail", "source"}

All public functions are fail-safe: they return findings and never raise.
"""
from __future__ import annotations

import math

IMPOSSIBLE, WARNING, INFO = "impossible", "warning", "info"
_ORDER = {IMPOSSIBLE: 0, WARNING: 1, INFO: 2}

# Hackathon slots and densities.
SLOTS_MJ = {351: 1.0, 527: 1.5, 1053: 2.0}
RHO = {"Be": 1.85, "Al": 2.70}  # g/cm^3. Ablators run by the cockpit runner.
RHO_C_GRAPHITE = 2.0  # g/cm^3. Graphite-like Carbon (MULTI's distributed C tables), allowed per team/mentor note.
RHO_DT = 0.225  # g/cm^3
NIF_APERTURE_CM2 = 192.0 * 37.0**2  # Approximate NIF beam/aperture area used only for fluence context.

# Thresholds. Values called judgement in PHYSICS_RULES.md are not hard physical
# limits; they are intended as conservative guard rails for credibility.
LIMITS = {
    "P_max_TW": 330.0,
    "E_tol": 0.01,
    "dt_min_ns": 0.1,
    "t_window_ns": 15.0,
    "max_table": 100,
    "I_code_max": 1e16,
    "Ilam2_info": 1e14,
    "Ilam2_warn": 5e14,
    "Ilam2_np": 1e15,
    # Per wavelength: (info, warning, not-possible/not-credible) in W/cm^2.
    "I_caps": {
        351: (3.5e14, 1e15, 3e15),
        527: (None, 2e14, 1e15),
        1053: (None, 1e14, 5e14),
    },
    "I_fluxlim": {351: 1e15, 527: 2e14, 1053: 1e13},
    "Pabl_warn": 150.0,
    "Pabl_np": 300.0,
    "rise_warn_ns": 0.4,
    "rise_np_ns": 0.1,
    "contrast_warn": 275.0,
    "contrast_np": 1000.0,
    "fluence_warn": 8.0,
    "fluence_np": 12.0,
    "Be_max_um": 170.0,
    "Be_min_um": 7.0,
    "Al_warn_um": 50.0,
    "C_hdc_rho": 3.0,
    "R_DT_np_um": 5000.0,
    "R0_info_um": 1000.0,
    "abl_cell_um": 0.15,
    "n_dt": 400,
    "q_lo": 1.0 / 3.0,
    "q_hi": 3.0,
    "eta_hydro": 0.05,
    "alpha1_lo": 1.0,
    "alpha1_hi": 5.0,
    # Post-run.
    "CR_warn": 16.0,
    "CR_nc": 30.0,
    "v_warn": 400.0,
    "v_nc": 500.0,
    "EF_warn": 0.10,
    "EF_np": 0.25,
    "tpk_frac_warn": 0.9,
    "t_sim_ns": 100.0,
    "coast_info": 30.0,
    "zone_warn": 0.05,
    "zone_nc": 0.10,
    "spike_info": 1.5,
    "S_ratio_hi": 2.0,
    "S_ratio_lo": 0.5,
    "realism": 0.8,
}

S = {
    "brief": "Hackathon brief: fixed slots, P≤330 TW, 0-15 ns pulse table, Δt≥0.1 ns, full-energy scoring run",
    "toolkit": "Supplied MULTI-IFE runner: pulse table array length 100; material blocks provided for DT+Be or DT+Al",
    "carbon": "Team decision pending mentor confirmation (see SUBMISSION.md): graphite-like Carbon ~2.0 g/cc using "
    "MULTI's distributed Carbon tables (EOS entry labelled DLC) is allowed; HDC (diamond, ~3.5 g/cc) is not",
    "multi": "Ramis & Meyer-ter-Vehn, Comput. Phys. Commun. 203, 226 (2016): MULTI-IFE intended below ~1e16 W/cm²",
    "env1d": "LLE/OMEGA 1D-credible envelope: CR≈16, v≈400 km/s, Iλ²≈1e14 W·µm²/cm²",
    "lpi_scaling": "Parametric laser-plasma instabilities scale primarily with Iλ²; MULTI-IFE has no LPI model",
    "llnl1um": "LLNL 1 µm direct-drive experiments: hot electrons and low absorption become serious above ~5e14 W/cm²",
    "tpd_ceiling": "Direct-drive 351 nm experiments: hot-electron onset ~few 1e14 W/cm²; TPD/preheat ceiling ~1e15 W/cm²",
    "cbet": "Direct drive: CBET is important at NIF/OMEGA-scale intensities and is not modelled here",
    "transm527": "2ω direct-drive data: good transmission near/below 2e14 W/cm², strong degradation approaching 1e15 W/cm²",
    "abs1053": "1ω data on Be/Al: low absorption and hot-electron fractions already problematic around 1e14 W/cm²",
    "pabl": "Standard direct-drive scaling P_abl≈40(I15/λµm)^(2/3) Mbar; >300 Mbar requires non-collisional/hot-electron physics",
    "fluxlim": "Nonlocal transport studies: f=0.06 is not wavelength-universal; 1ω fits require much larger effective limiter",
    "pulsegen": "NIF pulse shaping: ~100 ps edge capability, ~400 ps internal rise is a practical shaping scale",
    "contrast": "NIF-class pulse shaping: contrast around 275:1 specified; >300:1 demonstrated but extreme",
    "optics": "NIF final-optics fluence context: mean ~8 J/cm² and local ~12 J/cm² are practical 3ω caution levels",
    "be_fab": "ICF Be coating literature: roughly 7-170 µm demonstrated; thick Be has cracking/delamination risk",
    "al_midz": "Mid-Z ablators radiate and preheat fuel; practical designs usually use low-Z shields not allowed here",
    "dt_solid": "ICF-grade solid DT spheres of ~mm radius are not demonstrated; solid H pellets exist only at MFE-grade tolerances",
    "be_capsule": "NIF Be capsule reference scale is about a 2 mm diameter capsule",
    "zoning": "Fine Lagrangian zoning is required; coarse ablation-zone cells overpredict ablation pressure",
    "adiabat": "Adiabat α=P[Mbar]/(2.2ρ^(5/3)); compression-energy floor derived from Fermi pressure scaling",
    "omega_cr": "OMEGA direct-drive comparisons: good 1D agreement only at modest convergence; cryogenic low-adiabat shots fall below 1D",
    "spike": "Kidder solid-sphere compression can produce a narrow central density spike not representative of 50%-mass ρR",
    "velocity": "Direct-drive ignition-scale designs typically use implosion velocities around 400 km/s",
    "derived": "Derived arithmetic from the brief and standard spherical formulas",
    "realism": "Nonlocal transport and CBET are absent; real ρR is expected to be substantially below optimistic 1D values",
}


# ---------------------------------------------------------------------------
# General helpers
# ---------------------------------------------------------------------------
def _get(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _first_present(mapping, *keys):
    for key in keys:
        if isinstance(mapping, dict) and key in mapping:
            return mapping.get(key)
    return None


def _f(x):
    """Return a finite float, or None. Rejects None, bool, NaN and inf."""
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _sci(x, d=2):
    """Compact scientific notation: 3.20e15 instead of 3.20e+15."""
    try:
        s = f"{float(x):.{d}e}"
        m, e = s.split("e")
        return f"{m}e{int(e)}"
    except (TypeError, ValueError, OverflowError):
        return str(x)


def _finding(level, rid, title, detail, source):
    return {
        "level": str(level),
        "id": str(rid),
        "title": str(title),
        "detail": str(detail),
        "source": str(source),
    }


def _sorted(out):
    return sorted(out, key=lambda f: _ORDER.get(f.get("level"), 3))


def _is_carbon(m):
    """True for the Carbon material key ('C'; also tolerates 'carbon'/'graphite')."""
    return isinstance(m, str) and m.strip().lower() in ("c", "carbon", "graphite")


def _layer_density(layer):
    """Optional per-layer density in g/cm³, or None if not given."""
    try:
        if isinstance(layer, dict):
            for key in ("density_g_cc", "rho_g_cc", "density", "rho"):
                if key in layer:
                    return _f(layer.get(key))
            return None
        if isinstance(layer, (list, tuple)) and len(layer) >= 3:
            return _f(layer[2])
    except (TypeError, IndexError, KeyError):
        return None
    return None


def _layers(d):
    out = []
    for layer in (_get(d, "layers", None) or []):
        m, th = None, None
        try:
            if isinstance(layer, dict):
                m = layer.get("material")
                th = layer.get("thickness_um")
            else:
                m, th = layer[0], layer[1]
        except (TypeError, IndexError, KeyError):
            pass
        out.append((str(m) if m is not None else "?", _f(th)))
    return out


def _layer_rhos(d):
    """List of (material, density_g_cc or None) aligned with _layers(d)."""
    out = []
    for layer in (_get(d, "layers", None) or []):
        m = None
        try:
            if isinstance(layer, dict):
                m = layer.get("material")
            else:
                m = layer[0]
        except (TypeError, IndexError, KeyError):
            pass
        out.append((str(m) if m is not None else "?", _layer_density(layer)))
    return out


def _pulse(d):
    t, pwr, ok = [], [], True
    for point in (_get(d, "pulse", None) or []):
        try:
            if isinstance(point, dict):
                a = _f(point.get("t_ns", point.get("t")))
                b = _f(point.get("P_TW", point.get("p_TW", point.get("P", point.get("power_TW")))))
            else:
                a, b = _f(point[0]), _f(point[1])
        except (TypeError, IndexError, KeyError):
            a, b = None, None
        if a is None or b is None:
            ok = False
            continue
        t.append(a)
        pwr.append(b)
    return t, pwr, ok


def _wavelength(d):
    w = _f(_get(d, "wavelength_nm", None))
    return int(round(w)) if w is not None else None


def pulse_energy_kJ(t, pwr):
    """Trapezoid on a linear table. TW·ns = kJ exactly."""
    if len(t) != len(pwr) or len(t) < 2:
        return 0.0
    return sum(0.5 * (pwr[i] + pwr[i + 1]) * (t[i + 1] - t[i]) for i in range(len(t) - 1))


def rise_time_10_90(t, pwr):
    """10-90% time of the final rise to the first global maximum, or None."""
    if len(pwr) < 2 or len(t) != len(pwr):
        return None
    pmax = max(pwr)
    if pmax <= 0:
        return None
    ipk = pwr.index(pmax)
    if ipk <= 0:
        return None

    lo, hi = 0.1 * pmax, 0.9 * pmax
    cands = [i for i in range(ipk) if pwr[i] <= lo]
    if not cands:
        return None

    i = cands[-1]
    if i + 1 >= len(pwr):
        return None
    dp = pwr[i + 1] - pwr[i]
    if dp <= 0:
        return None
    t10 = t[i] + (lo - pwr[i]) / dp * (t[i + 1] - t[i])

    for k in range(i, ipk):
        dp = pwr[k + 1] - pwr[k]
        if pwr[k + 1] >= hi and dp > 0:
            t90 = t[k] + (hi - pwr[k]) / dp * (t[k + 1] - t[k])
            return max(t90 - t10, 0.0)
    return None


def p_abl_mbar(I, lam_um):
    """Direct-drive ablation-pressure estimate, Mbar."""
    if I is None or lam_um is None or I <= 0 or lam_um <= 0:
        return 0.0
    return 40.0 * (I / 1e15 / lam_um) ** (2.0 / 3.0)


def dt_mass_mg(R_DT_um):
    """Solid DT mass in mg for R in µm and ρ=0.225 g/cm³."""
    if R_DT_um is None or R_DT_um <= 0:
        return 0.0
    return 4.0 / 3.0 * math.pi * (R_DT_um * 1e-4) ** 3 * RHO_DT * 1e3


def _zoning(z):
    """Normalise a zoning dict into {mode,n_dt,abl_dx_um,texit_ns}; None if unknown."""
    if not isinstance(z, dict):
        return None

    mode = str(z.get("mode") or "coarse")
    if mode == "scoring":
        return {"mode": "scoring", "n_dt": 400, "abl_dx_um": 0.15, "texit_ns": 100.0}

    if mode == "custom":
        n = _f(z.get("n_dt"))
        a = _f(z.get("abl_dx_um"))
        te = _f(z.get("texit_ns"))
        return {
            "mode": "custom",
            "n_dt": int(n) if n is not None and n > 0 else 100,
            "abl_dx_um": a if a is not None and a > 0 else 0.6,
            "texit_ns": te if te is not None and te > 0 else 30.0,
        }

    return {"mode": "coarse", "n_dt": 100, "abl_dx_um": 0.6, "texit_ns": 30.0}


def _pulse_end_ns(d):
    t, pwr, _ok = _pulse(d)
    last = None
    for tt, pp in zip(t, pwr):
        if pp > 0:
            last = tt
    if last is None and t:
        last = t[-1]
    return last


# ---------------------------------------------------------------------------
# Pre-run checks A1-A22
# ---------------------------------------------------------------------------
def assess_design(d, zoning=None) -> list:
    """Return advisory pre-run physics findings for a core.Design-like object."""
    out = []
    try:
        _pre(d, zoning, out)
    except Exception as e:  # noqa: BLE001 - fail-safe public API
        out.append(
            _finding(
                INFO,
                "X0",
                "Physics screen incomplete",
                f"internal error while evaluating the rules: {type(e).__name__}: {e}",
                "app/physics.py",
            )
        )
    return _sorted(out)


def _pre(d, zoning, out):
    L = LIMITS

    def add(lv, rid, title, detail, src):
        out.append(_finding(lv, rid, title, detail, src))

    # A1: slot.
    wl = _wavelength(d)
    E_slot = SLOTS_MJ[wl] * 1e3 if wl in SLOTS_MJ else None
    lam = wl / 1000.0 if wl is not None and wl > 0 else None
    if E_slot is None:
        add(
            IMPOSSIBLE,
            "A1",
            "Wavelength slot not allowed",
            f"λ = {wl} nm; allowed slots are 351 nm/1.0 MJ, 527 nm/1.5 MJ, 1053 nm/2.0 MJ",
            S["brief"],
        )

    # A2: pulse table.
    t, pwr, nums_ok = _pulse(d)
    bad = []
    if not nums_ok:
        bad.append("non-numeric pulse entries")
    if len(t) < 3:
        bad.append(f"{len(t)} point(s), need ≥ 3")
    if len(t) > L["max_table"]:
        bad.append(f"{len(t)} point(s), runner/MULTI table limit is {L['max_table']}")
    if t:
        if abs(t[0]) > 1e-12:
            bad.append(f"first time is {t[0]:.6g} ns, but the table must start at t=0")
        if t[-1] > L["t_window_ns"] + 1e-9:
            bad.append(f"last time is {t[-1]:.6g} ns > {L['t_window_ns']:.0f} ns")
        if pwr and (pwr[0] != 0 or pwr[-1] != 0):
            bad.append(f"P(first)={pwr[0]:g} TW and P(last)={pwr[-1]:g} TW; both must be 0")
        if pwr and min(pwr) < 0:
            bad.append(f"negative power ({min(pwr):g} TW)")
    dts = [t[i + 1] - t[i] for i in range(len(t) - 1)]
    if dts and min(dts) < L["dt_min_ns"] - 1e-9:
        bad.append(f"minimum point spacing {min(dts):.6g} ns < {L['dt_min_ns']} ns, or times are not increasing")
    if bad:
        add(
            IMPOSSIBLE,
            "A2",
            "Pulse table violates the brief/toolkit",
            "; ".join(bad)
            + ". Rule: t=0 start, t≤15 ns, P=0 at both ends, P≥0, Δt≥0.1 ns, ≤100 table points",
            S["brief"] + "; " + S["toolkit"],
        )
    if len(pwr) > 2 and any(p == 0 for p in pwr[1:-1]):
        n0 = sum(1 for p in pwr[1:-1] if p == 0)
        add(WARNING, "A2", "Laser-off gap inside the pulse", f"{n0} interior point(s) with P=0", S["brief"])

    pulse_ok = len(t) >= 2 and len(t) == len(pwr) and all(x > 0 for x in dts)
    pmax = max(pwr) if pwr else 0.0
    E_kJ = pulse_energy_kJ(t, pwr) if pulse_ok else None

    # A3: peak power.
    if pwr and pmax > L["P_max_TW"] + 1e-9:
        add(
            IMPOSSIBLE,
            "A3",
            "Peak power above the 330 TW cap",
            f"P_max = {pmax:.1f} TW > {L['P_max_TW']:.0f} TW",
            S["brief"],
        )

    # A4: pulse energy.
    if E_kJ is not None and E_slot:
        if E_kJ <= 0:
            add(IMPOSSIBLE, "A4", "Pulse delivers no energy", f"E_pulse={E_kJ:.3g} kJ", S["brief"])
        else:
            dev = E_kJ / E_slot - 1.0
            if dev > L["E_tol"]:
                add(
                    IMPOSSIBLE,
                    "A4",
                    "Pulse energy exceeds the slot budget",
                    f"E_pulse={E_kJ:.1f} kJ vs {E_slot:.0f} kJ ({dev:+.2%}, advisory tolerance {L['E_tol']:.0%})",
                    S["brief"],
                )
            elif abs(dev) > L["E_tol"]:
                add(
                    WARNING,
                    "A4",
                    "Pulse energy below the slot budget",
                    f"E_pulse={E_kJ:.1f} kJ vs {E_slot:.0f} kJ ({dev:+.2%}); score comparisons assume full delivered energy",
                    S["brief"],
                )

    # A5 / MAT-C: materials.
    layers = _layers(d)
    mats = {m for m, _th in layers}
    has_be = "Be" in mats
    has_al = "Al" in mats
    has_c = any(_is_carbon(m) for m in mats)
    unknown = sorted(m for m in mats if m not in RHO and not _is_carbon(m))
    if unknown:
        add(
            IMPOSSIBLE,
            "A5",
            "Ablator material not allowed",
            f"material(s): {', '.join(unknown)}. Allowed ablators are Be, Al and graphite-like Carbon (C, ~2.0 g/cc).",
            S["brief"] + "; " + S["toolkit"] + "; " + S["carbon"],
        )
    if has_be and (has_al or has_c):
        others = " and ".join(x for x, present in (("Al", has_al), ("C", has_c)) if present)
        add(
            IMPOSSIBLE,
            "A5",
            f"Be combined with {others}",
            f"Be cannot be combined with {others}: they use different opacity-table groups; "
            "the brief forbids mixing them in one design",
            S["brief"],
        )
    if has_c:
        c_ok_layers = 0
        for i, (m, rho) in enumerate(_layer_rhos(d)):
            if not _is_carbon(m):
                continue
            if rho is not None and rho >= L["C_hdc_rho"]:
                add(
                    IMPOSSIBLE,
                    "MAT-C",
                    "Carbon at diamond-like density (HDC) not allowed",
                    f"layer {i + 1} (C) density={rho:.3g} g/cm³ ≥ {L['C_hdc_rho']:.1f} g/cm³; "
                    f"HDC (~3.5 g/cm³) is not allowed, only graphite-like Carbon (~{RHO_C_GRAPHITE:.1f} g/cm³)",
                    S["carbon"],
                )
            else:
                c_ok_layers += 1
        if c_ok_layers:
            add(
                INFO,
                "MAT-C",
                "Carbon ablator (graphite-like, ~2.0 g/cc)",
                "Carbon at ~2.0 g/cc (graphite-like): allowed per team/mentor note, not HDC; "
                "the cockpit runner itself only runs Be/Al - use the optimiser backend",
                S["carbon"],
            )

    # A6: dimensions.
    r_dt = _f(_get(d, "r_dt_um", None))
    geom_bad = []
    if r_dt is None or r_dt <= 0:
        geom_bad.append(f"R_DT={r_dt} µm")
    for i, (m, th) in enumerate(layers):
        if th is None or th <= 0:
            geom_bad.append(f"layer {i + 1} ({m}) thickness={th} µm")
    geom_ok = not geom_bad
    if not geom_ok:
        add(
            IMPOSSIBLE,
            "A6",
            "Non-positive dimension",
            "; ".join(geom_bad) + "; all radii and thicknesses must be >0",
            S["brief"],
        )
    R0 = (r_dt + sum(th for _m, th in layers if th is not None)) if geom_ok else None

    # A7-A11: intensity family.
    I = None
    if geom_ok and R0 and R0 > 0 and pmax > 0:
        I = pmax * 1e12 / (4.0 * math.pi * (R0 * 1e-4) ** 2)
        if I > L["I_code_max"]:
            add(
                IMPOSSIBLE,
                "A7",
                "Intensity beyond MULTI-IFE validity",
                f"I_max=P_max/(4πR0²)={_sci(I)} W/cm² > {_sci(L['I_code_max'], 0)} W/cm² (R0={R0:.1f} µm)",
                S["multi"],
            )

        if lam:
            il2 = I * lam**2
            if il2 >= L["Ilam2_np"]:
                add(
                    IMPOSSIBLE,
                    "A8",
                    "Iλ² beyond the brief's aggressive limit",
                    f"Iλ²={_sci(il2)} W·µm²/cm² ≥ {_sci(L['Ilam2_np'], 0)}; MULTI-IFE has no LPI model",
                    S["brief"] + "; " + S["lpi_scaling"],
                )
            elif il2 > L["Ilam2_warn"]:
                add(
                    WARNING,
                    "A8",
                    "High Iλ² (LPI/hot-electron risk)",
                    f"Iλ²={_sci(il2)} W·µm²/cm² > {_sci(L['Ilam2_warn'], 0)}; judgement warning",
                    S["llnl1um"],
                )
            elif il2 > L["Ilam2_info"]:
                add(
                    INFO,
                    "A8",
                    "Iλ² outside the 1D-credible envelope",
                    f"Iλ²={_sci(il2)} W·µm²/cm² > {_sci(L['Ilam2_info'], 0)}",
                    S["env1d"],
                )

            if wl in L["I_caps"]:
                ci, cw, cn = L["I_caps"][wl]

                def r0min(cap):
                    return math.sqrt(pmax * 1e12 / (4.0 * math.pi * cap)) * 1e4

                src = {351: S["tpd_ceiling"], 527: S["transm527"], 1053: S["abs1053"]}[wl]
                base = f"I_max={_sci(I)} W/cm² at R0={R0:.1f} µm and P_max={pmax:.1f} TW"
                if I > cn:
                    add(
                        IMPOSSIBLE,
                        "A9",
                        f"Intensity beyond the {wl} nm LPI/absorption limit",
                        f"{base}; > {_sci(cn, 0)} W/cm². At this P_max needs R0≥{r0min(cn):.0f} µm, "
                        f"or at this R0 needs P_max≤{cn * 4.0 * math.pi * (R0 * 1e-4) ** 2 / 1e12:.0f} TW",
                        src,
                    )
                elif I > cw:
                    add(
                        WARNING,
                        "A9",
                        f"Intensity above the {wl} nm warning level",
                        f"{base}; > {_sci(cw, 0)} W/cm². R0≥{r0min(cw):.0f} µm would stay below this warning at the same P_max",
                        src,
                    )
                elif ci is not None and I > ci:
                    add(INFO, "A9", "Intensity above measured hot-electron onset", f"{base}; > {_sci(ci, 1)} W/cm²", src)

                pa = p_abl_mbar(I, lam)
                if pa > L["Pabl_np"]:
                    add(
                        IMPOSSIBLE,
                        "A10",
                        "Ablation pressure requires physics not in MULTI-IFE",
                        f"P_abl≈40(I15/λ)^(2/3)={pa:.0f} Mbar > {L['Pabl_np']:.0f} Mbar; "
                        "this regime is associated with hot-electron/non-collisional effects",
                        S["pabl"],
                    )
                elif pa > L["Pabl_warn"]:
                    add(
                        WARNING,
                        "A10",
                        "Ablation pressure above the collisional comfort range",
                        f"P_abl≈{pa:.0f} Mbar > {L['Pabl_warn']:.0f} Mbar; collisional-only 1D coupling is optimistic",
                        S["pabl"],
                    )

                fl = L["I_fluxlim"][wl]
                if I > fl:
                    add(
                        WARNING,
                        "A11",
                        "Flux limiter f=0.06 outside its calibrated range",
                        f"I_max={_sci(I)} W/cm² > {_sci(fl, 0)} W/cm² at {wl} nm; nonlocal transport is wavelength dependent",
                        S["fluxlim"],
                    )

    # A12/A13: pulse-shape practicality.
    if pulse_ok and pmax > 0:
        tr = rise_time_10_90(t, pwr)
        if tr is not None:
            if tr < L["rise_np_ns"]:
                add(
                    IMPOSSIBLE,
                    "A12",
                    "Final rise faster than pulse-generator capability",
                    f"10-90% rise to P_max is {tr:.3f} ns < {L['rise_np_ns']} ns",
                    S["pulsegen"],
                )
            elif tr < L["rise_warn_ns"]:
                add(
                    WARNING,
                    "A12",
                    "Very fast final rise",
                    f"10-90% rise to P_max is {tr:.3f} ns < {L['rise_warn_ns']} ns",
                    S["pulsegen"],
                )

        ipk = pwr.index(pmax)
        pos = [p for p in pwr[1:ipk] if p > 0]
        if pos:
            c = pmax / min(pos)
            if c > L["contrast_np"]:
                add(
                    IMPOSSIBLE,
                    "A13",
                    "Peak/foot contrast not reproducible",
                    f"P_max/P_min={c:.0f}:1 > {L['contrast_np']:.0f}:1",
                    S["contrast"],
                )
            elif c > L["contrast_warn"]:
                add(
                    WARNING,
                    "A13",
                    "Peak/foot contrast above the 275:1 specification",
                    f"P_max/P_min={c:.0f}:1 > {L['contrast_warn']:.0f}:1",
                    S["contrast"],
                )

    # A14: optics fluence context.
    if E_kJ is not None and E_kJ > 0 and wl in (351, 527):
        F = E_kJ * 1e3 / NIF_APERTURE_CM2
        if F > L["fluence_np"]:
            add(
                IMPOSSIBLE,
                "A14",
                "Final-optics fluence beyond practical damage limit",
                f"F=E/(192×37² cm²)={F:.2f} J/cm² > {L['fluence_np']:.0f} J/cm²",
                S["optics"],
            )
        elif F > L["fluence_warn"]:
            add(
                WARNING,
                "A14",
                "High final-optics fluence",
                f"F={F:.2f} J/cm² > {L['fluence_warn']:.0f} J/cm² (NIF-aperture approximation)",
                S["optics"],
            )

    # A15/A16: fabrication and ablator material concerns.
    dBe = sum(th for m, th in layers if m == "Be" and th is not None and th > 0)
    dAl = sum(th for m, th in layers if m == "Al" and th is not None and th > 0)
    if dBe > 0:
        if dBe > L["Be_max_um"]:
            add(
                WARNING,
                "A15",
                "Be thicker than demonstrated coating range",
                f"total Be={dBe:.1f} µm > {L['Be_max_um']:.0f} µm",
                S["be_fab"],
            )
        elif dBe < L["Be_min_um"]:
            add(
                WARNING,
                "A15",
                "Be thinner than demonstrated coating range",
                f"total Be={dBe:.1f} µm < {L['Be_min_um']:.0f} µm",
                S["be_fab"],
            )
    if dAl > 0:
        detail = (
            f"total Al={dAl:.1f} µm; mid-Z radiative preheat is a concern and the brief does not allow adding a low-Z CH shield"
        )
        if dAl > L["Al_warn_um"]:
            detail += f"; thick Al > {L['Al_warn_um']:.0f} µm"
        add(WARNING, "A16", "Al ablator: radiative-preheat and fabrication risk", detail, S["al_midz"])

    # A17/A18: target technology readiness.
    if r_dt is not None and r_dt > 0:
        if r_dt > L["R_DT_np_um"]:
            add(
                IMPOSSIBLE,
                "A17",
                "DT sphere larger than demonstrated solid-pellet scale",
                f"R_DT={r_dt:.0f} µm > {L['R_DT_np_um']:.0f} µm",
                S["dt_solid"],
            )
        else:
            add(
                INFO,
                "A17",
                "Solid DT sphere: ICF-grade fabrication undemonstrated",
                f"R_DT={r_dt:.0f} µm; this is a technology-readiness risk rather than a physics no-go",
                S["dt_solid"],
            )
    if R0 is not None and R0 > L["R0_info_um"]:
        add(
            INFO,
            "A18",
            "Outer target radius exceeds demonstrated Be-capsule reference scale",
            f"R0={R0:.0f} µm > {L['R0_info_um']:.0f} µm",
            S["be_capsule"],
        )

    # A19/A20: zoning.
    zg = _zoning(zoning)
    if zg is not None and zg["mode"] != "scoring":
        if not (zg["n_dt"] == L["n_dt"] and zg["abl_dx_um"] <= L["abl_cell_um"] + 1e-12):
            add(
                INFO,
                "A19",
                "Exploration zoning differs from the jury grid",
                f"{zg['n_dt']} DT cells, ablator Δr={zg['abl_dx_um']:g} µm; jury scoring uses "
                f"{L['n_dt']} uniform DT cells and Δr_abl≤{L['abl_cell_um']} µm",
                S["brief"],
            )
    if geom_ok and layers and layers[0][0] in RHO and r_dt:
        grid = zg if zg is not None else {"mode": "scoring", "n_dt": L["n_dt"], "abl_dx_um": L["abl_cell_um"]}
        n_dt = grid["n_dt"]
        dx = grid["abl_dx_um"]
        inner_th = layers[0][1]
        dx_eff = min(dx, inner_th) if inner_th else dx
        if n_dt > 0 and dx_eff > 0:
            q = RHO_DT * (r_dt / n_dt) / (RHO[layers[0][0]] * dx_eff)
            if not (L["q_lo"] <= q <= L["q_hi"]):
                add(
                    WARNING,
                    "A20",
                    "Large cell-mass jump at the DT/ablator interface",
                    f"q=ρ_DT·Δr_DT/(ρ_abl·Δr_abl)={q:.2f} on the {grid['mode']} grid; judgement range is 1/3≤q≤3",
                    S["zoning"],
                )

    # A21: energy headroom.
    M = dt_mass_mg(r_dt)
    E_use = E_kJ if (E_kJ is not None and E_kJ > 0) else E_slot
    if M > 0 and E_use and E_use > 0:
        rho_b = (L["eta_hydro"] * E_use / (0.33 * M)) ** 1.5
        cr_b = (rho_b / RHO_DT) ** (1.0 / 3.0) if rho_b > 0 else 0.0
        add(
            INFO,
            "A21",
            "Energy headroom (α=1 density bound)",
            f"ρ_max≈(ηE/(0.33M_DT))^1.5={rho_b:.3g} g/cm³ (CR≈{cr_b:.1f}) with η={L['eta_hydro']:.0%}, "
            f"E={E_use:.0f} kJ, M_DT={M:.3f} mg",
            S["adiabat"],
        )

    # A22: first-shock adiabat estimate.
    if geom_ok and lam and R0 and R0 > 0 and len(pwr) > 1:
        p1 = next((p for p in pwr[1:] if p > 0), None)
        if p1:
            I1 = p1 * 1e12 / (4.0 * math.pi * (R0 * 1e-4) ** 2)
            pa1 = p_abl_mbar(I1, lam)
            a1 = pa1 / 1.85
            if a1 < L["alpha1_lo"] or a1 > L["alpha1_hi"]:
                add(
                    INFO,
                    "A22",
                    "First-shock adiabat estimate outside 1-5",
                    f"first positive power={p1:.3g} TW gives I≈{_sci(I1)} W/cm², P_abl≈{pa1:.2f} Mbar, "
                    f"α₁≈P/1.85={a1:.2f}; order-of-magnitude only",
                    S["adiabat"],
                )


# ---------------------------------------------------------------------------
# Post-run checks B1-B10
# ---------------------------------------------------------------------------
def assess_result(d, result, zoning=None, score_design=None) -> list:
    """Return advisory post-run credibility findings.

    `result` may be a core.Result dict/asdict or a UI meta["result"] dict.
    """
    out = []
    try:
        _post(d, result if isinstance(result, dict) else {}, zoning, score_design, out)
    except Exception as e:  # noqa: BLE001 - fail-safe public API
        out.append(
            _finding(
                INFO,
                "X1",
                "Post-run physics screen incomplete",
                f"internal error while evaluating the rules: {type(e).__name__}: {e}",
                "app/physics.py",
            )
        )
    return _sorted(out)


def _post(d, r, zoning, score_design, out):
    L = LIMITS

    def add(lv, rid, title, detail, src):
        out.append(_finding(lv, rid, title, detail, src))

    wl = _wavelength(d)
    E_slot = SLOTS_MJ[wl] * 1e3 if wl in SLOTS_MJ else None
    r_dt = _f(_get(d, "r_dt_um", None))

    score = _f(_first_present(r, "score_g_cm2", "score"))
    t_peak = _f(_first_present(r, "t_peak_ns"))
    r_peak = _f(_first_present(r, "r_peak_um"))
    mf = _f(_first_present(r, "mass_frac", "mass_fraction"))
    rho_pk = _f(_first_present(r, "rho_max_g_cc", "rho_peak_g_cc", "rho_max"))
    v_imp = _f(_first_present(r, "v_imp_kms", "v_imp_km_s", "implosion_velocity_kms"))
    laser_mj = _f(_first_present(r, "laser_MJ_reported", "laser_mj", "laser_MJ"))
    E_rep = laser_mj * 1e3 if laser_mj is not None and laser_mj > 0 else None
    f_abs = _f(_first_present(r, "f_abs", "absorbed_fraction", "abs_frac"))

    if score is None or score <= 0:
        add(
            INFO,
            "B0",
            "No positive score: post-run checks limited",
            "the run produced no positive ρR score, or no score was supplied",
            S["brief"],
        )

    # B1: reported energy.
    if E_slot:
        if E_rep is None:
            add(INFO, "B1", "Laser energy not reported by MULTI", f"cannot compare with {E_slot:.0f} kJ slot", S["brief"])
        else:
            dev = E_rep / E_slot - 1.0
            if dev > L["E_tol"]:
                add(
                    IMPOSSIBLE,
                    "B1",
                    "Reported laser energy exceeds the budget",
                    f"E_reported={E_rep:.1f} kJ vs {E_slot:.0f} kJ ({dev:+.2%})",
                    S["brief"],
                )
            elif abs(dev) > L["E_tol"]:
                add(
                    WARNING,
                    "B1",
                    "Reported laser energy differs from the budget",
                    f"E_reported={E_rep:.1f} kJ vs {E_slot:.0f} kJ ({dev:+.2%})",
                    S["brief"],
                )

    # B2: absorbed fraction if available.
    if f_abs is not None:
        if wl == 1053 and f_abs > 0.6:
            add(
                WARNING,
                "B2",
                "Suspiciously high 1ω absorption",
                f"absorbed fraction={f_abs:.2f}; flat-target 1ω Be/Al data are ~0.32-0.39 at 1e14 W/cm²",
                S["abs1053"],
            )
        else:
            add(
                INFO,
                "B2",
                "Absorbed fraction reported",
                f"absorbed fraction={f_abs:.2f}; CBET and LPI losses are not modelled by MULTI-IFE",
                S["cbet"],
            )

    # B3: geometric convergence of the scored DT mass shell.
    CR = None
    mf_eff = None
    if r_dt and r_dt > 0 and r_peak and r_peak > 0:
        if mf is not None and 0 < mf <= 1.0001:
            mf_eff = min(mf, 1.0)
            CR = r_dt * mf_eff ** (1.0 / 3.0) / r_peak
            how = f"CR_shell=R_DT·m^(1/3)/R_score={r_dt:.0f}·{mf_eff:.3f}^(1/3)/{r_peak:.2f}"
        else:
            CR = r_dt / r_peak
            how = f"CR≈R_DT/R_score={r_dt:.0f}/{r_peak:.2f} (mass fraction unavailable)"
        if CR > L["CR_nc"]:
            add(
                IMPOSSIBLE,
                "B3",
                "Convergence ratio not credible in 1D",
                f"{how}={CR:.1f} > {L['CR_nc']:.0f}; judgement not-credible threshold",
                S["omega_cr"],
            )
        elif CR > L["CR_warn"]:
            add(
                WARNING,
                "B3",
                "Convergence ratio beyond the 1D-credible envelope",
                f"{how}={CR:.1f} > {L['CR_warn']:.0f}",
                S["omega_cr"],
            )

    # B4: peak-density equivalent convergence and spike index.
    if rho_pk is not None and rho_pk > 0:
        CRr = (rho_pk / RHO_DT) ** (1.0 / 3.0)
        spike = CRr / CR if CR else None
        sp_txt = f"; spike index CRρ/CR={spike:.2f}" if spike is not None else ""
        if CRr > L["CR_nc"]:
            add(
                IMPOSSIBLE,
                "B4",
                "Peak density not credible in 1D",
                f"ρ_max={rho_pk:.4g} g/cm³ → CRρ=(ρ/0.225)^(1/3)={CRr:.1f} > {L['CR_nc']:.0f}{sp_txt}",
                S["spike"],
            )
        elif CRr > L["CR_warn"]:
            add(
                WARNING,
                "B4",
                "Peak density beyond the 1D-credible envelope",
                f"ρ_max={rho_pk:.4g} g/cm³ → CRρ={CRr:.1f} > {L['CR_warn']:.0f}{sp_txt}",
                S["spike"],
            )
        elif spike is not None and spike > L["spike_info"]:
            add(
                INFO,
                "B4",
                "Central density spike",
                f"CRρ={CRr:.1f} vs scored-shell CR={CR:.1f}; spike index={spike:.2f} > {L['spike_info']}",
                S["spike"],
            )

    # B5: implosion velocity.
    if v_imp is not None:
        v = abs(v_imp)
        if v > L["v_nc"]:
            add(
                IMPOSSIBLE,
                "B5",
                "Implosion velocity not credible",
                f"|v_imp|={v:.0f} km/s > {L['v_nc']:.0f} km/s",
                S["velocity"],
            )
        elif v > L["v_warn"]:
            add(
                WARNING,
                "B5",
                "Implosion velocity above 400 km/s",
                f"|v_imp|={v:.0f} km/s > {L['v_warn']:.0f} km/s",
                S["velocity"],
            )

    # B6: compression-energy floor.
    M = dt_mass_mg(r_dt)
    E_ref = E_rep if E_rep else E_slot
    if CR and M > 0 and E_ref and E_ref > 0:
        EF = 0.122 * M * CR**2
        ratio = EF / E_ref
        txt = f"E_F=0.122·M_DT·CR²=0.122·{M:.3f} mg·{CR:.1f}²={EF:.1f} kJ = {ratio:.1%} of {E_ref:.0f} kJ laser"
        if ratio > L["EF_np"]:
            add(
                IMPOSSIBLE,
                "B6",
                "Compression energy exceeds plausible coupling",
                f"{txt} > {L['EF_np']:.0%}",
                S["adiabat"],
            )
        elif ratio > L["EF_warn"]:
            add(WARNING, "B6", "High compression-energy floor", f"{txt} > {L['EF_warn']:.0%}", S["adiabat"])

    # B7: timing.
    zg = _zoning(zoning)
    t_sim = zg["texit_ns"] if zg is not None else L["t_sim_ns"]
    full_run = zg is None or zg["mode"] == "scoring" or t_sim >= L["t_sim_ns"] - 1e-9
    t_end = _pulse_end_ns(d)
    if t_peak is not None and t_sim and t_sim > 0:
        if t_peak >= t_sim - 0.05:
            if full_run:
                add(
                    IMPOSSIBLE,
                    "B7",
                    "Score maximum at the end of the simulation",
                    f"t_peak={t_peak:.2f} ns at/near texit={t_sim:.0f} ns; the maximum is not converged",
                    S["brief"],
                )
            else:
                add(
                    WARNING,
                    "B7",
                    "Score still rising at the end of this exploration run",
                    f"t_peak={t_peak:.2f} ns at/near texit={t_sim:.0f} ns; jury scoring runs to 100 ns",
                    S["brief"],
                )
        elif t_peak > L["tpk_frac_warn"] * t_sim:
            add(
                WARNING,
                "B7",
                "Score maximum near the end of the simulation",
                f"t_peak={t_peak:.2f} ns > {L['tpk_frac_warn']:.0%} of texit={t_sim:.0f} ns",
                S["brief"],
            )
        elif t_end is not None and t_peak - t_end > L["coast_info"]:
            add(
                INFO,
                "B7",
                "Long coast after the laser ends",
                f"t_peak−t_laser_end={t_peak - t_end:.1f} ns > {L['coast_info']:.0f} ns",
                S["brief"],
            )

    # B8: zoning convergence.
    sd = _f(score_design)
    if score is not None and score > 0 and sd is not None:
        dz = abs(score - sd) / score
        if dz > L["zone_nc"]:
            add(
                IMPOSSIBLE,
                "B8",
                "Score not converged in zoning",
                f"|S−S_design|/S={dz:.1%} > {L['zone_nc']:.0%}",
                S["zoning"],
            )
        elif dz > L["zone_warn"]:
            add(
                WARNING,
                "B8",
                "Score sensitive to zoning",
                f"|S−S_design|/S={dz:.1%} > {L['zone_warn']:.0%}",
                S["zoning"],
            )

    # B9: profile check against a self-similarly compressed uniform sphere.
    if score is not None and score > 0 and CR and r_dt and r_dt > 0:
        # For a uniform sphere evaluated at the scored mass fraction m:
        # S = ρ0 R_DT CR^2 m^(1/3), where CR is the convergence of that mass shell.
        mfac = mf_eff ** (1.0 / 3.0) if mf_eff is not None else 1.0
        S_u = RHO_DT * (r_dt * 1e-4) * CR**2 * mfac
        if S_u > 0:
            ratio = score / S_u
            if ratio > L["S_ratio_hi"] or ratio < L["S_ratio_lo"]:
                add(
                    INFO,
                    "B9",
                    "Non-uniform compressed core",
                    f"S/S_uniform={score:.3f}/{S_u:.3f}={ratio:.2f}; uniform estimate is "
                    "ρ_DT0·R_DT[cm]·CR_shell²·m^(1/3)",
                    S["derived"],
                )

    # B10: realism derate.
    if score is not None and score > 0:
        add(
            INFO,
            "B10",
            "Realism derate",
            f"expect real ρR ≲ {L['realism']:.1f}·S ≈ {L['realism'] * score:.3f} g/cm² even before instability losses; "
            "CBET/LPI/hot-electron physics is absent from the 1D run",
            S["realism"],
        )
