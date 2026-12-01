"""Fusion challenge tests. Run: python tests/test_fusion.py  (or pytest)."""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nextexp.fusion import deck, rules, runner  # noqa: E402


def design(wl=351, mats=(("Be", 30.0),), R=1000.0):
    t = [0, 0.2, 3, 6, 9, 10.5, 11, 12, 13, 14, 15]
    p = [0, 10, 10, 30, 100, 250, 250, 250, 250, 250, 0]
    d = {"wavelength_nm": wl, "dt_radius_um": R, "layers": [{"material": m, "thickness_um": x} for m, x in mats],
         "pulse": {"t_ns": t, "P_TW": p}}
    d["pulse"] = rules.scale_to_budget(d)
    return d


def test_rules():
    assert rules.validate(design())["ok"]
    bad = design(mats=(("CH", 30.0),))
    assert not rules.validate(bad)["ok"]
    hi = design()
    hi["pulse"]["P_TW"][5] = 400.0
    assert any(e["rule"] == "max_power" for e in rules.validate(hi)["errors"])
    off = copy.deepcopy(design())
    off["pulse"]["P_TW"] = [x * 1.1 for x in off["pulse"]["P_TW"]]
    assert any(e["rule"] == "energy_budget" for e in rules.validate(off)["errors"])


def test_deck_fixed_settings():
    d = design()
    txt = deck.write_deck(d)
    for s in ("igeo=3", "flf=0.06", "model=0", "zmin=0.1", "iradia=1", "ileft=1", "iright=0", "betal=0.",
              "alphar=0.", "itype=4", "nr=100", "bexp=8.0", "texit=100e-9", "wl=3.51000000e-05"):
        assert s in txt, s
    R0 = (1000 + 30) * 1e-4
    assert f"rmax={3.55 * R0:.8e}" in txt and f"fwhm={1.78 * R0:.8e}" in txt
    assert max(len(line) for line in txt.splitlines()) <= 80
    sc = deck.layer_plan(d, scoring=True)
    assert sc[0][2] == 400 and sc[1][2] == 200  # 30um / 0.15um
    for mats in ((("W", 5.0), ("C", 5.0)), (("Be", 5.0), ("Al", 5.0))):
        try:
            deck.write_deck(design(mats=mats))
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {mats}")


def test_integration():
    if not runner.available():
        print("skip: WSL/MULTI binary missing")
        return
    for wl, mat in ((351, "Be"), (527, "Al"), (1053, "C")):
        d = design(wl, ((mat, 30.0),))
        assert rules.validate(d)["ok"]
        r = runner.run(d, use_cache=False)
        assert r["status"] == "done", r
        assert r["rhoR_gcm2"] > 0
        p = r["profiles"]
        assert len(p["t_ns"]) <= 100 and len(p["r_um"][0]) <= 100 and len(p["material_idx"]) == len(p["rho_gcc"][0])
        print(wl, mat, r["runtime_s"], r["rhoR_gcm2"])




def test_scoring_dt_bout_default():
    seen = []
    orig = runner.D.write_deck
    runner.D.write_deck = lambda d, **kw: (seen.append(kw["dt_bout_ns"]), (_ for _ in ()).throw(ValueError("stop")))[1]
    try:
        runner.run(design(), scoring=True)
        runner.run(design())
    finally:
        runner.D.write_deck = orig
    assert seen == [0.05, 0.4]


def test_physics_checks():
    from nextexp import agent
    run = {"id": "x", "design": {"dt_radius_um": 1000.0, "wavelength_nm": 351,
                                 "pulse": {"t_ns": [0, 1, 10, 10.2], "P_TW": [0, 50, 50, 0]}},
           "rhoR_gcm2": 1.0, "R_peak_um": 20.0, "t_peak_ns": 99.5, "absorbed_frac": 1.2,
           "profiles": {"rhoR_t": [0.1, 0.2, 1.0, 0.3, 0.2]}}
    w = agent.physics_checks(run)
    assert len(w) == 5, w
    ok = dict(run, R_peak_um=100.0, t_peak_ns=12.0, absorbed_frac=0.8, profiles={"rhoR_t": [0.1, 0.5, 0.9, 0.8]})
    assert agent.physics_checks(ok) == []


def test_chat_context_and_history_cap():
    from nextexp import agent
    run = {"id": "r1", "status": "done", "rhoR_gcm2": 1.234, "R_peak_um": 50.0, "t_peak_ns": 14.0, "absorbed_frac": 0.8,
           "design": {"wavelength_nm": 351, "dt_radius_um": 800.0, "layers": [{"material": "Be", "thickness_um": 30.0}],
                      "pulse": {"t_ns": [0, 1, 14, 15], "P_TW": [0, 100, 300, 0]}}}
    seen = {}
    orig = agent._chat
    agent._chat = lambda key, messages, tools=None, timeout=90: seen.update(m=messages) or {"content": " fake "}
    try:
        hist = [{"role": "user" if i % 2 else "assistant", "content": f"h{i}"} for i in range(20)]
        out = agent.chat("why?" + "x" * 3000, hist, dict(key="k", runs=[run]))
    finally:
        agent._chat = orig
    m = seen["m"]
    assert out == {"answer": "fake"}
    assert "1.234" in m[0]["content"] and "300 TW" in m[0]["content"]
    assert len(m) == 1 + 8 + 1 and m[1]["content"] == "h12"
    assert len(m[-1]["content"]) == 2000


def test_agent_plan_then_approve():
    from nextexp import agent
    best = design()
    call = {"id": "c1", "function": {"name": "run_variations",
                                     "arguments": '{"variations": [{"dt_radius_factor": 1.05}, {"foot_power_factor": 1.2}]}'}}
    replies = iter([{"content": None, "tool_calls": [call]}, {"content": "Bigger DT may help."}, {"content": "+3% vs best."}])
    started = []

    def start_run(d):
        started.append(d)
        return {"id": f"r{len(started)}", "status": "done", "design": d, "rhoR_gcm2": 1.0}, {"ok": True}

    ctx = dict(validate=rules.validate, start_run=start_run, runs={}, log=lambda lv, m: None, key="k", best=lambda w: best)
    orig = agent._chat
    agent._chat = lambda key, messages, tools=None, timeout=90: next(replies)
    try:
        plan = agent.plan_agent("try it", 351, ctx, "p1")
        assert started == [] and plan["n_runs"] == 2 and plan["hypothesis"] == "Bigger DT may help."
        assert [i["kind"] for i in plan["items"]] == ["variation"] * 2 and all(i["valid"] for i in plan["items"])
        assert plan["est_seconds"] == 2 * agent.SEC_PER_RUN / agent.N_PARALLEL
        assert agent.approve(plan, ctx) == "+3% vs best."
    finally:
        agent._chat = orig
    assert started == [i["design"] for i in plan["items"]] and plan["verdict"] == "+3% vs best."


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
