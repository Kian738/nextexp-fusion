"""Challenge rules (Marvel Fusion brief). Pure stdlib: used by the real API AND the mock server.
validate(design_dict) -> {"ok", "energy_MJ", "peak_TW", "errors":[...], "warnings":[...]}
Units: t in ns, P in TW  ->  energy = integral P dt in TW*ns = kJ.
"""
WAVELENGTHS = {351: 1.0, 527: 1.5, 1053: 2.0}  # nm -> delivered energy budget (MJ), fixed
P_MAX_TW = 330.0
T_WINDOW_NS = (0.0, 15.0)
DT_MIN_NS = 0.1
ENERGY_TOL = 0.005  # relative; energy is "fixed", so must match budget

# name -> MULTI table + solid density (g/cc). CH and HDC are banned by the brief.
MATERIALS = {
    "Be": {"table": "Be", "rho": 1.85, "Z": 4, "A": 9.01},
    "Al": {"table": "Al", "rho": 2.70, "Z": 13, "A": 26.98},
    "C": {"table": "Carbon", "rho": 2.0, "Z": 6, "A": 12.01, "note": "graphite density; HDC (3.5) banned"},
    "W": {"table": "Tungsten2015", "rho": 19.3, "Z": 74, "A": 183.84},
}
BANNED = {"CH", "HDC", "Polystyrene", "CH2", "diamond"}
DT_RHO = 0.25  # cryogenic DT ice, g/cc
BOUNDS = {"dt_radius_um": (50.0, 5000.0), "thickness_um": (0.1, 1000.0)}


def pulse_energy_MJ(t, p):
    return sum((t[i + 1] - t[i]) * (p[i] + p[i + 1]) / 2 for i in range(len(t) - 1)) / 1000.0


def validate(d):
    E, W = [], []
    err = lambda f, r, m: E.append({"field": f, "rule": r, "msg": m})  # noqa: E731
    wl = d.get("wavelength_nm")
    if wl not in WAVELENGTHS:
        err("wavelength_nm", "fixed_wavelength", f"must be one of {sorted(WAVELENGTHS)}")
    r = d.get("dt_radius_um")
    lo, hi = BOUNDS["dt_radius_um"]
    if not isinstance(r, (int, float)) or not lo <= r <= hi:
        err("dt_radius_um", "range", f"DT radius must be {lo}-{hi} um")
    for i, L in enumerate(d.get("layers") or []):
        m = L.get("material")
        if m in BANNED:
            err(f"layers[{i}].material", "banned_material", f"{m} is banned (no CH, no HDC)")
        elif m not in MATERIALS:
            err(f"layers[{i}].material", "unknown_material", f"{m!r} has no MULTI table; use {sorted(MATERIALS)}")
        th = L.get("thickness_um")
        lo, hi = BOUNDS["thickness_um"]
        if not isinstance(th, (int, float)) or not lo <= th <= hi:
            err(f"layers[{i}].thickness_um", "range", f"thickness must be {lo}-{hi} um")
    pu = d.get("pulse") or {}
    t, p = list(pu.get("t_ns") or []), list(pu.get("P_TW") or [])
    energy = peak = 0.0
    if len(t) < 3 or len(t) != len(p):
        err("pulse", "shape", "need >=3 points and len(t_ns)==len(P_TW)")
    else:
        energy, peak = pulse_energy_MJ(t, p), max(p)
        if p[0] != 0 or p[-1] != 0:
            err("pulse", "starts_ends_zero", "pulse table must start and end with P = 0")
        if t[0] < T_WINDOW_NS[0] or t[-1] > T_WINDOW_NS[1]:
            err("pulse.t_ns", "window", "pulse must lie within 0-15 ns")
        if any(t[i + 1] - t[i] < DT_MIN_NS - 1e-9 for i in range(len(t) - 1)):
            err("pulse.t_ns", "spacing", "points must be increasing and >= 0.1 ns apart")
        if any(x < 0 for x in p):
            err("pulse.P_TW", "negative", "power must be >= 0")
        if peak > P_MAX_TW + 1e-9:
            err("pulse.P_TW", "max_power", f"peak {peak:.0f} TW exceeds {P_MAX_TW:.0f} TW")
        if wl in WAVELENGTHS:
            b = WAVELENGTHS[wl]
            if abs(energy - b) > ENERGY_TOL * b:
                err("pulse", "energy_budget", f"energy {energy:.3f} MJ must equal {b} MJ at {wl} nm")
    if not d.get("layers"):
        W.append({"field": "layers", "rule": "no_ablator", "msg": "bare DT: laser ablates fuel directly"})
    return {"ok": not E, "energy_MJ": round(energy, 4), "peak_TW": round(peak, 2), "errors": E, "warnings": W}


def scale_to_budget(d):
    """Rescale pulse power so energy == budget (handy for UI/BO). Returns new pulse dict."""
    t, p = d["pulse"]["t_ns"], d["pulse"]["P_TW"]
    e = pulse_energy_MJ(t, p)
    k = WAVELENGTHS[d["wavelength_nm"]] / e if e > 0 else 0
    return {"t_ns": list(t), "P_TW": [x * k for x in p]}


def rules_doc():
    return {"wavelengths_nm_to_MJ": WAVELENGTHS, "P_max_TW": P_MAX_TW, "window_ns": T_WINDOW_NS,
            "min_spacing_ns": DT_MIN_NS, "energy_tol_rel": ENERGY_TOL, "materials": MATERIALS,
            "banned": sorted(BANNED), "bounds": BOUNDS, "dt_rho_gcc": DT_RHO,
            "objective": "max over t and R of 3*M(R)/(4*pi*R^2), R <= DT radius, M(R) >= 50% DT mass"}
