"""LLM design agent + run triage.

- run_agent(): an OpenAI tool-calling loop (chat completions, stdlib urllib). The LLM may only *propose*;
  every design passes rules/validate() and MULTI decides the score. Each step is reported via ctx["log"].
- triage(): rule-based flags (suspicious / promising / novel) for human review; the LLM, if available,
  only adds a one-line physics reason. Scores are never produced or changed by the LLM.

Context is injected by nextexp.api (no circular import):
  ctx = dict(validate, start_run, runs, log, key)
"""
import json
import time
import urllib.request

from nextexp.fusion import rules

MODEL = "gpt-4o-mini"
MAX_STEPS = 8
SYSTEM = (
    "You are an ICF target designer driving a 1D rad-hydro code (MULTI-IFE). Goal: maximise the peak volume-averaged "
    "rho*R of a solid cryogenic DT sphere (DT 0.25 g/cc) inside ablator layers. Rules: layers INNER->OUTER from Be, Al, C "
    "(Be never together with Al/C; no CH/HDC; W unavailable). Pulse: piecewise linear P_TW(t_ns), 0-15 ns, knots >=0.1 ns apart, "
    "starts and ends at 0, peak <=330 TW; energy is rescaled to budget (351nm 1.0 MJ, 527nm 1.5 MJ, 1053nm 2.0 MJ). "
    "Known good: Al (inner, preheat shield) + C (outer ablator), DT radius ~800-900 um, long low foot then a Kidder-like "
    "ramp P ~ (1-t/tc)^-alpha to 330 TW held to ~15 ns. Workflow: get_leaderboard, then test the user's hypothesis "
    "with run_variations (controlled edits of the best design; preferred) or run_designs for new designs, then explain the result in 3 sentences with physics reasoning."
)

_D = {"type": "object", "properties": {
    "dt_radius_um": {"type": "number"},
    "layers": {"type": "array", "items": {"type": "object", "properties": {
        "material": {"type": "string", "enum": ["Be", "Al", "C"]}, "thickness_um": {"type": "number"}},
        "required": ["material", "thickness_um"]}},
    "pulse": {"type": "object", "properties": {"t_ns": {"type": "array", "items": {"type": "number"}},
                                               "P_TW": {"type": "array", "items": {"type": "number"}}},
              "required": ["t_ns", "P_TW"]},
    "rationale": {"type": "string"}}, "required": ["dt_radius_um", "layers", "pulse"]}


def _fn(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
                                             "parameters": {"type": "object", "properties": props, "required": req}}}


TOOLS = [
    _fn("get_leaderboard", "Top runs (design + rhoR) at the current wavelength.", {"k": {"type": "integer"}}, []),
    _fn("validate_design", "Check a design against the challenge rules (energy is rescaled automatically).", {"design": _D}, ["design"]),
    _fn("run_variations", "Best way to test a hypothesis: run up to 4 controlled edits of the current best design "
        "(factors are multiplicative, 1 = unchanged). Energy is re-fitted to budget with the 330 TW cap.",
        {"variations": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
            "dt_radius_factor": {"type": "number"}, "thickness_factors": {"type": "array", "items": {"type": "number"}},
            "foot_power_factor": {"type": "number"}, "time_shift_ns": {"type": "number"},
            "rationale": {"type": "string"}}}}}, ["variations"]),
    _fn("run_designs", "Simulate up to 4 designs in MULTI and wait for rhoR.",
        {"designs": {"type": "array", "items": _D, "maxItems": 4}}, ["designs"]),
]


def _chat(key, messages, tools=None, timeout=90):
    body = {"model": MODEL, "messages": messages, "temperature": 0.4}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["choices"][0]["message"]


def _norm(raw, wl):
    """LLM json -> rule-checked design with energy rescaled to budget."""
    d = {"wavelength_nm": wl, "dt_radius_um": float(raw["dt_radius_um"]),
         "layers": [{"material": L["material"], "thickness_um": float(L["thickness_um"])} for L in raw["layers"]],
         "pulse": {"t_ns": [float(x) for x in raw["pulse"]["t_ns"]], "P_TW": [float(x) for x in raw["pulse"]["P_TW"]]}}
    d["pulse"] = rules.scale_to_budget(d)
    return d


def _brief(r):
    d = r["design"]
    return {"id": r["id"], "rhoR_gcm2": r.get("rhoR_gcm2"), "dt_radius_um": round(d["dt_radius_um"], 1),
            "layers": d["layers"], "pulse": {"t_ns": [round(t, 2) for t in d["pulse"]["t_ns"]],
                                             "P_TW": [round(p, 1) for p in d["pulse"]["P_TW"]]},
            "absorbed_frac": r.get("absorbed_frac"), "t_peak_ns": r.get("t_peak_ns")}


def _fit(t, P, budget):
    """Rescale to budget, clipping at the power cap and redistributing (as param.pulse_from)."""
    cap = rules.P_MAX_TW * 0.9995
    for _ in range(40):
        P = [min(cap, p * budget / rules.pulse_energy_MJ(t, P)) for p in P]
        if abs(rules.pulse_energy_MJ(t, P) - budget) < 0.002 * budget:
            break
    return P


def variation(best, v, wl):
    """Apply a controlled edit to a design dict -> new design dict (not yet validated)."""
    d = {"wavelength_nm": wl, "dt_radius_um": best["dt_radius_um"] * float(v.get("dt_radius_factor", 1)),
         "layers": [dict(L) for L in best["layers"]]}
    for L, f in zip(d["layers"], v.get("thickness_factors") or []):
        L["thickness_um"] *= float(f)
    t, P = list(best["pulse"]["t_ns"]), list(best["pulse"]["P_TW"])
    pmax, ff, sh = max(P), float(v.get("foot_power_factor", 1)), float(v.get("time_shift_ns", 0))
    P = [p * ff if 0 < i < len(P) - 1 and p < 0.2 * pmax else p for i, p in enumerate(P)]
    if sh:  # shift everything after the foot start; keep order, spacing and the 15 ns window
        t = t[:2] + [min(14.9, max(t[1] + 0.1, x + sh)) for x in t[2:]]
        keep = [0, 1] + [i for i in range(2, len(t)) if t[i] - t[i - 1] >= 0.1 - 1e-9]
        t, P = [t[i] for i in keep], [P[i] for i in keep]
        if P[-1] != 0:
            t, P = t + [min(15.0, t[-1] + 0.1)], P + [0.0]
    d["pulse"] = {"t_ns": t, "P_TW": _fit(t, P, rules.WAVELENGTHS[wl])}
    return d


def _launch(ds, ctx):
    started = []
    for d in ds:
        if isinstance(d, str):
            started.append({"error": d})
            continue
        run, v = ctx["start_run"](d)
        started.append(run if v["ok"] else {"error": run.get("error")})
    t0 = time.time()
    while time.time() - t0 < 600 and any(r.get("status") in ("queued", "running") for r in started):
        time.sleep(2)
    return [_brief(r) if r.get("status") == "done" else {"id": r.get("id"), "status": r.get("status", "invalid"),
                                                          "error": r.get("error")} for r in started]


def _queue(items, ctx):
    """Plan mode: validate and collect instead of launching. items = [(kind, args, design-or-error)]."""
    out = []
    for kind, args, d in items:
        v = ctx["validate"](d) if isinstance(d, dict) else {"ok": False, "errors": [{"msg": d}]}
        it = {"kind": kind, "args": args, "valid": bool(v["ok"]),
              "reason": "; ".join(e["msg"] for e in v.get("errors", [])) or None}
        if isinstance(d, dict):
            it["design"] = d
        ctx["plan"].append(it)
        out.append({"valid": it["valid"], "reason": it["reason"]})
    return {"status": f"queued for approval: {len(ctx['plan'])} designs", "items": out}


def _tool(name, args, wl, ctx):
    if name == "get_leaderboard":
        done = [r for r in ctx["runs"].values() if r["status"] == "done" and r["design"].get("wavelength_nm") == wl]
        done.sort(key=lambda r: -(r.get("rhoR_gcm2") or 0))
        return [_brief(r) for r in done[: int(args.get("k", 3))]]
    if name == "validate_design":
        try:
            return ctx["validate"](_norm(args["design"], wl))
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            return {"ok": False, "errors": [{"field": "design", "rule": "parse", "msg": str(e)}]}
    if name == "run_variations":
        best = ctx.get("best", lambda w: None)(wl)
        if not best:
            return {"error": "no best design yet; use run_designs"}
        ds = []
        for v in args.get("variations", [])[:4]:
            d = variation(best, v, wl)
            d.update(source="agent", rationale=str(v.get("rationale", ""))[:300])
            ds.append(d)
        if ctx.get("plan") is not None:
            return _queue([("variation", v, d) for v, d in zip(args.get("variations", []), ds)], ctx)
        return _launch(ds, ctx)
    if name == "run_designs":
        ds = []
        for raw in args.get("designs", [])[:4]:
            try:
                d = _norm(raw, wl)
                d.update(source="agent", rationale=str(raw.get("rationale", ""))[:300])
                ds.append(d)
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
                ds.append(f"unparseable design: {e}")
        if ctx.get("plan") is not None:
            return _queue([("design", r, d) for r, d in zip(args.get("designs", []), ds)], ctx)
        return _launch(ds, ctx)
    return {"error": f"unknown tool {name}"}


def run_agent(text, wl, ctx):
    """Tool loop; returns the final explanation text. Every step goes to ctx['log'] (SSE)."""
    key, say = ctx.get("key"), ctx["log"]
    if not key:
        say("warn", "agent: no OPENAI_API_KEY configured")
        return None
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Wavelength {wl} nm (budget {rules.WAVELENGTHS[wl]} MJ). Hypothesis: {text}"}]
    for step in range(MAX_STEPS):
        try:
            m = _chat(key, msgs, TOOLS)
        except Exception as e:  # noqa: BLE001
            say("error", f"agent: LLM call failed ({type(e).__name__})")
            return None
        msgs.append({k: v for k, v in m.items() if k in ("role", "content", "tool_calls")})
        calls = m.get("tool_calls") or []
        if not calls:
            say("info", f"agent: {m.get('content', '')}")
            return m.get("content")
        for c in calls:
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            say("info", f"agent step {step + 1}: {name}")
            out = _tool(name, args, wl, ctx)
            if name == "run_designs":
                say("info", "agent: results " + ", ".join(f"{o.get('rhoR_gcm2')}" for o in out))
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out)[:12000]})
    say("warn", "agent: step limit reached")
    return None


# ---------------------------------------------------------------- plan / approve
SEC_PER_RUN, N_PARALLEL = 6, 2


def plan_agent(text, wl, ctx, plan_id):
    """Ask -> Plan: run the tool loop in plan mode (nothing launches); returns the plan object."""
    ctx = dict(ctx, plan=[])
    hyp = run_agent(text, wl, ctx)
    n = sum(it["valid"] for it in ctx["plan"])
    return {"plan_id": plan_id, "text": text, "wavelength_nm": wl, "items": ctx["plan"], "n_runs": n,
            "est_seconds": n * SEC_PER_RUN / N_PARALLEL, "hypothesis": hyp, "status": "planned", "verdict": None}


def approve(plan, ctx):
    """Approve -> Run -> Explain: launch exactly the stored valid items, then one LLM verdict vs. the best."""
    wl = plan["wavelength_nm"]
    prior = _tool("get_leaderboard", {"k": 1}, wl, ctx)
    res = _launch([it["design"] for it in plan["items"] if it["valid"]], ctx)
    plan["results"] = res
    base = prior[0]["rhoR_gcm2"] if prior else None
    try:
        verdict = _chat(ctx["key"], [
            {"role": "system", "content": "You are a fusion-design analyst. Reply in 2-3 sentences."},
            {"role": "user", "content": f"Hypothesis: {plan['text']}\nCurrent best rhoR before these runs: {base}.\n"
             f"New results: {json.dumps(res)[:6000]}\nCompare with the best as rhoR deltas in %."}])["content"]
    except Exception as e:  # noqa: BLE001
        verdict = f"verdict unavailable ({type(e).__name__})"
    plan["verdict"], plan["status"] = verdict, "done"
    ctx["log"]("info", f"agent verdict: {verdict}")
    return verdict


# ---------------------------------------------------------------- triage
CR_MAX = 25.0          # convergence ratio above which 1D results are not credible
STAG_DELAY_NS = 20.0   # stagnation later than this after laser off is suspect
ABS_MIN = 0.05         # absorbed fraction below this = energy accounting problem
SPIKE_RATIO = 1.5      # single-dump rhoR peak vs both neighbours
T_END_NS = 99.0        # peak at/after this = peak at end of window


def physics_checks(r):
    """Rule-based physical-plausibility warnings for one run (human-readable strings)."""
    w = []
    d, tp = r.get("design") or {}, r.get("t_peak_ns")
    Rp = r.get("R_peak_um")
    if d.get("dt_radius_um") and Rp and d["dt_radius_um"] / Rp > CR_MAX:
        w.append(f"high convergence ratio CR={d['dt_radius_um'] / Rp:.0f}: 1D-only, Rayleigh-Taylor would degrade in 3D")
    t, P = (d.get("pulse") or {}).get("t_ns"), (d.get("pulse") or {}).get("P_TW")
    if tp and t and P:
        off = max((ti for ti, p in zip(t, P) if p > 0), default=None)
        if off is not None and tp - off > STAG_DELAY_NS:
            w.append(f"late stagnation ({tp - off:.0f} ns after laser off), check it is not a rebound artefact")
    a = r.get("absorbed_frac")
    if a is not None and (a > 1 or a < ABS_MIN):
        w.append(f"absorbed fraction {a:.3g} outside [{ABS_MIN}, 1]: check energy accounting")
    y = (r.get("profiles") or {}).get("rhoR_t") or []
    i = max(range(len(y)), key=y.__getitem__) if y else None
    if i is not None and 0 < i < len(y) - 1 and y[i] > SPIKE_RATIO * max(y[i - 1], y[i + 1]):
        w.append("single-dump spike in rhoR(t): peak is one sample, likely numerical")
    if tp is not None and tp >= T_END_NS:
        w.append("peak at end of window: true maximum may be beyond the simulated time")
    return w


def triage(runs, key=None, top=0.2):
    """Flag runs for human review. Rules decide the flags; the LLM only phrases a reason."""
    done = [r for r in runs if r.get("status") == "done" and r.get("rhoR_gcm2")]
    flags = []
    by_wl = {}
    for r in done:
        by_wl.setdefault(r["design"]["wavelength_nm"], []).append(r)
    for wl, rs in by_wl.items():
        rs.sort(key=lambda r: -r["rhoR_gcm2"])
        budget, cut = rules.WAVELENGTHS[wl], rs[max(0, int(len(rs) * top) - 1)]["rhoR_gcm2"]
        common = {}
        for r in rs[: max(1, int(len(rs) * top))]:
            sig = "+".join(L["material"] for L in r["design"]["layers"])
            common[sig] = common.get(sig, 0) + 1
        for i, r in enumerate(rs):
            why = []
            e = r.get("laser_MJ_reported")
            if e and abs(e / budget - 1) > rules.ENERGY_TOL:
                why.append(("suspicious", f"reported energy {e:.3f} MJ vs budget {budget}"))
            a = r.get("absorbed_frac")
            if a is not None and not 0 < a <= 1:
                why.append(("suspicious", f"absorbed fraction {a}"))
            if r.get("t_peak_ns") and r["t_peak_ns"] > 60:
                why.append(("suspicious", f"late rhoR peak at {r['t_peak_ns']} ns"))
            phys = physics_checks(r)
            why += [("suspicious", "physics: " + p) for p in phys]
            if i < 3:
                why.append(("promising", f"top-{i + 1} at {wl} nm: re-score at scoring zoning"))
            sig = "+".join(L["material"] for L in r["design"]["layers"])
            if r["rhoR_gcm2"] >= cut and common.get(sig, 0) <= 1 and len(common) > 1:
                why.append(("novel", f"uncommon recipe {sig} in the top {int(top * 100)}%"))
            for kind, reason in why:
                f = {"run_id": r["id"], "wavelength_nm": wl, "kind": kind, "reason": reason,
                     "rhoR_gcm2": r["rhoR_gcm2"]}
                if reason.startswith("physics: "):
                    f["physics"] = phys
                flags.append(f)
    if key and flags:
        try:
            m = _chat(key, [{"role": "system", "content": "ICF physicist. For each flagged run give ONE short physics comment "
                             "(<=20 words) on what a human should check. Return JSON list of strings, same order."},
                            {"role": "user", "content": json.dumps(flags[:20])}], timeout=40)
            notes = json.loads(m["content"].strip().strip("`").removeprefix("json"))
            for f, n in zip(flags, notes):
                f["llm_note"] = str(n)[:200]
        except Exception:  # noqa: BLE001  - notes are optional garnish
            pass
    return flags


# ---------------------------------------------------------------- chat
CHAT_SYSTEM = (
    "You are a concise ICF physicist assistant inside the design cockpit. Answer ONLY from the data and background given "
    "below. If something is not in the data, say so. Never invent run numbers, rhoR values or run ids.\n"
    "Background: objective is rhoR = 3M/(4*pi*R^2) over >=50% of the DT mass (volume-averaged, g/cm2). Simulations are "
    "MULTI 1D with inverse-bremsstrahlung absorption only (no LPI, hot electrons or Rayleigh-Taylor). Budgets: 351 nm 1.0 MJ, "
    "527 nm 1.5 MJ, 1053 nm 2.0 MJ; power cap 330 TW; pulse window 0-15 ns."
)
CHAT_HISTORY, CHAT_Q_MAX = 8, 2000


def _chat_context(runs, flags):
    lines = []
    for wl in sorted(rules.WAVELENGTHS):
        done = [r for r in runs if r.get("status") == "done" and r.get("rhoR_gcm2")
                and (r.get("design") or {}).get("wavelength_nm") == wl]
        if not done:
            lines.append(f"{wl} nm: no completed runs")
            continue
        r = max(done, key=lambda r: r["rhoR_gcm2"])
        d = r["design"]
        P = (d.get("pulse") or {}).get("P_TW") or [0]
        Rp = r.get("R_peak_um")
        cr = f"{d['dt_radius_um'] / Rp:.1f}" if d.get("dt_radius_um") and Rp else "n/a"
        layers = "+".join(f"{L['material']} {L['thickness_um']:g}um" for L in d.get("layers", []))
        lines.append(f"{wl} nm best (run {r.get('id')}, {len(done)} done): rhoR={r['rhoR_gcm2']:.3f} g/cm2, "
                     f"R_DT={d.get('dt_radius_um')} um, layers={layers}, peak power={max(P):.0f} TW, "
                     f"t_peak={r.get('t_peak_ns')} ns, convergence R_DT/R_peak={cr}, "
                     f"physics warnings={physics_checks(r) or 'none'}")
    if flags:
        lines.append("Top triage flags: " + "; ".join(
            f"{f['run_id']} [{f['kind']}] {f['reason']}" for f in flags[:8]))
    return "\n".join(lines)


def chat(question, history, ctx):
    """Plain completion (no tools) answering a question from the current run data. Returns {"answer": str}."""
    q = str(question or "").strip()[:CHAT_Q_MAX]
    runs = list(ctx.get("runs") or [])
    flags = sorted(triage(runs), key=lambda f: (f["kind"] != "suspicious", -f["rhoR_gcm2"]))
    msgs = [{"role": "system", "content": CHAT_SYSTEM + "\n\nCurrent data:\n" + _chat_context(runs, flags)}]
    for h in (history or [])[-CHAT_HISTORY:]:
        if isinstance(h, dict) and h.get("role") in ("user", "assistant") and h.get("content"):
            msgs.append({"role": h["role"], "content": str(h["content"])[:CHAT_Q_MAX]})
    msgs.append({"role": "user", "content": q})
    m = _chat(ctx["key"], msgs, timeout=60)
    return {"answer": (m.get("content") or "").strip()}
