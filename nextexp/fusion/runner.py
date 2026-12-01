"""Run MULTI-IFE (Linux binary via WSL) for a design; cached by sha1(deck)."""
import hashlib
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import deck as D
from . import score as S

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "runs" / "cache"
TMPW = ROOT / "runs" / "tmp"
M_WIN = ROOT / "ext" / "multi" / "m"
DISTRO = "Ubuntu"
BASE = "/tmp/nextexp_multi"


NATIVE = os.name != "nt"  # on Linux (e.g. a remote worker) run MULTI directly instead of through WSL


def _wsl(script, inp=None, timeout=None):
    cmd = ["bash", "-c", script] if NATIVE else ["wsl", "-d", DISTRO, "--", "bash", "-c", script]
    return subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout, errors="replace")


def _wslpath(p):
    if NATIVE:
        return str(p)
    d, rest = str(p).replace("\\", "/").split(":", 1)
    return f"/mnt/{d.lower()}{rest}"


def available():
    try:
        return (M_WIN / "multi").exists() and _wsl("echo ok", timeout=30).stdout.strip() == "ok"
    except Exception:
        return False


def _setup():
    src = _wslpath(M_WIN)
    r = _wsl(f"[ -x {BASE}/multi ] && [ -d {BASE}/tables ] || (mkdir -p {BASE} && cp {src}/multi {BASE}/ && cp -r {src}/tables {BASE}/)")
    if r.returncode:
        raise RuntimeError("WSL setup failed: " + r.stderr[:300])


def _laser_fn(design):
    t, p = design["pulse"]["t_ns"], design["pulse"]["P_TW"]
    return lambda x: float(np.interp(x, t, p, left=0.0, right=0.0))


def run(design, workdir=None, timeout=300, scoring=False, n_dt=120, abl_cell_um=None, dt_bout_ns=None, use_cache=True):
    if dt_bout_ns is None:  # scoring reruns sample the stagnation peak (~0.3 ns wide) finely; fast runs keep 0.4 ns
        dt_bout_ns = 0.05 if scoring else 0.4
    try:
        text = D.write_deck(design, n_dt=n_dt, abl_cell_um=abl_cell_um, scoring=scoring, dt_bout_ns=dt_bout_ns)
        plan = D.layer_plan(design, n_dt, abl_cell_um, scoring)
    except ValueError as e:
        return dict(status="failed", error=str(e), runtime_s=0.0)
    h = hashlib.sha1(text.encode()).hexdigest()
    cf = CACHE / f"{h}.json"
    if use_cache and cf.exists():
        return json.loads(cf.read_text())
    res = dict(status="failed", runtime_s=0.0, error=None, hash=h)
    wd = workdir or f"/tmp/nextexp_runs/{h[:12]}_{os.getpid()}_{time.time_ns() % 10**9}"
    try:
        _setup()
        t0 = time.time()
        r = _wsl(f"mkdir -p {wd} && cd {wd} && ln -sf {BASE}/tables tables && cp {BASE}/multi . && cat > fort.12 && "
                 f"timeout {int(timeout)} ./multi > out.txt 2>err.txt; echo rc=$? ; tail -c 300 err.txt", inp=text, timeout=timeout + 60)
        res["runtime_s"] = round(time.time() - t0, 2)
        rc = int(r.stdout.split("rc=")[1].split()[0])
        TMPW.mkdir(parents=True, exist_ok=True)
        out = _wsl(f"cd {wd}; grep -aiE 'warn|error|stop|fail' out.txt | grep -av 'var fail' | head -10; grep -ac 'var fail' out.txt; echo ===; tail -n 4 out.txt; "
                   f"(grep -aq 'normal program termination' out.txt && echo NORMAL=1 || echo NORMAL=0); cp fort.10 {_wslpath(TMPW)}/{h}.f10")
        txt = out.stdout
        pre = [l.strip() for l in txt.split("===")[0].splitlines() if l.strip()]
        res["n_var_fail"] = int(pre[-1]) if pre and pre[-1].isdigit() else 0
        res["multi_msgs"] = [m for m in pre[:-1] if "relative error" not in m]
        if rc == 124:
            res["error"] = f"timeout after {timeout}s"
        elif not re.search(r"NORMAL=[1-9]", txt):
            res["error"] = f"MULTI abnormal exit rc={rc}: " + " | ".join(res["multi_msgs"][:3]) + " " + r.stdout.split("rc=")[1][3:200]
        else:
            f10 = TMPW / f"{h}.f10"
            recs = S.parse_fort10(f10)
            res.update(S.summarize(recs, plan, _laser_fn(design)))
            res["status"] = "done"
            f10.unlink(missing_ok=True)
    except subprocess.TimeoutExpired:
        res["error"] = f"timeout after {timeout}s"
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"
    finally:
        if not workdir:
            try:
                _wsl(f"rm -rf {wd}", timeout=60)
            except Exception:
                pass
        (TMPW / f"{h}.f10").unlink(missing_ok=True)
    if res["error"] != f"timeout after {timeout}s":
        CACHE.mkdir(parents=True, exist_ok=True)
        cf.write_text(json.dumps(res))
    return res


def run_many(designs, n_jobs=6, **kw):
    with ThreadPoolExecutor(n_jobs) as ex:
        return list(ex.map(lambda d: run(d, **kw), designs))
