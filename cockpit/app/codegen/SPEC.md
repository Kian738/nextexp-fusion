# MULTI-IFE Cockpit — build spec

A local web app for physicists in the Marvel Fusion hackathon. They enter the free
parameters of a laser-direct-drive target design. The app runs MULTI-IFE (a 1D
radiation-hydrodynamics code), shows animated results and keeps a leaderboard.
Keep it SIMPLE, CLEAN, FUNCTIONAL. No build step, no frameworks, no npm.
Python stdlib + numpy on the server; vanilla JS + Plotly (CDN
`https://cdn.plot.ly/plotly-2.35.2.min.js`) in the browser.

## Existing Python modules (already written, DO NOT rewrite; import them)
`app/runner.py` (import as `import runner`, cwd/sys.path = app/):
- `runner.PARAMS` -> dict: {"free": [{key,label,unit,note}], "fixed": [[name, value]],
  "materials": ["Be","Al"], "budget_mj": {351:1.0,527:1.5,1053:2.0}, "pmax_tw": 330.0}
- `runner.preview(form) -> dict` {errors:[str], warnings:[str], pulse:[[t_ns,P_TW]],
  energy_kj, budget_kj, pmax_tw, r0_um, dt_mass_mg, ilambda2}  (fast, no LLM, no simulation)
- `runner.submit(form, ai_validation=True) -> {"id": rid}` or `{"error":..., "errors":[...]}`
  (starts a background job: AI validation -> MULTI run -> parse -> AI analysis)
- `runner.load_meta(rid) -> dict | None`  (meta schema below)
- `runner.leaderboard() -> list[row]` sorted best first; row = {id, name, wavelength_nm,
  score, t_peak_ns, rho_max, zoning, status, ok, created (unix s), r_dt_um, ai_valid}
- `runner.recover()` call once at startup.
- `runner.APP_RUNS` : pathlib.Path; run files are in `APP_RUNS / rid /` :
  `meta.json`, `viz.json` (exists after the simulation finished), `fort.12` (input file).
`app/llm.py`: `llm.ai_design(hypothesis:str, wavelength:int, context:str) -> dict`
  returns {"design": {name, wavelength_nm, r_dt_um, layers:[{material,thickness_um}],
  pulse:{mode:..., ...params}, rationale, model} | None, "claude": {...}, "gpt": {"text"|"error", "model"}}.

### form (JSON sent by the browser to preview/run)
```
{ "name": str, "hypothesis": str, "wavelength_nm": 351|527|1053, "r_dt_um": number,
  "layers": [{"material": "Be"|"Al", "thickness_um": number}],      // inner -> outer
  "pulse": {"mode": "kidder", "t_start":0.1, "t_end":15, "tau_frac":1.08, "expo":1.25,
            "p_foot":1.0, "picket_p":0, "picket_t":0, "picket_w":0.5}
        |  {"mode": "foot_ramp", "t_start":0.1, "t_foot":6, "p_foot_frac":0.03, "t_ramp":3,
            "t_flat":2, "picket_p_frac":0, "picket_w":0.4}
        |  {"mode": "table", "table": [[t_ns, P_TW], ...], "scale_to_budget": bool},
  "zoning": {"mode": "coarse"|"scoring"|"custom", "n_dt":100, "abl_dx_um":0.6,
             "texit_ns":30, "dt_out_ps":20} }
```
Defaults that work well: 351 nm, r_dt_um 900, one Be layer 60 um, kidder t_end 15,
tau_frac 1.08, expo 1.6, p_foot 1.0. Coarse run takes ~10 s, scoring ~1-3 min.

### meta (GET /api/run/<id>)
```
{ id, name, created, status: "queued"|"AI validation"|"waiting for CPU slot"|
  "running MULTI-IFE"|"parsing output"|"AI analysis"|"done"|"failed",
  design: {wavelength_nm, r_dt_um, layers:[[mat, um]], pulse:[[t_ns,P_TW]], note},
  zoning: {mode, ...}, hypothesis, warnings:[str], energy_kj, ilambda2, form,
  ok: bool,
  result: {score_g_cm2, t_peak_ns, r_peak_um, mass_frac, rho_max_g_cc, v_imp_kms,
           laser_MJ_reported, normal_end, runtime_s, errors:[str], n_cells},   // after run
  ai_validation: {claude: {verdict, notes:[str], model} | {error, model},
                  gpt:    {verdict, notes:[str], model} | {error, model}},
  ai_analysis:   {claude: {valid: bool, checks:[str], summary, model} | {error, model},
                  gpt:    {text (markdown), model} | {error, model}} }
```
### viz (GET /api/run/<id>/viz)
```
{ frames: [ {t: ns, r: [boundary radii um, length NB, r[0]=0, increasing],
             rho: [g/cc per shell, length NB-1], te: [eV per shell, length NB-1]} ],
  history: [[t_ns, rhoR_avg g/cm2, R_score um, mass_frac, rho_max_DT g/cc, v_min_DT km/s], ...],
  n_dt_bounds: K }   // shells with index < K are DT fuel, the rest ablator; r[K] = DT outer radius
```
Frames are evenly spaced in time (~220) plus the frame at peak score.

## FILE 1: `app/server.py` (stdlib only: http.server.ThreadingHTTPServer)
- `python app/server.py [--port 8050]`; bind 127.0.0.1; print URL. Put `app/` on sys.path.
- Static: `/` -> `app/static/index.html`; `/static/<file>` from `app/static/` (no path
  traversal; correct content types for .html .css .js .svg .png).
- `GET  /api/params` -> runner.PARAMS (JSON; int dict keys become strings, fine)
- `POST /api/preview` body=form -> runner.preview(form)
- `POST /api/run` body={"form": form, "ai_validation": bool} -> runner.submit(...); 400 on error dict
- `GET  /api/runs` -> runner.leaderboard()
- `GET  /api/run/<id>` -> load_meta or 404
- `GET  /api/run/<id>/viz` -> raw viz.json bytes or 404
- `GET  /api/run/<id>/input` -> fort.12 text with every `'../../../tables/` replaced
  by `'tables/`, as attachment `<id>.input` (text/plain)
- `POST /api/design` body={"hypothesis": str, "wavelength_nm": int} -> llm.ai_design(...)
  with context = top 5 ok leaderboard rows for that wavelength formatted as short text lines.
- `<id>` must match `^[A-Za-z0-9_-]+$`, else 404. JSON responses with
  `Content-Type: application/json`. Catch exceptions -> 500 JSON {"error": "..."}.
  Body size limit 2 MB. Quiet request logging. Use json.dumps(default=str), and
  replace NaN/Infinity (convert to null) so the browser can parse it.

## FILES 2-4: `app/static/index.html`, `app/static/style.css`, `app/static/app.js`
### Visual style — copy the look of marvelfusion.com
- Font: `Aptos, "Helvetica Neue", Helvetica, Arial, sans-serif`, mostly weight 300-400,
  big thin headlines (hero ~64-88px, weight 300, tight letter-spacing -0.02em).
- Palette: black `#000`, white `#fff`, ice grey `#E5EBED`, steel `#B7BECC`, laser
  orange-red accent `#FF4D1A`, violet `#7B6CF6`, teal `#2E8FA8`. Light sections on
  `#E5EBED`, data panels on black with white text.
- Fixed top bar: logo text "Marvel Fusion · MULTI-IFE Cockpit" left; nav pills
  right (DESIGN · LEADERBOARD · PARAMETERS) uppercase 12px letter-spacing 0.08em in a
  translucent pill group (`border-radius: 32px; background: rgba(255,255,255,.12);
  backdrop-filter: blur`).
- Hero (short, ~38vh): dark background with a CSS gradient evoking a laser beam
  converging on a point (conic/linear gradients black -> teal -> ice, an orange-red thin
  beam line); headline "Compress the fuel." subline "1D laser direct drive · MULTI-IFE
  m150304 · ρR scored by the jury definition".
- Buttons: pill shaped (radius 32px), black with white text; primary = orange accent.
- Generous whitespace, thin 1px dividers, no heavy shadows, sharp clean grid.

### Single page, hash routing: `#design` (default), `#leaderboard`, `#run/<id>`, `#params`
**#design**
1. "Ask the AI" card: textarea for a hypothesis + wavelength select + button "Draft design".
   POST /api/design; on success fill the whole form from `design` (map
   layers/pulse modes), show `rationale` (Claude Opus 5.5) and the GPT-5.5 critique
   text, labelled with the model names. Show a spinner while waiting (can take 30-60 s).
2. Design form (grouped, labelled with units):
   - Name, hypothesis (optional text).
   - Wavelength segmented control 351 / 527 / 1053 nm, showing budget energy (1.0/1.5/2.0 MJ).
   - DT radius (µm).
   - Ablator layers: list of rows (material select Be/Al, thickness µm, remove ×,
     move up/down), "+ add layer". Note "inner → outer".
   - Pulse: mode tabs Kidder ramp | Foot + ramp | Table. Number inputs for each
     parameter with the defaults above (with short hints, e.g. "expo: steepness of
     P ∝ (1−t/τ)^−expo"). Table mode: textarea "t_ns, P_TW" one pair per line +
     checkbox "scale to energy budget".
   - Zoning: Coarse (fast, ~10 s) | Scoring grid (jury zoning, slow) | Custom
     (n_dt, abl_dx_um, texit_ns, dt_out_ps).
   - Checkbox "AI pre-run validation (Claude Opus 5.5 + GPT-5.5)" default on.
3. Live preview panel (debounced 300 ms POST /api/preview on any change): Plotly pulse
   chart P(t) (orange line, fill), stat chips: energy vs budget, peak power vs 330 TW,
   R0, DT mass (mg), Iλ² (format 1.2e15, warn colour above 1e15); list errors (red)
   and warnings (amber). Also a small SVG/canvas target cross-section drawn to scale
   (DT core + layers, coloured).
4. "Run simulation" primary button, disabled while preview has errors. POST /api/run ->
   navigate to `#run/<id>`.

**#run/<id>** (detail view; also opened by clicking a leaderboard row)
- Poll GET /api/run/<id> every 2 s until status is "done" or "failed"; show a status
  stepper (AI validation → MULTI-IFE → parsing → AI analysis → done). Fetch viz once it
  exists (after status passes "parsing output", retry if 404).
- Header: name, wavelength, zoning badge, OK/invalid badge, "Download input file"
  link (/api/run/<id>/input), "Load into designer" button (puts meta.form into the form
  and goes to #design).
- KPI row (big thin numbers): ρR score g/cm² (3 decimals), t_peak ns, R at peak µm,
  mass fraction, ρ_max g/cc, implosion velocity km/s, laser energy reported MJ (5
  decimals) vs budget, runtime s.
- ANIMATION (black panel): play/pause button, speed select (0.5×,1×,2×,4×), time
  slider over frames, current time label, "jump to peak" button. Animation loops via
  requestAnimationFrame (~20 frames per second at 1×). Linked views updated per frame:
  a) Canvas "target cross-section": filled concentric circles for each shell, radius
     mapped to the canvas with a FIXED scale = max r over all frames' DT outer radius
     at t=0 times 1.15 (so implosion is visible); colour by log10(rho) with a perceptual
     colormap (inferno-like: black→violet→orange→yellow), DT shells vs ablator
     distinguished by an outline at r[K]; draw incoming laser rays (8-12 orange arrows
     from the edge, opacity ∝ current laser power P(t)/max P interpolated from
     meta.design.pulse; none after the pulse). Colour bar legend. Also a zoom toggle
     "auto-zoom" that rescales to current DT radius ×1.3.
  b) Plotly density profile ρ(r) of the current frame (log y), DT part teal, ablator
     orange, vertical dashed line at R_score of the nearest history sample, fixed axes.
  c) Plotly r–t diagram: trajectories of every boundary (r over all frames), DT
     boundaries thin teal lines, ablator thin orange lines, DT/ablator interface bold
     white; moving vertical line at current time. x axis 0..last t (ns), y 0..max r.
  d) Plotly laser pulse P(t) with moving time marker.
  e) Plotly ρR_avg(t) (history[1]) with the peak marked and moving time marker.
  Use Plotly.react / relayout for the moving parts; keep it smooth (update the
  marker shapes, not full redraws, where possible). Dark plot theme (paper/plot
  bg transparent, font white, grid #222).
- AI panel (two cards side by side): "Pre-run validation" (Claude verdict+notes, GPT
  verdict+notes) and "Post-run analysis" (Claude Opus 5.5 verification: valid badge,
  checks list, summary; GPT-5.5 analysis: render the markdown simply — bullets, bold,
  line breaks — safely escaped). Show errors from AI calls in grey.
- Show result.errors and warnings.

**#leaderboard**
- Filter pills: All | 351 nm | 527 nm | 1053 nm, and toggle "scoring-grid only".
- Table: rank, name, λ, ρR (g/cm², 3 decimals, big), t_peak, ρ_max, R_DT, zoning badge,
  status, AI ✓/✗ (ai_valid), date. Valid runs ranked; invalid/failed greyed at bottom;
  running rows show status. Top row per wavelength gets a subtle orange left border.
  Clicking a row opens `#run/<id>`. Auto-refresh every 5 s while visible.
- Above the table: 3 "best per wavelength" cards (black) with the best valid score.

**#params**: two tables built from GET /api/params: "Free / ranged parameters you
control" and "Fixed by the organisers"; plus a note that energy and power are taken
from MULTI's own report in the jury's scoring run.

### Code quality
- No inline event handlers in HTML; app.js wires everything. Escape all text inserted
  into the DOM (textContent or an escape helper) — AI output is untrusted.
- Handle fetch errors with a small toast. Works in current Chrome/Edge/Firefox.
- Must be complete and runnable — no TODOs, no placeholders, no ellipses.
