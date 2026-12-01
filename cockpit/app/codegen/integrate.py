"""Cockpit <-> nextexp optimiser wiring through the APIs (Claude writes, GPT reviews).
python app/codegen/integrate.py <repo_root> build|review
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import APP, SYS, FMT, src, write_files, claude_long, gpt_long  # noqa: E402

REPO = Path(sys.argv[1])
rd = lambda p: (REPO / p).read_text(encoding="utf-8")  # noqa: E731
CTX = (f"TASK BRIEF:\n{rd('docs/FRIEND_PROMPT.md')}\n\n{rd('docs/COCKPIT_INTEGRATION.md')}\n\n"
       f"contracts/types.ts:\n{rd('contracts/types.ts')}\n\nnextexp/api.py (backend, read-only):\n"
       f"{rd('nextexp/api.py')}\n\nExample GET /api/submission item:\n{rd('submission/1053.json')}")
RULES = """Constraints for YOUR code:
- Only ADD. Existing app.js/style.css stay untouched. New files: app/static/optimiser.js,
  app/static/optimiser_agent.js, app/static/optimiser.css. Output index.html in full with: <link> to optimiser.css,
  <script src="/static/optimiser.js"> after app.js, a new nav pill "RESULTS" (first) and
  "AGENT" linking to #results and #agent, and new <section> containers for views
  #results, #efficiency (can live inside #results), #agent. Look at how app.js does hash
  routing (it shows/hides view sections): optimiser.js must hook in without editing app.js
  (listen to hashchange itself, show its own sections and hide the others the same way
  app.js does - inspect class/attribute names used by app.js and index.html).
- API base: const API = localStorage.nextexpApi || 'http://localhost:8001'; show a small
  connection status dot + an input to change the base. If the backend is unreachable, show
  a clear message "Optimiser backend offline - start: python -c \\"from nextexp import api; api.main(8001)\\"".
- Views (priority order, follow FRIEND_PROMPT exactly): 1 Results/leaderboard per
  wavelength + pinned submission with trust badges from checks; 2 Implosion view for any
  run via /api/runs/<id>/profiles: r-t strata plot (material bands from material_idx,
  density shading), rhoR(t) below with laser pulse overlay, stagnation marked (reuse
  Plotly, dark panel style); 3 Efficiency frontier 3x3 from /api/efficiency; 4 Agent
  panel: text -> POST /api/agent mode plan -> poll GET /api/agent/plan/<id> -> plan card
  -> Approve -> live runs via EventSource /api/events -> verdict; chat box on /api/chat;
  5 compute pool cards from /api/compute polling 10 s; 6 optimiser convergence
  (best-so-far vs evaluations for a chosen campaign from /api/campaigns).
- Read field names ONLY from types.ts / api.py; be defensive about missing fields.
- Escape all text (textContent). Same visual language as style.css (Aptos, black panels,
  #E5EBED, orange #FF4D1A accents, pill buttons). Complete code, no TODOs."""


def build():
    from concurrent.futures import ThreadPoolExecutor
    base = (f"{CTX}\n\nEXISTING COCKPIT FRONTEND:\n{src('static/index.html', 'static/app.js')}\n\n{RULES}\n"
            "The work is split across parallel writers. Shared contract: index.html gets sections "
            "<section id=\"view-results\"> (results+implosion+efficiency) and <section id=\"view-agent\"> "
            "(agent+chat+compute+convergence) using the same class/attribute pattern as existing view "
            "sections; optimiser.js renders into #opt-results-root and #opt-agent-root inside them, "
            "exposes window.OPT = {API, api(path, opts), esc}. optimiser_agent.js (loaded after "
            "optimiser.js) renders the agent view using window.OPT. All CSS classes prefixed 'opt-'.\n")
    jobs = {"static/index.html": "Output ONLY app/static/index.html in full (existing content preserved, "
                                  "plus links/scripts optimiser.css, optimiser.js, optimiser_agent.js, nav pills, the 2 sections).",
            "static/optimiser.js": "Output ONLY app/static/optimiser.js: routing hook, API base/status, views 1-3 (results+submission badges, implosion view, efficiency).",
            "static/optimiser_agent.js": "Output ONLY app/static/optimiser_agent.js: views 4-6 (agent plan/approve/SSE/verdict + chat, compute pool, convergence).",
            "static/optimiser.css": "Output ONLY app/static/optimiser.css for all opt- classes used by both JS files (be generous)."}
    def one(item):
        f, task = item
        return f, claude_long(SYS, f"{base}\n{task}\n{FMT}", max_tokens=64000)
    with ThreadPoolExecutor(4) as ex:
        for f, t in ex.map(one, jobs.items()):
            print("Claude wrote:", write_files(t, "int_" + f.split("/")[-1]))


def review():
    p = (f"{CTX}\n\n{RULES}\n\nReview the new optimiser frontend against the brief, types.ts and "
         "api.py routes (exact paths, methods, payload/field names), and app.js routing "
         "compatibility. Fix every real bug. Output only changed files in full, then\n"
         f"=== NOTES ===\nbullets.\n{FMT}\n\nFILES:\n"
         f"{src('static/index.html', 'static/optimiser.js', 'static/optimiser_agent.js', 'static/optimiser.css')}\n\n"
         f"app.js (read-only, for routing):\n{(APP / 'static/app.js').read_text(encoding='utf-8')}")
    t = gpt_long(SYS, p, max_tokens=64000)
    print("GPT changed:", write_files(t, "int_review"))
    print(t.split("=== NOTES ===")[-1][:3000] if "=== NOTES ===" in t else "(no notes)")


{"build": build, "review": review}[sys.argv[2]]()
