"""Claude API: import the optimiser's run database into the cockpit leaderboard + filters.
python app/codegen/imp.py <repo_root>
Claude returns NEW files in full and EDITS to existing files as search/replace blocks.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import APP, SPEC, SYS, FMT, src, write_files, claude_long  # noqa: E402

REPO = Path(sys.argv[1])
samples = []
for f in sorted((REPO / "runs").rglob("*.jsonl"))[:40]:
    lines = f.read_text(encoding="utf-8").splitlines()
    if lines:
        samples.append(f"{f.relative_to(REPO)} ({len(lines)} lines), first line:\n{lines[0][:1500]}")
sub = (REPO / "submission" / "351.json").read_text(encoding="utf-8")[:2500]

EDITFMT = ("For EXISTING files output edits as:\n=== EDIT: <relative path> ===\n<<<<<<< SEARCH\n"
           "<exact existing lines, enough to be unique>\n=======\n<replacement>\n>>>>>>> REPLACE\n"
           "=== END EDIT ===\n(one block per edit; SEARCH must match the current file byte-for-byte).")

TASK = f"""{SPEC}

GOAL: The leaderboard must show ALL simulations the team's optimiser ran (committed in the
repo) next to the cockpit's own runs, with filters.

DATA (repo root = env NEXTEXP_REPO, default = parent folder of the cockpit dir, i.e.
Path(runner.ROOT).parent; skip silently if missing):
- runs/**/*.jsonl, one JSON per line. Run records have keys n, wl, recipe, tag, gen, x, rhoR,
  status, parent_best, design{{wavelength_nm, dt_radius_um, layers[{{material,thickness_um}}],
  pulse{{t_ns[], P_TW[]}}}}. Campaign id = file stem. Some lines (runs/efficiency.jsonl) are
  NOT runs (keys wl, E_MJ, transfer, best, official) - skip lines without "design".
  Ignore malformed lines. rhoR values are coarse-grid estimates.
- submission/<wl>.json: final designs at scoring fidelity (example below) -> mark as
  "submission", pin on top of their wavelength.
Samples:
{chr(10).join(samples[:8])}
submission example:
{sub}

IMPLEMENT:
1. NEW app/importer.py: load_imported() -> list of light rows, cached by (file path, mtime,
   size) so re-calls are cheap; row = {{id: "opt:<campaign>:<n or line no>", source:
   "optimiser"|"submission", campaign, recipe, tag, gen, wavelength_nm, score (rhoR),
   status, ok (status=="done" and rhoR>0), r_dt_um, layers (string like "Al 11.3 / C 61.8"),
   materials (sorted unique list), created (file mtime), zoning ("coarse" for campaign runs,
   "scoring" for submission), host ("vps" if campaign starts with "vps_" else "pc"),
   checks (submission only)}}; get_imported(id) -> full record incl. design + pulse, or None.
   Also compute for each run: peak_TW and I*lambda^2 on the initial outer radius
   (R0 = r_dt + sum layers; I = P_peak*1e12/(4 pi R0_cm^2); x (lambda_um)^2) -> fields
   peak_tw, ilambda2.
2. EDIT app/runner.py leaderboard(): add field source:"cockpit" to cockpit rows and append
   importer rows. Keep sort (ok first, score desc).
3. EDIT app/server.py: GET /api/runs supports optional query params wl, source, material,
   campaign, status (ok|all), min_score, q (substring in name/campaign/recipe/tag), sort
   (score|date), limit (default 300, max 6000) and returns {{"rows": [...], "total": N,
   "facets": {{"campaigns": [...], "materials": [...], "sources": [...]}}}}. Keep backward
   compatibility for the existing frontend by checking how app.js consumes /api/runs and
   updating app.js accordingly. GET /api/run/<id> for ids starting with "opt:" returns a
   meta-like object: {{id, name, status:"done", source, design:{{wavelength_nm, r_dt_um,
   layers:[[mat,um]], pulse:[[t,P]]}}, result:{{score_g_cm2, t_peak_ns?...}}, campaign,
   recipe, tag, gen, checks?, imported:true, ok}} (ids contain ':' -> allow [A-Za-z0-9_:.-]
   but forbid '..' and '/'). /api/run/<id>/viz returns 404 for imported runs.
4. EDIT app/static/app.js + index.html (+ small additions to style.css): leaderboard
   filter bar: wavelength pills (existing), source select (All / Cockpit / Optimiser /
   Submission), material select (from facets), campaign select (from facets), "valid only"
   toggle, min ρR number, search box, sort select, row count "showing X of N". Filters are
   sent as query params (debounced 250 ms). Table columns add Source, Campaign/recipe,
   Layers, Iλ² (warn colour > 1e15). Best-per-wavelength cards use all sources; submission
   rows get a "SUBMISSION" badge with the checks as ✓ marks. Clicking an imported row opens
   #run/<id>: show header, KPI ρR, design table (layers), pulse chart, campaign info and a
   note "Imported optimiser run - no r-t profile stored; re-run it in the cockpit for the
   animation" (hide animation/AI panels gracefully when imported:true and no viz; must not
   throw). "Load into designer" only when all materials are Be or Al (else disabled with a
   tooltip "carbon designs need the optimiser backend").
Keep everything else working. Escape all text.

{EDITFMT}
New files: {FMT}"""


def apply_edits(text: str) -> list[str]:
    done = []
    for m in re.finditer(r"=== EDIT: (.+?) ===\n(.*?)\n=== END EDIT ===", text, re.S):
        rel = m.group(1).strip().removeprefix("app/")
        p = APP / rel
        s = p.read_text(encoding="utf-8")
        for b in re.finditer(r"<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE", m.group(2), re.S):
            old, new = b.group(1), b.group(2)
            n = s.count(old)
            if n != 1:
                print(f"  !! {rel}: SEARCH matched {n}x, skipped:\n{old[:200]}")
                continue
            s = s.replace(old, new)
            done.append(rel)
        p.write_text(s, encoding="utf-8")
    return done


if __name__ == "__main__":
    ctx = src("runner.py", "server.py", "static/index.html", "static/app.js")
    t = claude_long(SYS, f"{TASK}\n\nCURRENT FILES:\n{ctx}", max_tokens=64000)
    print("new files:", write_files(t, "imp_claude"))
    print("edited:", apply_edits(t))
