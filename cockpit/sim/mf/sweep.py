"""Parallel batch runner + persistent lab notebook (runs/db.jsonl)."""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

from .core import Design, run, RUNS_DIR, BUDGET_MJ

DB = RUNS_DIR / "db.jsonl"
_lock = threading.Lock()
WORKERS = max(1, (os.cpu_count() or 4) - 1)


def log(res, meta: dict | None = None):
    rec = asdict(res)
    rec["meta"] = meta or {}
    rec["ts"] = time.time()
    with _lock:
        DB.parent.mkdir(parents=True, exist_ok=True)
        with open(DB, "a") as f:
            f.write(json.dumps(rec) + "\n")


def load_db(mode: str | None = None, wavelength: int | None = None):
    if not DB.exists():
        return []
    out = []
    for line in open(DB):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if mode and r["mode"] != mode:
            continue
        if wavelength and r["design"]["wavelength_nm"] != wavelength:
            continue
        out.append(r)
    return out


def batch(designs: list[tuple[Design, dict]], mode="coarse", workers=WORKERS,
          verbose=True, **kw):
    """designs: [(Design, meta)] -> list of (Result, meta), logged to the notebook."""
    results = []
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(run, d, mode, False, meta.get("tag", ""), **kw): (d, meta)
                for d, meta in designs}
        for i, f in enumerate(as_completed(futs)):
            d, meta = futs[f]
            try:
                r = f.result()
            except Exception as e:  # keep the batch alive
                if verbose:
                    print("  run failed:", e)
                continue
            log(r, meta)
            results.append((r, meta))
            if verbose:
                flag = "OK " if r.ok else "ERR"
                print(f"  [{i+1}/{len(designs)}] {flag} {d.wavelength_nm}nm R={d.r_dt_um:.0f} "
                      f"{d.layers} score={r.score:.3f} t={r.t_peak_ns:.2f}ns "
                      f"rho_max={r.rho_max:.0f} E={r.laser_mj:.3f}MJ {r.runtime_s:.0f}s "
                      f"{meta.get('tag','')} {r.errors[:1]}", flush=True)
    return results
