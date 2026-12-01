"""Mock backend implementing contracts/types.ts with fake-but-plausible physics. Stdlib only.
Run:  python contracts/mock_server.py            (http://localhost:8000)
      python contracts/mock_server.py --dump contracts/fixtures   (write example JSON)
Runs take ~4 s and stream progress over SSE, like the real thing.
"""
import json
import math
import queue
import random
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nextexp.fusion import rules  # noqa: E402

RUNS, PROFILES, CAMPAIGNS, SUBS = {}, {}, {}, []
LOCK = threading.Lock()
now = lambda: datetime.now(timezone.utc).isoformat()  # noqa: E731
uid = lambda p: f"{p}_{uuid.uuid4().hex[:8]}"  # noqa: E731


def emit(kind, payload):
    for q in list(SUBS):
        q.put({"type": kind, "payload": payload})


def default_pulse(wl, t_end=12.0):
    t = [0, 0.1, 4.0, 8.0, t_end - 1.5, t_end, t_end + 0.1]
    p = [0, 5, 10, 60, 300, 300, 0]
    return rules.scale_to_budget({"wavelength_nm": wl, "pulse": {"t_ns": t, "P_TW": p}})


def example_design(wl=351, src="human"):
    return {"wavelength_nm": wl, "dt_radius_um": 900.0, "layers": [{"material": "Be", "thickness_um": 40.0}],
            "pulse": default_pulse(wl), "source": src, "rationale": "Shaped foot keeps the fuel on a low adiabat."}


def fake_rhoR(d):
    """Smooth toy landscape so BO-vs-random looks meaningful. NOT physics."""
    wl, r = d["wavelength_nm"], d["dt_radius_um"]
    eff = {351: 1.0, 527: 0.85, 1053: 0.55}[wl] * (rules.WAVELENGTHS[wl] ** 0.5)
    abl = sum(L["thickness_um"] for L in d["layers"])
    p = d["pulse"]["P_TW"]
    shaping = (max(p) / (sum(p) / len(p) + 1e-9)) ** 0.3
    v = eff * math.exp(-((r - 800) / 600) ** 2) * math.exp(-((abl - 50) / 80) ** 2) * shaping
    return max(0.01, 0.9 * v + random.gauss(0, 0.02))


def fake_profiles(d, peak):
    nt, nc = 100, 80
    n_dt = 60
    R0 = d["dt_radius_um"]
    edges = [R0 * (i / n_dt) for i in range(n_dt + 1)]
    for L in d["layers"]:
        for _ in range(int(20 / max(1, len(d["layers"])))):
            edges.append(edges[-1] + L["thickness_um"] / int(20 / max(1, len(d["layers"]))))
    nc = len(edges) - 1
    mat = [0] * n_dt
    for k, _L in enumerate(d["layers"]):
        mat += [k + 1] * (nc - len(mat)) if k == len(d["layers"]) - 1 else [k + 1] * int(20 / len(d["layers"]))
    mat = mat[:nc]
    t_ns = [i * 0.3 for i in range(nt)]
    tst = d["pulse"]["t_ns"][-1] + 4
    tt, pp = d["pulse"]["t_ns"], d["pulse"]["P_TW"]

    def laser(t):
        if t <= tt[0] or t >= tt[-1]:
            return 0.0
        for i in range(len(tt) - 1):
            if tt[i] <= t <= tt[i + 1]:
                return pp[i] + (pp[i + 1] - pp[i]) * (t - tt[i]) / (tt[i + 1] - tt[i])
        return 0.0

    rr, rho, te, rhoR = [], [], [], []
    for t in t_ns:
        s = 1 - 0.93 * math.exp(-((t - tst) / 1.6) ** 2) - 0.02 * min(t, tst) / tst
        if t > tst:
            s = 1 - 0.93 * math.exp(-((t - tst) / 2.5) ** 2) + 0.5 * (1 - math.exp(-(t - tst) / 8))
        rows_r, rows_rho, rows_te = [], [], []
        for c in range(nc):
            rc = (edges[c] + edges[c + 1]) / 2
            if mat[c] == 0:
                r_, de = rc * s, rules.DT_RHO / s ** 3
            else:
                expand = 1 + 6 * min(1, t / max(tt[-1], 1)) * (c - n_dt + 1) / (nc - n_dt)
                r_, de = rc * max(s, 0.2) * expand, rules.MATERIALS[d["layers"][min(mat[c] - 1, len(d["layers"]) - 1)]["material"]]["rho"] / expand ** 3
            rows_r.append(round(r_, 2))
            rows_rho.append(round(de, 4))
            rows_te.append(round(0.02 + (3.0 if mat[c] else 1.0) * math.exp(-((t - tst) / 1.5) ** 2) + 0.5 * laser(t) / 330 * (mat[c] > 0), 4))
        rr.append(rows_r)
        rho.append(rows_rho)
        te.append(rows_te)
        rhoR.append(rules.DT_RHO * R0 * 1e-4 / s ** 2)
    k = peak / max(rhoR)
    rhoR = [round(x * k, 5) for x in rhoR]
    return {"t_ns": t_ns, "r_um": rr, "rho_gcc": rho, "Te_keV": te, "material_idx": mat,
            "rhoR_t": rhoR, "laser_TW": [round(laser(t), 2) for t in t_ns]}


def start_run(d, campaign_id=None):
    d = dict(d)
    d.setdefault("id", uid("d"))
    v = rules.validate(d)
    run = {"id": uid("r"), "design_id": d["id"], "design": d, "campaign_id": campaign_id,
           "status": "queued" if v["ok"] else "invalid", "created_at": now(),
           "error": None if v["ok"] else "; ".join(e["msg"] for e in v["errors"])}
    with LOCK:
        RUNS[run["id"]] = run
    emit("run", run)
    if v["ok"]:
        threading.Thread(target=_simulate, args=(run,), daemon=True).start()
    return run, v


def _simulate(run):
    time.sleep(0.3)
    run["status"] = "running"
    for i in range(1, 9):
        run["progress"] = i / 8
        emit("run", run)
        time.sleep(0.45)
    d = run["design"]
    if random.random() < 0.05:
        run.update(status="failed", error="MULTI: time step below dtmin (mock)")
        emit("run", run)
        emit("log", {"level": "error", "msg": f"{run['id']} failed", "ts": now()})
        return
    peak = fake_rhoR(d)
    prof = fake_profiles(d, peak)
    i = max(range(len(prof["rhoR_t"])), key=prof["rhoR_t"].__getitem__)
    absorbed = {351: 0.85, 527: 0.75, 1053: 0.5}[d["wavelength_nm"]]
    PROFILES[run["id"]] = prof
    run.update(status="done", progress=1.0, rhoR_gcm2=round(peak, 4), t_peak_ns=prof["t_ns"][i],
               R_peak_um=round(prof["r_um"][i][40], 1), laser_MJ_reported=rules.WAVELENGTHS[d["wavelength_nm"]],
               absorbed_frac=absorbed, runtime_s=4.0)
    emit("run", run)


def random_design(wl, src):
    r = random.uniform(300, 2000)
    t_end = random.uniform(6, 14.8)
    knots = sorted(random.uniform(0.2, t_end - 0.3) for _ in range(3))
    t = [0, 0.1] + [round(k, 1) for k in knots] + [round(t_end, 1), round(t_end + 0.1, 1)]
    t = sorted(set(t))
    p = [0] + [random.uniform(5, 330) for _ in t[1:-1]] + [0]
    d = {"wavelength_nm": wl, "dt_radius_um": round(r, 1),
         "layers": [{"material": random.choice(list(rules.MATERIALS)), "thickness_um": round(random.uniform(5, 150), 1)}],
         "pulse": {"t_ns": t, "P_TW": p}, "source": src}
    d["pulse"] = rules.scale_to_budget(d)
    if max(d["pulse"]["P_TW"]) > rules.P_MAX_TW:
        return random_design(wl, src)
    return d


def _campaign(c):
    for _ in range(c["budget"]):
        if c["status"] == "stopped":
            break
        d = random_design(c["wavelength_nm"], "random" if c["strategy"] == "random" else "bo")
        if c["strategy"] != "random" and c["best_run_id"]:  # "BO": perturb incumbent
            b = RUNS[c["best_run_id"]]["design"]
            d["dt_radius_um"] = round(b["dt_radius_um"] * random.uniform(0.85, 1.15) * 0.97 + 800 * 0.03, 1)
            d["layers"] = [{**b["layers"][0], "thickness_um": round(b["layers"][0]["thickness_um"] * random.uniform(0.8, 1.2) * 0.9 + 5, 1)}]
        run, _ = start_run(d, c["id"])
        c["run_ids"].append(run["id"])
        while run["status"] in ("queued", "running"):
            time.sleep(0.2)
        prev = c["best_so_far"][-1] if c["best_so_far"] else 0
        val = run.get("rhoR_gcm2") or 0
        if val > prev:
            c["best_run_id"] = run["id"]
        c["best_so_far"].append(round(max(prev, val), 4))
        emit("campaign", c)
    if c["status"] != "stopped":
        c["status"] = "done"
    emit("campaign", c)


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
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
        u = urlparse(self.path)
        p, qs = u.path.rstrip("/"), {k: v[0] for k, v in parse_qs(u.query).items()}
        if p == "/api/health":
            return self._send(200, {"ok": True, "mock": True, "multi": False})
        if p == "/api/rules":
            return self._send(200, rules.rules_doc())
        if p == "/api/materials":
            return self._send(200, rules.MATERIALS)
        if p == "/api/runs":
            rs = sorted(RUNS.values(), key=lambda r: r["created_at"], reverse=True)
            if "campaign_id" in qs:
                rs = [r for r in rs if r["campaign_id"] == qs["campaign_id"]]
            if "wavelength_nm" in qs:
                rs = [r for r in rs if str(r["design"]["wavelength_nm"]) == qs["wavelength_nm"]]
            return self._send(200, rs)
        if p.startswith("/api/runs/"):
            parts = p.split("/")
            r = RUNS.get(parts[3])
            if not r:
                return self._send(404, {"error": "run not found"})
            if len(parts) == 5 and parts[4] == "profiles":
                pr = PROFILES.get(r["id"])
                return self._send(200, pr) if pr else self._send(404, {"error": "profiles not ready"})
            return self._send(200, r)
        if p == "/api/campaigns":
            return self._send(200, list(CAMPAIGNS.values()))
        if p.startswith("/api/campaigns/"):
            c = CAMPAIGNS.get(p.split("/")[3])
            return self._send(200, c) if c else self._send(404, {"error": "campaign not found"})
        if p == "/api/events":
            return self._sse()
        self._send(404, {"error": "no route"})

    def do_POST(self):
        p, b = urlparse(self.path).path.rstrip("/"), self._body()
        if b is None:
            return self._send(400, {"error": "invalid JSON"})
        if p == "/api/validate":
            return self._send(200, rules.validate(b))
        if p == "/api/runs":
            run, v = start_run(b)
            return self._send(200 if v["ok"] else 422, run if v["ok"] else {"error": "invalid design", "detail": v})
        if p == "/api/hypotheses":
            wl = b.get("wavelength_nm", 351)
            ds = []
            for _ in range(int(b.get("n", 3))):
                d = random_design(wl, "llm")
                d.update(id=uid("d"), rationale=f"Mock LLM: testing '{b.get('text', '')[:60]}' via R={d['dt_radius_um']} um, "
                         f"{d['layers'][0]['material']} {d['layers'][0]['thickness_um']} um ablator.")
                ds.append(d)
            return self._send(200, {"id": uid("h"), "designs": ds})
        if p == "/api/campaigns":
            c = {"id": uid("c"), "wavelength_nm": b.get("wavelength_nm", 351), "strategy": b.get("strategy", "bo"),
                 "budget": int(b.get("budget", 20)), "status": "running", "run_ids": [], "best_so_far": [],
                 "best_run_id": None}
            CAMPAIGNS[c["id"]] = c
            threading.Thread(target=_campaign, args=(c,), daemon=True).start()
            return self._send(200, c)
        if p.startswith("/api/campaigns/") and p.endswith("/stop"):
            c = CAMPAIGNS.get(p.split("/")[3])
            if not c:
                return self._send(404, {"error": "campaign not found"})
            c["status"] = "stopped"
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
                    ev = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            SUBS.remove(q)

    def log_message(self, *a):
        pass


def dump(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    d = example_design()
    d["id"] = "d_example"
    peak = fake_rhoR(d)
    prof = fake_profiles(d, peak)
    run = {"id": "r_example", "design_id": d["id"], "design": d, "status": "done", "rhoR_gcm2": round(peak, 4),
           "t_peak_ns": 16.0, "R_peak_um": 120.0, "laser_MJ_reported": 1.0, "absorbed_frac": 0.85,
           "runtime_s": 40.0, "created_at": now()}
    bad = dict(d, layers=[{"material": "CH", "thickness_um": 30}])
    for name, obj in {"design": d, "validation_ok": rules.validate(d), "validation_bad": rules.validate(bad),
                      "run": run, "profiles": prof, "rules": rules.rules_doc()}.items():
        (out / f"{name}.json").write_text(json.dumps(obj, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    if "--dump" in sys.argv:
        dump(sys.argv[sys.argv.index("--dump") + 1])
    else:
        port = 8000
        print(f"mock API on http://localhost:{port}  (Ctrl+C to stop)")
        ThreadingHTTPServer(("", port), H).serve_forever()
