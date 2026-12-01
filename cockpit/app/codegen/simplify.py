"""Claude API: back to 2 tabs (Design, Leaderboard), carbon support, replay imported runs."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import APP, SPEC, SYS, FMT, src, write_files, claude_long  # noqa: E402

CORE = APP.parent / "sim" / "mf" / "core.py"
EDITFMT = ("For EXISTING files output edits as:\n=== EDIT: <path relative to app/, or ../sim/mf/core.py> ===\n"
           "<<<<<<< SEARCH\n<exact existing lines, unique>\n=======\n<replacement>\n>>>>>>> REPLACE\n"
           "=== END EDIT ===\nSEARCH must match the current file byte-for-byte. Keep edits minimal.")

TASK = f"""{SPEC}

The user (owner) wants the app SIMPLE again. Implement exactly:

A) UI: only TWO tabs in the top nav: DESIGN and LEADERBOARD (remove RESULTS, AGENT and
   PARAMETERS nav pills). Remove the optimiser views (sections view-results, view-agent)
   and the <script>/<link> tags of optimiser.js, optimiser_agent.js, optimiser.css from
   index.html, including the API-base widget (status dot "API", input
   "http://localhost:8001", "Set" button, "offline"). Keep physics_ui.js and
   leaderboard.css. #params and unknown hashes must route to #design. app.js must not
   reference removed elements (guard any lookups so nothing throws). The design tab keeps
   manual entry AND the "Ask the AI" agent card. Leaderboard keeps filters.

B) Carbon support in the simulation (team decision: Carbon at graphite-like 2.0 g/cc
   with MULTI's distributed tables 'Carbon' is allowed, not HDC). In ../sim/mf/core.py:
   RHO["C"] = 2.0; FAMILY_OF["C"] = "al" (20-group family, combinable with Al, never with
   Be); MATERIAL_BLOCKS[("C","al")] mirroring this verified block (same ids, file
   '{{T}}Carbon'):
{(APP / 'codegen' / 'carbon_block.txt').read_text(encoding='utf-8')}
   The mixed-family error message should mention Be vs Al/C. runner.PARAMS materials ->
   ["Be","Al","C"], free-parameter note updated. Designer layer material select offers C.
   The cockpit's AI designer may use C too (update the allowed materials in runner's
   ai_design_validated prompt and llm.DESIGN_SCHEMA "material": "Be"|"Al"|"C").

C) Clicking an imported optimiser/submission row in the leaderboard must show the full
   animated result. Add to runner.py: replay(imported_id) -> rid. It loads
   importer.get_imported(id), builds a form (name "<original name> (replay)", wavelength,
   r_dt_um, layers, pulse {{mode:"table", table:[[t,P],...], scale_to_budget:false}},
   zoning {{mode: "scoring" if source=="submission" else "coarse"}}, hypothesis "Replay of
   imported run <id>") and calls submit(form, ai_validation=True). Persist the mapping
   imported_id -> rid in APP_RUNS/"replays.json" (thread-safe); reuse an existing replay rid
   if its meta exists and status != "failed". If submit returns rule errors, return them.
   meta of the replay gets "replay_of": imported_id. server.py: POST /api/replay/<id>
   -> {{"id": rid}} or 400 {{"errors": [...]}}; GET /api/run/<opt id> adds "replay_id" if a
   replay exists. app.js: when the run detail of an imported run opens, show its imported
   header/KPIs and immediately call POST /api/replay/<id>, then render the replay run's
   detail (status stepper, animation, plots, AI panels) below/in place - i.e. reuse the
   normal run-detail rendering with the replay rid while keeping a line "Re-simulated in
   the cockpit from imported run <id> (original ρR x.xxx)". Leaderboard should not list
   replay runs twice: runner.leaderboard() skips cockpit rows whose meta has replay_of.

{EDITFMT}
New files (if any): {FMT}"""


def apply_edits(text: str) -> list[str]:
    done = []
    for m in re.finditer(r"=== EDIT: (.+?) ===\n(.*?)\n=== END EDIT ===", text, re.S):
        rel = m.group(1).strip().removeprefix("app/")
        p = (APP / rel).resolve()
        s = p.read_text(encoding="utf-8")
        for b in re.finditer(r"<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE", m.group(2), re.S):
            old, new = b.group(1), b.group(2)
            if s.count(old) != 1:
                print(f"  !! {rel}: SEARCH matched {s.count(old)}x, skipped:\n{old[:300]}")
                continue
            s = s.replace(old, new)
            done.append(rel)
        p.write_text(s, encoding="utf-8")
    return done


if __name__ == "__main__":
    ctx = (src("runner.py", "server.py", "importer.py", "llm.py", "static/index.html", "static/app.js")
           + f"\n=== FILE: ../sim/mf/core.py ===\n{CORE.read_text(encoding='utf-8')}\n=== END FILE ===")
    t = claude_long(SYS, f"{TASK}\n\nCURRENT FILES:\n{ctx}", max_tokens=64000)
    print("new files:", write_files(t, "simplify"))
    print("edited:", apply_edits(t))
