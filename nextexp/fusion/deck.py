"""Build a MULTI-IFE fort.12 namelist deck from a design dict.
design = {wavelength_nm, dt_radius_um, layers:[{material, thickness_um}] inner->outer, pulse:{t_ns, P_TW}}
Units written: cm, g/cc, keV, s; pulse table in ns / TW (pimax=1e19 erg/s = 1 TW).
"""
import math

DT_RHO = 0.25
UM = 1e-4
# Opacity group sets: 'g20' tables (DT, Al, Carbon) vs 'g30' 20keV tables (DT20keV, Be20keV). Groups must match across materials.
_MAT = {
    "Be": dict(zi=4.0, ai=9.012, rho=1.85, eeos="tables/BE_eos_e", ieos="tables/BE_eos_i", z_id=-1,
               planck="tables/Be20keV.PLANCK", ross="tables/Be20keV.ROSS", set="g30"),
    "Al": dict(zi=13.0, ai=26.98, rho=2.70, eeos="tables/Al", ieos="tables/Al", eid=10000304, iid=10000305,
               z_id=10002000, zfile="tables/Al", planck="tables/Al", ross="tables/Al", pid=10003000, rid=10004000, set="g20"),
    "C": dict(zi=6.0, ai=12.011, rho=2.0, eeos="tables/Carbon", ieos="tables/Carbon", eid=50001001, iid=50001002,
              z_id=50002000, zfile="tables/Carbon", planck="tables/Carbon", ross="tables/Carbon", pid=50003000, rid=50004000, set="g20"),
}
_MAT["W"] = dict(zi=74.0, ai=183.84, rho=19.3, eeos="tables/Tungsten2015.i304", ieos="tables/Tungsten2015.i305", eid=20150304,
                iid=20150305, z_id=20152000, zfile="tables/Tungsten2015.ZKEV", planck="tables/Tungsten2015.PLANCK",
                ross="tables/Tungsten2015.ROSS", pid=20153000, rid=20154000, set="g30")  # MULTI-3D 2026.2 mat_W-1.0, 30 groups
UNSUPPORTED = {}


def _f(x):
    return f"{x:.8e}"


def _mat_block(name, m):
    s = [f"&material\n   name = '{name}', zi = {m['zi']}, ai = {m['ai']},"]
    for k, key in (("eeos", "eid"), ("ieos", "iid")):
        s.append(f"   {k}_file = '{m[k]}'," + (f" {k}_id = {m[key]}," if key in m else ""))
    s.append(f"   z_id = {m['z_id']}," + (f" z_file = '{m['zfile']}'," if "zfile" in m else ""))
    s.append(f"   planck_file = '{m['planck']}'," + (f" planck_id = {m['pid']}," if "pid" in m else ""))
    s.append(f"   ross_file = '{m['ross']}'," + (f" ross_id = {m['rid']}," if "rid" in m else ""))
    s.append("   eps_id = -1,\n/")
    return "\n".join(s)


def layer_plan(design, n_dt=120, abl_cell_um=None, scoring=False):
    """[(material, thickness_cm, ncells, rho)] inner->outer including DT core."""
    if scoring:
        n_dt, abl_cell_um = 400, 0.15
    plan = [("DT", design["dt_radius_um"] * UM, int(n_dt), DT_RHO)]
    for L in design.get("layers") or []:
        mat = L["material"]
        if mat in UNSUPPORTED:
            raise ValueError(f"material {mat} unsupported: {UNSUPPORTED[mat]}")
        if mat not in _MAT:
            raise ValueError(f"unknown material {mat!r}")
        th = float(L["thickness_um"])
        nc = math.ceil(th / abl_cell_um) if abl_cell_um else int(min(200, max(10, round(th))))
        plan.append((mat, th * UM, nc, _MAT[mat]["rho"]))
    return plan


def _wrap(txt, w=72):
    """MULTI namelist reader chokes on lines > 80 chars: re-wrap on ', ' boundaries."""
    out = []
    for line in txt.split(chr(10)):
        ind = line[:len(line) - len(line.lstrip())]
        while len(line) > w:
            k = line.rfind(", ", 0, w)
            if k < 0:
                break
            out.append(line[:k + 1])
            line = ind + line[k + 2:]
        out.append(line)
    return chr(10).join(out)


def write_deck(design: dict, n_dt: int = 120, abl_cell_um=None, scoring: bool = False, dt_bout_ns: float = 0.4) -> str:
    plan = layer_plan(design, n_dt, abl_cell_um, scoring)
    mats = [p[0] for p in plan[1:]]
    sets = {_MAT[m]["set"] for m in mats}
    if len(sets) > 1:
        raise ValueError("Be/W (30 groups) cannot be combined with Al/C (20 groups)")
    g30 = sets == {"g30"}
    dt = dict(zi=1.0, ai=2.5, eeos="tables/DT", ieos="tables/DT", eid=52711, iid=52712, z_id=-1,
              planck="tables/DT20keV.PLANCK" if g30 else "tables/DT", ross="tables/DT20keV.ROSS" if g30 else "tables/DT")
    if not g30:
        dt.update(pid=10003000, rid=10004000)
    n_dt = plan[0][2]
    R0 = sum(p[1] for p in plan)
    t = design["pulse"]["t_ns"]
    P = design["pulse"]["P_TW"]
    nt = len(t)
    out = ["&parameters",
           f"   igeo=3, xmin=0., texit=100e-9, nfuel={n_dt},",
           "   iright=0, ileft=1, alphal=0., alphar=0., betal=0., betar=0., itype=2, tau=0., trad=0.,",
           "   iradia=1, ihydro=1, iheation=1, model=0, fheat=8.0, fei=2.0, flaser=26.0, zmin=0.1, flf=0.06, inegpre=1,",
           "   nsplit=5, dtmin=1e-18, dtmax=100e-12, dtinit=1e-12, dtrvar=0.1, dttevar=1.e12, dttivar=1.e12,",
           "   dtbreak=2., dtfactor=2., nexit=2000000, iwctrl=1,",
           f"   dt_aout=1e6, ns_aout=100000000, dt_bout={dt_bout_ns * 1e-9:.4e}, ns_bout=100000000,",
           "   irad_left=1, irad_right=1000, nreduce=1,", "/"]
    for mat, th, nc, rho in plan:
        te = "1.e-5"
        out.append(f"&layer\n   nc={nc}, thick={_f(th)}, r0={rho}, te0={te}, ti0={te}, zonpar=1.0, material='{mat}',\n/")
    out.append(_mat_block("DT", dt))
    for m in dict.fromkeys(mats):
        out.append(_mat_block(m, _MAT[m]))
    out.append("&pulse_3d\n   pimax=1e19, pitime=1e-9, "
               f"wl={_f(design['wavelength_nm'] * 1e-7)}, itype=4, nr=100, rmax={_f(3.55 * R0)}, fwhm={_f(1.78 * R0)}, bexp=8.0,\n/")
    out.append(f"&pulse_shape\n   ntab={nt}, mtab=1, expo=1,\n   ttab={', '.join(_f(x) for x in t)},\n"
               f"   ptab={', '.join(_f(x) for x in P)},\n/")
    return _wrap("\n".join(out)) + "\n"
