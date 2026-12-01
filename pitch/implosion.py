"""Export the best 351 nm implosion profile as a window.IMP data file for the pitch deck.

Reads F:\\Coding\\nextexp\\data\\profiles\\*.json.gz, picks the 351 nm run with the
highest peak rhoR, and writes F:\\Coding\\nextexp\\pitch\\implosion.js.
"""

import glob
import gzip
import json
import os
import re
import urllib.request

DATA_DIR = r"F:\Coding\nextexp\data\profiles"
OUT_PATH = r"F:\Coding\nextexp\pitch\implosion.js"
LEADERBOARD_URL = "http://localhost:8001/api/leaderboard?n=200"
WAVELENGTH_NM = 351
MAX_FRAMES = 120
MAX_DENS = 40
CLIP_FACTOR = 1.3


def leaderboard_wavelengths():
    """Map run id to wavelength_nm using the local leaderboard API."""
    wl = {}
    try:
        req = urllib.request.Request(LEADERBOARD_URL, headers={"Accept-Encoding": "identity"})
        raw = urllib.request.urlopen(req, timeout=30).read()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        board = json.loads(raw.decode("utf-8"))
        for rows in board.values():
            for row in rows:
                if row.get("wavelength_nm") is not None:
                    wl[row["id"]] = int(row["wavelength_nm"])
    except Exception as exc:  # fall back to the run-id naming scheme
        print("leaderboard unavailable, using run-id names:", exc)
    return wl


def wavelength_from_name(run_id):
    """Run ids look like refine_351_1201_134053_136; the second field is the wavelength."""
    m = re.match(r"^[A-Za-z]+_(\d+)_", run_id)
    return int(m.group(1)) if m else None


def load_profile(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def sig3(x):
    return float(f"{x:.3g}")


def coarse(vals, n_out):
    """Average contiguous bins so that at most n_out values remain."""
    m = len(vals)
    if m <= n_out:
        return list(vals)
    out = []
    for k in range(n_out):
        a = k * m // n_out
        b = max(a + 1, (k + 1) * m // n_out)
        seg = vals[a:b]
        out.append(sum(seg) / len(seg))
    return out


def pick_frames(idx, peak):
    """At most MAX_FRAMES evenly spaced entries of idx, always including peak."""
    if len(idx) <= MAX_FRAMES:
        return list(idx)
    step = (len(idx) - 1) / (MAX_FRAMES - 2)
    chosen = {idx[round(k * step)] for k in range(MAX_FRAMES - 1)}
    chosen.add(peak)
    return sorted(chosen)


def main():
    wl_map = leaderboard_wavelengths()

    best = None  # (peak_rhoR, run_id, path)
    for path in sorted(glob.glob(os.path.join(DATA_DIR, "*.json.gz"))):
        run_id = os.path.basename(path)[: -len(".json.gz")]
        wl = wl_map.get(run_id, wavelength_from_name(run_id))
        if wl != WAVELENGTH_NM:
            continue
        prof = load_profile(path)
        peak = max(prof["rhoR_t"])
        if best is None or peak > best[0]:
            best = (peak, run_id, path)

    if best is None:
        raise SystemExit(f"no {WAVELENGTH_NM} nm profile found in {DATA_DIR}")

    _, run_id, path = best
    d = load_profile(path)

    t_all = d["t_ns"]
    rhoR_all = d["rhoR_t"]
    laser_all = d["laser_TW"]
    r_all = d["r_um"]
    rho_all = d["rho_gcc"]
    mat = d["material_idx"]
    T = len(t_all)
    N = len(mat)

    def cell_outer(frame, cell):
        """Outer boundary radius of a cell at a frame (handles N or N+1 boundary lists)."""
        r = r_all[frame]
        return r[cell + 1] if len(r) == N + 1 else r[cell]

    peak_idx = max(range(T), key=lambda i: rhoR_all[i])
    tpk = t_all[peak_idx]

    dt_cells = [c for c in range(N) if mat[c] == 0]
    fuel_cell = max(dt_cells)
    layer_ids = sorted({m for m in mat if m > 0})
    abl_cells = {m: max(c for c in range(N) if mat[c] == m) for m in layer_ids}

    R0 = round(cell_outer(0, N - 1), 1)

    keep = [i for i in range(T) if t_all[i] <= CLIP_FACTOR * tpk]
    frames = pick_frames(keep, peak_idx)

    t_out = [round(t_all[i], 4) for i in frames]
    rhoR_out = [round(rhoR_all[i], 4) for i in frames]
    laser_out = [round(laser_all[i], 3) for i in frames]
    fuel_out = [round(cell_outer(i, fuel_cell), 1) for i in frames]
    abl_out = [
        [round(cell_outer(i, abl_cells[m]), 1) for i in frames] for m in layer_ids
    ]
    dens_out = [
        [sig3(v) for v in coarse([rho_all[i][c] for c in dt_cells], MAX_DENS)]
        for i in frames
    ]

    rhoR_max = round(rhoR_all[peak_idx], 4)
    tpk_out = round(tpk, 4)
    fuel_at_tpk = round(cell_outer(peak_idx, fuel_cell), 1)

    def js(v):
        return json.dumps(v, separators=(",", ":"))

    line = (
        "window.IMP={"
        f"id:{js(run_id)},"
        f"t:{js(t_out)},"
        f"R0:{js(R0)},"
        f"fuel:{js(fuel_out)},"
        f"abl:{js(abl_out)},"
        f"dens:{js(dens_out)},"
        f"rhoR:{js(rhoR_out)},"
        f"laser:{js(laser_out)},"
        f"tpk:{js(tpk_out)},"
        f"rhoRmax:{js(rhoR_max)}"
        "};\n"
    )
    with open(OUT_PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(line)

    size = os.path.getsize(OUT_PATH)
    print("run id:", run_id)
    print("rhoRmax:", rhoR_max)
    print("tpk (ns):", tpk_out)
    print("R0 (um):", R0)
    print("fuel radius at tpk (um):", fuel_at_tpk)
    print("frames:", len(frames), "ablator layers:", len(layer_ids))
    print("file size (bytes):", size)


if __name__ == "__main__":
    main()
