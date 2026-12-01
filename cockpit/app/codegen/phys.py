"""Physics-feasibility pipeline through the APIs.

python app/codegen/phys.py research   # Claude Opus 5.5 (+web search) -> PHYSICS_RESEARCH.md
python app/codegen/phys.py build      # Claude writes app/physics.py + integrates warnings
python app/codegen/phys.py crosscheck # GPT-5.5 cross-checks research + code, outputs fixes
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import APP, SPEC, SYS, FMT, src, write_files, gpt_long, LOG  # noqa: E402
import llm  # noqa: E402

RES = APP / "codegen" / "PHYSICS_RESEARCH.md"
CORE = (APP.parent / "sim" / "mf" / "core.py").read_text(encoding="utf-8")

TOPIC = f"""{llm.BRIEF}

Design space the user can set (see runner.build_design): wavelength slot (351/527/1053 nm with
1.0/1.5/2.0 MJ), solid DT radius R_DT (um), ablator layers (Be 1.85 g/cc or Al 2.70 g/cc,
any number/order/thickness), laser pulse P(t) table in 0-15 ns (<=330 TW), zoning.
Laser deposition: 3D ray tracing, super-Gaussian order 8 beam, fwhm = 1.78 R0."""


def claude_research(prompt: str) -> str:
    c = llm._claude_client()
    kw = dict(model=llm.CLAUDE_MODEL, max_tokens=32000, system=SYS + " You are also an expert "
              "in inertial confinement fusion physics.",
              messages=[{"role": "user", "content": prompt}])
    try:
        with c.messages.stream(tools=[{"type": "web_search_20250305", "name": "web_search",
                                       "max_uses": 25}], **kw) as s:
            msg = s.get_final_message()
    except Exception as e:  # noqa: BLE001
        print("web search unavailable, falling back:", e)
        with c.messages.stream(**kw) as s:
            msg = s.get_final_message()
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def research():
    p = (f"{TOPIC}\n\nResearch (use web search; cite sources with URLs) everything relevant to "
         "deciding which parameter COMBINATIONS of this design space are physically/technically "
         "possible and which are not, for laser direct drive of a solid cryogenic DT sphere. "
         "Cover at least: laser-plasma instability thresholds (SRS, SBS, TPD, CBET) vs "
         "I*lambda^2 and wavelength, hot-electron preheat; laser intensity on target vs "
         "radius/power; ablation pressure scaling and the ~100 Mbar/hydro limits; "
         "Rayleigh-Taylor stability (in-flight aspect ratio, ablator thickness, convergence "
         "ratio limits for 1D credibility, implosion velocity); ablator burn-through and mass "
         "ablation rate vs thickness, Be vs Al (radiative preheat, Z); shock timing and "
         "adiabat, pulse rise-time/power-slew limits of real lasers (NIF, OMEGA, frequency "
         "conversion and 1053/527/351 damage-threshold fluence limits); cryogenic DT ice limits "
         "(maximum solid sphere size, layering, target fabrication, Be/Al coating "
         "thickness limits); laser beam/target size coupling (spot vs target radius); "
         "numerical credibility of MULTI-IFE 1D results (zoning, flux limiter 0.06).\n\n"
         "Then produce a TABLE of concrete, quantitative feasibility rules usable in code: "
         "rule id, quantity and formula from design inputs (R_DT, layers, P(t), lambda, E), "
         "threshold for WARNING and for NOT-POSSIBLE, justification and source. Only include "
         "rules computable BEFORE running from the inputs, plus a second short table of rules "
         "checkable AFTER a run from: peak DT density, implosion velocity, convergence "
         "R_DT/R_peak, t_peak, laser energy reported. Be quantitative and conservative; do not "
         "invent numbers—say when a threshold is a judgement call. Markdown.")
    notes = claude_research(p + "\n\nIn THIS step: search thoroughly and output dense research "
                            "notes: every relevant number with its source URL. Tables come later.")
    (APP / "codegen" / "PHYSICS_NOTES.md").write_text(notes, encoding="utf-8")
    print("notes chars:", len(notes))
    t = __import__("gen").claude_long(SYS, f"{p}\n\nYour research notes (with sources):\n{notes}"
                                      "\n\nNow write the COMPLETE final markdown report with both "
                                      "rule tables. Keep source URLs.", max_tokens=64000)
    RES.write_text(t, encoding="utf-8")
    print("research chars:", len(t))


def build():
    r = RES.read_text(encoding="utf-8")
    p = (f"{SPEC}\n\nPhysics research (rules table):\n{r}\n\nCurrent code:\n"
         f"{src('runner.py', 'static/app.js')}\n\nCore toolkit (read-only):\n{CORE}\n\n"
         "TASK:\n1. Write NEW file app/physics.py: pure functions, numpy only.\n"
         "   `assess_design(d) -> list[dict]` where d is core.Design (fields wavelength_nm, "
         "r_dt_um, layers [(mat, um)], pulse [(t_ns, P_TW)], r0_um property, energy_kj()).\n"
         "   `assess_result(d, result: dict) -> list[dict]` where result has keys "
         "score_g_cm2, t_peak_ns, r_peak_um, mass_frac, rho_max_g_cc, v_imp_kms, "
         "laser_MJ_reported (values may be None).\n"
         "   Each finding: {\"level\": \"impossible\"|\"warning\"|\"info\", \"id\": str, "
         "\"title\": short str, \"detail\": str with the computed value and threshold, "
         "\"source\": short citation}. Implement every rule from the research tables that is "
         "computable. Never raise: guard against zero/None/empty layers.\n"
         "2. Modify app/runner.py minimally: preview() adds key \"physics\": "
         "physics.assess_design(d); submit() stores meta[\"physics\"] = assess_design list; "
         "after the run (where meta[\"result\"] is set) store meta[\"physics_result\"] = "
         "physics.assess_result(d, meta[\"result\"]); include both lists in summary_for_ai so "
         "the AI validators see them. Do NOT block runs on physics findings (warnings only).\n"
         "3. Modify app/static/app.js: in the design preview show a 'Physics feasibility' "
         "list (impossible = red with label 'NOT PHYSICALLY POSSIBLE', warning = amber, info = "
         "grey; title, detail, source) and if any 'impossible' show a banner above the Run "
         "button 'This combination is not physically possible: …' (run still allowed). In the "
         "run detail view show both meta.physics and meta.physics_result lists the same way, "
         "and in the leaderboard show a small red '⚠ physics' badge for runs whose physics or "
         "physics_result contains an 'impossible' finding (leaderboard rows come from "
         "runner.leaderboard(): add a boolean field 'phys_impossible' there).\n"
         "   Use textContent / escaping. Reuse existing CSS classes; inline styles only if "
         "needed. Also write a copy of the rules table as app/PHYSICS_RULES.md.\n"
         f"{FMT}\nOutput: app/physics.py, app/runner.py, app/static/app.js, app/PHYSICS_RULES.md.")
    t = __import__("gen").claude_long(SYS, p, max_tokens=64000)
    print("Claude wrote:", write_files(t, "phys_build"))


def crosscheck():
    p = (f"{TOPIC}\n\nClaude Opus 5.5 researched physical feasibility and wrote code. "
         "Cross-check rigorously as an ICF physicist and engineer: verify every formula, unit "
         "conversion (um/cm, TW/W, W/cm^2, I*lambda^2 in W um^2/cm^2), threshold and citation "
         "against your knowledge; flag invented or wrong numbers; check the code implements "
         "the rules correctly and never crashes. Output corrected files in full ONLY for files "
         "you change (app/physics.py, app/PHYSICS_RULES.md). End with\n=== NOTES ===\n"
         f"bullet list of every disagreement and fix.\n{FMT}\n\n"
         f"RESEARCH:\n{RES.read_text(encoding='utf-8')}\n\nFILES:\n{src('physics.py', 'PHYSICS_RULES.md')}"
         f"\n\nCore toolkit (read-only):\n{CORE}")
    t = gpt_long(SYS, p, max_tokens=64000)
    print("GPT changed:", write_files(t, "phys_gpt"))
    notes = t.split("=== NOTES ===")[-1].strip() if "=== NOTES ===" in t else "(no notes)"
    (APP / "codegen" / "PHYSICS_CROSSCHECK.md").write_text(notes, encoding="utf-8")
    print(notes[:4000])


if __name__ == "__main__":
    {"research": research, "build": build, "crosscheck": crosscheck, "ui": lambda: None}[sys.argv[1]]()


def ui():
    p = (f"{SPEC}\n\nBackend now returns physics findings: POST /api/preview response has key "
         "\"physics\": list of {level:'impossible'|'warning'|'info', id, title, detail, source}; "
         "GET /api/run/<id> meta has \"physics\" (pre-run) and \"physics_result\" (post-run) lists; "
         "GET /api/runs rows may have boolean \"phys_impossible\".\n\nExisting frontend (DO NOT edit "
         f"app.js):\n{src('static/index.html', 'static/app.js')}\n\nWrite NEW file "
         "app/static/physics_ui.js (plain script, loaded after app.js) that: wraps window.fetch to "
         "observe JSON responses of /api/preview and /api/run/<id> (clone the response, never "
         "break the original); renders a 'Physics feasibility' panel (impossible = red label "
         "'NOT PHYSICALLY POSSIBLE', warning = amber, info = grey; title, detail, source) placed "
         "next to the design preview (inside the preview panel / after its error list), and a red "
         "banner above the Run simulation button when any 'impossible' exists (run stays "
         "allowed); on the run detail view renders both lists (pre-run and post-run) after the "
         "KPI row; on leaderboard rows with phys_impossible adds a small red '⚠ physics' badge "
         "(observe /api/runs and use a MutationObserver keyed by run id links/rows). Find the "
         "anchor elements by inspecting index.html/app.js ids and classes. Inline styles only, "
         "escape all text (textContent). Also output app/static/index.html in full with one "
         f"added <script src=\"/static/physics_ui.js\"></script> after the last existing script.\n{FMT}")
    t = __import__("gen").claude_long(SYS, p, max_tokens=64000)
    print("Claude wrote:", write_files(t, "phys_ui"))


if len(sys.argv) > 1 and sys.argv[1] == "ui":
    ui()
