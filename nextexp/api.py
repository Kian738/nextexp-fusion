"""Real backend for contracts/types.ts. Stdlib HTTP server + nextexp.fusion (MULTI via WSL).
Run:  python -m nextexp.api   (http://localhost:8000)
"""
import copy
import gzip
import json
import os
import queue
import random
import re
import sys
import threading
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

from nextexp import agent as A
from nextexp.fusion import campaign as C
from nextexp.fusion import param, rules, runner

ROOT = Path(__file__).resolve().parents[1]
CAMP_DIR = ROOT / "runs" / "campaigns"
RUN_KW = C.RUN_KW  # same kwargs as campaigns -> cache hits
TUNGSTEN_TABLE_AVAILABLE = True  # Tungsten2015 (mat_W-1.0)

RUNS, PROFILES, CAMPAIGNS, SUBS = {}, {}, {}, []
SORT = {}            # run id -> sort key
STOP = {}            # campaign id -> Event
LIVE = set()         # campaign ids started via the API (status owned by their thread)
LOCK = threading.RLock()
POOL = ThreadPoolExecutor(2)
now = lambda: datetime.now(timezone.utc).isoformat()  # noqa: E731
uid = lambda p: f"{p}_{uuid.uuid4().hex[:8]}"  # noqa: E731
_MULTI = {}
PLANS = {}           # plan id -> agent plan (plan/approve mode)


def emit(kind, payload):
    for q in list(SUBS):
        q.put({"type": kind, "payload": copy.deepcopy(payload)})


def log(level, msg):
    emit("log", {"level": level, "msg": msg, "ts": now()})


# ---------------------------------------------------------------- validation
def validate(d):
    v = rules.validate(d)
    mats = [L.get("material") for L in (d.get("layers") or []) if isinstance(L, dict)]
    add = lambda f, r, m: v["errors"].append({"field": f, "rule": r, "msg": m})  # noqa: E731
    for i, L in enumerate(d.get("layers") or []):
        if isinstance(L, dict) and L.get("material") == "W" and not TUNGSTEN_TABLE_AVAILABLE:
            add(f"layers[{i}].material", "no_table", "W: no table available")
    if ({"Be", "W"} & set(mats)) and ({"Al", "C"} & set(mats)):
        add("layers", "opacity_group", "Be/W (30 groups) cannot be combined with Al/C (20 groups) in one design")
    v["ok"] = not v["errors"]
    return v


# ---------------------------------------------------------------- runs
def _public(run):
    return {k: v for k, v in run.items() if not k.startswith("_")}


def _apply(run, res):
    if res.get("status") == "done":
        run.update(status="done", progress=1.0, rhoR_gcm2=round(res["rhoR_gcm2"], 5), t_peak_ns=res.get("t_peak_ns"),
                   R_peak_um=res.get("R_peak_um"), laser_MJ_reported=res.get("laser_MJ_reported"),
                   absorbed_frac=res.get("absorbed_frac"), runtime_s=res.get("runtime_s"))
        if res.get("profiles"):
            PROFILES[run["id"]] = res["profiles"]
    else:
        run.update(status="failed", error=res.get("error") or "failed", runtime_s=res.get("runtime_s"))


def _execute(run):
    run["status"], run["progress"] = "running", 0.0
    emit("run", _public(run))
    stop, t0 = threading.Event(), time.time()

    def tick():
        while not stop.wait(2.0):
            run["progress"] = round(min(0.95, (time.time() - t0) / 60.0), 3)
            emit("run", _public(run))
    threading.Thread(target=tick, daemon=True).start()
    try:
        _apply(run, runner.run(run["design"], **RUN_KW))
    except Exception as e:  # noqa: BLE001
        run.update(status="failed", error=f"{type(e).__name__}: {e}")
    finally:
        stop.set()
    emit("run", _public(run))
    if run["status"] == "failed":
        log("error", f"{run['id']} failed: {run.get('error')}")


def start_run(d, campaign_id=None):
    d = dict(d)
    d.setdefault("id", uid("d"))
    v = validate(d)
    run = {"id": uid("r"), "design_id": d["id"], "design": d, "campaign_id": campaign_id,
           "status": "queued" if v["ok"] else "invalid", "created_at": now(),
           "error": None if v["ok"] else "; ".join(e["msg"] for e in v["errors"])}
    with LOCK:
        RUNS[run["id"]] = run
        SORT[run["id"]] = (run["created_at"], 0)
    emit("run", _public(run))
    if v["ok"]:
        POOL.submit(_execute, run)
    return run, v


# ---------------------------------------------------------------- campaign ingestion
_seen = {}  # path -> (size, mtime)


def ingest():
    for path in sorted(CAMP_DIR.glob("*.jsonl")):
        try:
            st = path.stat()
            if _seen.get(path) == (st.st_size, st.st_mtime):
                continue
            recs = []
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    recs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass  # partially written line
            _seen[path] = (st.st_size, st.st_mtime)
            if recs:
                _ingest_file(path.stem, recs, st.st_mtime)
        except OSError:
            pass


def _ingest_file(stem, recs, mtime):
    rand = all(r.get("tag") == "rand" for r in recs)
    src = "random" if rand else "bo"
    base = datetime.fromtimestamp(mtime, timezone.utc)
    best, best_id, series, ids = 0.0, None, [], []
    with LOCK:
        for r in recs:
            rid = f"{stem}_{r['n']}"
            raw = r.get("design")
            if rid not in RUNS:
                design = dict(raw or {"wavelength_nm": r["wl"], "dt_radius_um": 0, "layers": [], "pulse": {"t_ns": [], "P_TW": []}})
                design.update(id=f"d_{rid}", source=src)
                st = r.get("status")
                run = {"id": rid, "design_id": design["id"], "design": design, "campaign_id": stem,
                       "status": "done" if st == "done" else ("invalid" if st == "invalid" or raw is None else "failed"),
                       "created_at": (base - timedelta(milliseconds=(len(recs) - r["n"]))).isoformat(),
                       "error": None if st == "done" else f"{st}", "_raw": raw}
                if st == "done":
                    run["rhoR_gcm2"] = round(r["rhoR"], 5)
                RUNS[rid] = run
                SORT[rid] = (run["created_at"], r["n"])
            ids.append(rid)
            v = r.get("rhoR") or 0.0
            if v > best:
                best, best_id = v, rid
            series.append(round(best, 5))
        wl = recs[0]["wl"]
        c = CAMPAIGNS.setdefault(stem, {"id": stem, "wavelength_nm": wl, "strategy": "random" if rand else "bo", "budget": len(recs),
                                        "status": "done", "run_ids": [], "best_so_far": [], "best_run_id": None})
        c.update(run_ids=ids, best_so_far=series, best_run_id=best_id)
        if stem not in LIVE:
            c["budget"] = len(recs)
            c["status"] = "running" if time.time() - mtime < 90 else "done"
    emit("campaign", c)


def _ingest_loop():
    while True:
        try:
            ingest()
        except Exception as e:  # noqa: BLE001
            print("ingest error", e, file=sys.stderr)
        time.sleep(10)


PROF_DIR = ROOT / "data" / "profiles"  # committed snapshot (scripts/snapshot.py): works without MULTI


def run_profiles(rid):
    if rid in PROFILES:
        return PROFILES[rid]
    f = PROF_DIR / f"{rid}.json.gz"
    if f.exists():
        PROFILES[rid] = json.loads(gzip.decompress(f.read_bytes()))
        return PROFILES[rid]
    if not runner.available():
        return None
    r = RUNS.get(rid)
    if not r or r["status"] != "done":
        return None
    raw = r.get("_raw") or {k: v for k, v in r["design"].items() if k not in ("id", "source", "rationale", "hypothesis_id")}
    res = runner.run(raw, **RUN_KW)  # cache hit for campaign evals
    if res.get("profiles"):
        PROFILES[rid] = res["profiles"]
        if r.get("t_peak_ns") is None and res.get("status") == "done":
            _apply(r, res)
    return PROFILES.get(rid)


# ---------------------------------------------------------------- campaigns (API-started)
def _best_x(wl):
    best = None
    for p in CAMP_DIR.glob("*.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("wl") == wl and r.get("recipe") == "Be" and r.get("tag") == "cma" and (best is None or r["rhoR"] > best["rhoR"]):
                best = r
    return best["x"] if best else None


def _campaign_thread(c, recipe="Be"):
    cid, stop = c["id"], STOP[c["id"]]
    wl, n_total = c["wavelength_nm"], c["budget"]
    lg = C.Log(CAMP_DIR / f"{cid}.jsonl")
    pop = 12
    try:
        if c["strategy"] == "random":
            rng, done = np.random.default_rng(), 0
            while done < n_total and not stop.is_set():
                X = rng.random((min(pop, n_total - done), param.dim(recipe)))
                lg.write(wl, recipe, X, C.evaluate(X, wl, recipe, 2), 0, "rand")
                done += len(X)
                ingest()
        else:  # llm+bo: warm-start CMA from the best known Be x for this wavelength (an LLM design cannot be inverted to x)
            ws = _best_x(wl) if c["strategy"] == "llm+bo" else None
            cam = C.Campaign(wl, recipe, pop, int(time.time()) % 10000, 2, ws, lg)
            while cam.n < n_total and not stop.is_set():
                cam.run(pop)
                ingest()
    except Exception as e:  # noqa: BLE001
        log("error", f"campaign {cid} crashed: {type(e).__name__}: {e}")
    ingest()
    c["status"] = "stopped" if stop.is_set() else "done"
    emit("campaign", c)


# ---------------------------------------------------------------- hypotheses
def _env_key():
    k = os.environ.get("OPENAI_API_KEY")
    if k:
        return k
    try:
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(?:export\s+)?OPENAI_API_KEY\s*=\s*(.*)", line)
            if m:
                return m.group(1).strip().strip("'\"")
    except OSError:
        pass
    return None


def _plan_thread(text, wl, ctx, pid):
    plan = A.plan_agent(text, wl, ctx, pid)
    PLANS[pid] = plan
    emit("plan", plan)


def _approve_thread(plan, ctx):
    A.approve(plan, ctx)
    emit("plan", plan)


def _host(r):
    return "vps" if str(r.get("campaign_id") or "").startswith("vps_") else "pc"


def _summary(r):
    """Light row for tables/charts: no pulse arrays."""
    d = r["design"]
    return {"id": r["id"], "campaign_id": r.get("campaign_id"), "status": r["status"], "host": _host(r),
            "wavelength_nm": d.get("wavelength_nm"), "dt_radius_um": d.get("dt_radius_um"),
            "layers": d.get("layers"), "rhoR_gcm2": r.get("rhoR_gcm2"), "t_peak_ns": r.get("t_peak_ns"),
            "absorbed_frac": r.get("absorbed_frac"), "created_at": r.get("created_at")}


def leaderboard(n=20, host=None):
    """-> {wl: [top-n distinct designs, light rows]}; host='pc'|'vps' filters by machine, None = combined."""
    out = {}
    with LOCK:
        done = [r for r in RUNS.values() if r["status"] == "done" and r.get("rhoR_gcm2") and (not host or _host(r) == host)]
    for wl in rules.WAVELENGTHS:
        rows, seen = [], set()
        for r in sorted((r for r in done if r["design"].get("wavelength_nm") == wl), key=lambda r: -r["rhoR_gcm2"]):
            d = r["design"]
            k = (round(d["dt_radius_um"]), tuple((L["material"], round(L["thickness_um"])) for L in d["layers"]))
            if k not in seen:
                seen.add(k)
                rows.append(_summary(r))
            if len(rows) == n:
                break
        out[wl] = rows
    return out


def compute_pool():
    """Runs per compute host (PC = WSL MULTI, VPS 'oracle' = native ARM MULTI)."""
    with LOCK:
        rs = list(RUNS.values())
    hosts = {"pc": {"name": "PC (Windows + WSL)", "workers": 5}, "vps": {"name": "VPS oracle (ARM, native)", "workers": 2}}
    for h in hosts.values():
        h.update(runs=0, best={})
    for r in rs:
        h = hosts[_host(r)]
        h["runs"] += 1
        wl, v = r["design"].get("wavelength_nm"), r.get("rhoR_gcm2") or 0
        if v > h["best"].get(wl, 0):
            h["best"][wl] = round(v, 4)
    return hosts


def current_best(wl):
    done = [r for r in RUNS.values() if r["status"] == "done" and r["design"].get("wavelength_nm") == wl and r.get("rhoR_gcm2")]
    return max(done, key=lambda r: r["rhoR_gcm2"]) if done else None


def _default_design(wl):
    d = {"wavelength_nm": wl, "dt_radius_um": 900.0, "layers": [{"material": "Be", "thickness_um": 40.0}],
         "pulse": {"t_ns": [0, 0.1, 4.0, 8.0, 10.5, 12.0, 12.1], "P_TW": [0, 5, 10, 60, 300, 300, 0]}}
    d["pulse"] = rules.scale_to_budget(d)
    return d


def _fix_pulse(d):
    t, p = d["pulse"]["t_ns"], d["pulse"]["P_TW"]
    for _ in range(30):
        p = [min(x, rules.P_MAX_TW * 0.999) for x in p]
        d["pulse"] = rules.scale_to_budget({"wavelength_nm": d["wavelength_nm"], "pulse": {"t_ns": t, "P_TW": p}})
        p = d["pulse"]["P_TW"]
        if max(p) <= rules.P_MAX_TW:
            break
    return d


def _perturb(base, text, rng):
    d = copy.deepcopy(base)
    tx, why = text.lower(), []
    f = lambda: rng.uniform(1.1, 1.35)  # noqa: E731
    if re.search(r"thick", tx):
        k = f()
        why.append(f"ablator {k:.2f}x thicker")
        for L in d["layers"]:
            L["thickness_um"] *= k
    if re.search(r"thin", tx):
        k = 1 / f()
        why.append(f"ablator {k:.2f}x thinner")
        for L in d["layers"]:
            L["thickness_um"] *= k
    if re.search(r"larg|bigger|radius", tx):
        k = f()
        why.append(f"DT radius {k:.2f}x larger")
        d["dt_radius_um"] *= k
    if re.search(r"small", tx):
        k = 1 / f()
        why.append(f"DT radius {k:.2f}x smaller")
        d["dt_radius_um"] *= k
    t, p = d["pulse"]["t_ns"], d["pulse"]["P_TW"]
    if re.search(r"foot|longer|early|shock", tx):
        te = t[-2]
        tf = next((t[i] for i in range(2, len(p)) if p[i] > 1.2 * p[1]), t[2])
        dlt = max(0.0, min(rng.uniform(0.5, 1.5), 0.4 * (te - tf)))
        d["pulse"]["t_ns"] = [x if (x <= tf or x >= te) else tf + dlt + (x - tf) * (te - tf - dlt) / (te - tf) for x in t]
        why.append(f"foot extended by ~{dlt:.1f} ns")
    if re.search(r"high|peak|stronger|power", tx):
        k = f()
        why.append(f"late-time power {k:.2f}x higher")
        n = len(p)
        d["pulse"]["P_TW"] = [x * (k if i >= 0.6 * n else 1.0) for i, x in enumerate(d["pulse"]["P_TW"])]
    if not why:
        k = rng.uniform(0.85, 1.15)
        why.append(f"radius x{k:.2f}")
        d["dt_radius_um"] *= k
        for L in d["layers"]:
            L["thickness_um"] *= rng.uniform(0.85, 1.15)
    d["pulse"]["t_ns"] = [round(x, 4) for x in d["pulse"]["t_ns"]]
    return _fix_pulse(d), "Rule-based perturbation of the current best design: " + "; ".join(why) + "."


def _llm(text, wl, n, best):
    key = _env_key()
    if not key:
        return None
    sysmsg = ("You are an inertial confinement fusion (ICF) target designer. Design direct-drive targets: a solid cryogenic DT sphere "
              "(radius dt_radius_um 50-5000) with ablator layers listed INNER to OUTER using ONLY materials Be, Al, C (never mix Be with Al or C; "
              "no CH/HDC/W), thickness_um 0.1-1000. Laser pulse: t_ns increasing, >=0.1 ns apart, within 0-15 ns, P_TW piecewise linear, "
              "starts and ends at 0, peak <= 330 TW; energy is rescaled to the budget afterwards (351nm:1.0 MJ, 527nm:1.5 MJ, 1053nm:2.0 MJ). "
              "Objective: maximise peak volume-averaged rho*R of the DT fuel. Return JSON: "
              '{"designs":[{"dt_radius_um":number,"layers":[{"material":"Be","thickness_um":number}],"pulse":{"t_ns":[..],"P_TW":[..]},"rationale":"..."}]} '
              f"with exactly {n} designs, each with a short physical rationale.")
    best_txt = "none yet"
    if best:
        bd = {k: best["design"][k] for k in ("dt_radius_um", "layers", "pulse")}
        bd["rhoR_gcm2"] = best["rhoR_gcm2"]
        best_txt = json.dumps(bd)
    user = f"Wavelength: {wl} nm. Idea to test: {text}\nCurrent best design at this wavelength: {best_txt}"
    body = json.dumps({"model": "gpt-4o-mini", "response_format": {"type": "json_object"}, "temperature": 0.8,
                       "messages": [{"role": "system", "content": sysmsg}, {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", body,
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            content = json.loads(r.read())["choices"][0]["message"]["content"]
        return json.loads(content).get("designs") or []
    except Exception as e:  # noqa: BLE001
        log("warn", f"LLM unavailable ({type(e).__name__}); using rule-based fallback")
        return None


def hypotheses(b):
    wl, text, n = b.get("wavelength_nm", 351), b.get("text", ""), int(b.get("n", 3))
    hid, best = uid("h"), current_best(wl)
    out = []
    for raw in (_llm(text, wl, n, best) or []):
        try:
            d = {"wavelength_nm": wl, "dt_radius_um": float(raw["dt_radius_um"]),
                 "layers": [{"material": L["material"], "thickness_um": float(L["thickness_um"])} for L in raw["layers"]],
                 "pulse": {"t_ns": [float(x) for x in raw["pulse"]["t_ns"]], "P_TW": [float(x) for x in raw["pulse"]["P_TW"]]}}
            d["pulse"] = rules.scale_to_budget(d)
            d.update(id=uid("d"), source="llm", rationale=str(raw.get("rationale", "")), hypothesis_id=hid)
            if validate(d)["ok"]:
                out.append(d)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            pass
    rng = random.Random()
    base = best["design"] if best else _default_design(wl)
    base = {k: base[k] for k in ("wavelength_nm", "dt_radius_um", "layers", "pulse")}
    tries = 0
    while len(out) < n and tries < 50:
        tries += 1
        d, why = _perturb(base, text, rng)
        d.update(id=uid("d"), source="llm", rationale=why, hypothesis_id=hid)
        if validate(d)["ok"]:
            out.append(d)
    return {"id": hid, "designs": out[:n]}


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        if len(b) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            b = gzip.compress(b, 1)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return None

    def do_GET(self):
        try:
            self._get()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def _get(self):
        u = urlparse(self.path)
        p, qs = u.path.rstrip("/"), {k: v[0] for k, v in parse_qs(u.query).items()}
        if p == "/api/health":
            if "multi" not in _MULTI:
                _MULTI["multi"] = runner.available()
            return self._send(200, {"ok": True, "mock": False, "multi": _MULTI["multi"]})
        if p == "/api/rules":
            return self._send(200, rules.rules_doc())
        if p == "/api/materials":
            return self._send(200, rules.MATERIALS)
        if p == "/api/runs":
            with LOCK:
                rs = sorted(RUNS.values(), key=lambda r: SORT[r["id"]], reverse=True)
                if "campaign_id" in qs:
                    rs = [r for r in rs if r["campaign_id"] == qs["campaign_id"]]
                if "wavelength_nm" in qs:
                    rs = [r for r in rs if str(r["design"]["wavelength_nm"]) == qs["wavelength_nm"]]
                if "host" in qs:
                    rs = [r for r in rs if _host(r) == qs["host"]]
                if "limit" in qs:
                    rs = rs[:int(qs["limit"])]
                f = _summary if qs.get("summary") == "1" else _public
                return self._send(200, [f(r) for r in rs])
        if p == "/api/leaderboard":
            return self._send(200, leaderboard(int(qs.get("n", 20)), qs.get("host")))
        if p == "/api/submission":
            return self._send(200, [json.loads(f.read_text()) for f in sorted((ROOT / "submission").glob("*.json"))])
        if p == "/api/efficiency":
            f = ROOT / "runs" / "efficiency.jsonl"
            return self._send(200, [json.loads(l) for l in open(f)] if f.exists() else [])
        if p == "/api/compute":
            return self._send(200, compute_pool())
        if p.startswith("/api/runs/"):
            parts = p.split("/")
            r = RUNS.get(parts[3])
            if not r:
                return self._send(404, {"error": "run not found"})
            if len(parts) == 5 and parts[4] == "profiles":
                pr = run_profiles(r["id"]) if r["status"] == "done" else None
                return self._send(200, pr) if pr else self._send(404, {"error": "profiles not ready"})
            return self._send(200, _public(r))
        if p.startswith("/api/agent/plan/"):
            pl = PLANS.get(p.split("/")[4])
            return self._send(200, pl) if pl else self._send(404, {"error": "plan not found"})
        if p == "/api/campaigns":
            return self._send(200, list(CAMPAIGNS.values()))
        if p.startswith("/api/campaigns/"):
            c = CAMPAIGNS.get(p.split("/")[3])
            return self._send(200, c) if c else self._send(404, {"error": "campaign not found"})
        if p == "/api/triage":
            with LOCK:
                rs = list(RUNS.values())
            return self._send(200, A.triage(rs, _env_key() if qs.get("llm") == "1" else None))
        if p == "/api/events":
            return self._sse()
        self._send(404, {"error": "no route"})

    def do_POST(self):
        try:
            self._post()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def _post(self):
        p, b = urlparse(self.path).path.rstrip("/"), self._body()
        if b is None:
            return self._send(400, {"error": "invalid JSON"})
        if p == "/api/validate":
            return self._send(200, validate(b))
        if p == "/api/runs":
            run, v = start_run(b)
            return self._send(200 if v["ok"] else 422, _public(run) if v["ok"] else {"error": "invalid design", "detail": v})
        if p == "/api/agent":
            wl = b.get("wavelength_nm", 351)
            if wl not in rules.WAVELENGTHS or not b.get("text"):
                return self._send(422, {"error": "need text and a valid wavelength_nm"})
            ctx = dict(validate=validate, start_run=start_run, runs=RUNS, log=log, key=_env_key(),
                       best=lambda w: (current_best(w) or {}).get("design"))
            if b.get("mode") == "plan":
                pid = uid("p")
                threading.Thread(target=_plan_thread, args=(b["text"], wl, ctx, pid), daemon=True).start()
                return self._send(202, {"status": "started", "plan_id": pid, "plan": f"/api/agent/plan/{pid}"})
            threading.Thread(target=A.run_agent, args=(b["text"], wl, ctx), daemon=True).start()
            return self._send(202, {"status": "started", "events": "/api/events (type=log)"})
        if p == "/api/agent/approve":
            plan = PLANS.get(b.get("plan_id"))
            if not plan:
                return self._send(404, {"error": "plan not found"})
            with LOCK:
                if plan["status"] != "planned":
                    return self._send(409, {"error": f"plan is {plan['status']}"})
                plan["status"] = "running"
            ctx = dict(validate=validate, start_run=start_run, runs=RUNS, log=log, key=_env_key())
            threading.Thread(target=_approve_thread, args=(plan, ctx), daemon=True).start()
            return self._send(202, {"status": "running", "plan_id": plan["plan_id"]})
        if p == "/api/chat":
            q = str(b.get("question") or "").strip()
            if not q:
                return self._send(400, {"error": "empty question"})
            key = _env_key()
            if not key:
                return self._send(503, {"error": "no OPENAI_API_KEY configured"})
            with LOCK:
                rs = list(RUNS.values())
            try:
                return self._send(200, A.chat(q, b.get("history") or [], dict(key=key, runs=rs)))
            except Exception as e:  # noqa: BLE001
                return self._send(502, {"error": f"LLM call failed ({type(e).__name__})"})
        if p == "/api/hypotheses":
            return self._send(200, hypotheses(b))
        if p == "/api/campaigns":
            wl, strat = b.get("wavelength_nm", 351), b.get("strategy", "bo")
            if wl not in rules.WAVELENGTHS or strat not in ("bo", "random", "llm+bo"):
                return self._send(422, {"error": "bad wavelength_nm or strategy"})
            cid = uid("c")
            c = {"id": cid, "wavelength_nm": wl, "strategy": strat, "budget": int(b.get("budget", 24)), "status": "running",
                 "run_ids": [], "best_so_far": [], "best_run_id": None}
            with LOCK:
                CAMPAIGNS[cid] = c
                LIVE.add(cid)
                STOP[cid] = threading.Event()
            threading.Thread(target=_campaign_thread, args=(c,), daemon=True).start()
            emit("campaign", c)
            return self._send(200, c)
        if p.startswith("/api/campaigns/") and p.endswith("/stop"):
            cid = p.split("/")[3]
            c = CAMPAIGNS.get(cid)
            if not c:
                return self._send(404, {"error": "campaign not found"})
            if cid in STOP:
                STOP[cid].set()
                c["status"] = "stopped"
            emit("campaign", c)
            return self._send(200, c)
        self._send(404, {"error": "no route"})

    def _sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        q = queue.Queue()
        SUBS.append(q)
        try:
            while True:
                try:
                    self.wfile.write(f"data: {json.dumps(q.get(timeout=15))}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            SUBS.remove(q)

    def log_message(self, *a):
        pass


def main(port=8000):
    ingest()
    threading.Thread(target=_ingest_loop, daemon=True).start()
    print(f"nextexp API on http://localhost:{port}  ({len(RUNS)} runs, {len(CAMPAIGNS)} campaigns ingested)", flush=True)
    ThreadingHTTPServer(("", port), H).serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8001)
