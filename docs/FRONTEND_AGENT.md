# Frontend agent brief: "Fusion Cockpit"

You build `web/`. The backend (`nextexp/`, another person plus their agent) runs MULTI-IFE and does the optimisation. We meet only at **`contracts/types.ts`**. Read it first; it is the single source of truth.

## The challenge (Marvel Fusion, hackathon, deadline 16:15)
**The task.** Design a laser-driven implosion of a solid cryogenic DT sphere with ablator layers. The code is MULTI-IFE (1D radiation-hydrodynamics). The goal is to **maximise ρR**, the volume-averaged density × radius, i.e. how hard the fuel gets compressed.

**One design per wavelength.** We submit one design each for 351, 527 and 1053 nm. The energy budgets are 1.0, 1.5 and 2.0 MJ.

**Free parameters:**
- DT radius.
- Ablator layers: material from Be / Al / C / W, and thickness.
- Laser pulse P(t), 0–15 ns, max 330 TW, starting and ending at 0.

**Jury question.** "Which wavelength is most efficient, and does more energy pay off?"

**Judging:**
1. Max compression.
2. **Interface and agent workflow: this is you.**
3. Scaling.

The pitch matters a lot.

**Product idea:** a *physicist's cockpit*.
1. A physicist types a hypothesis in plain language, e.g. "a thicker Be ablator with a longer foot lowers the adiabat".
2. The agent proposes concrete designs, each with a rationale.
3. Each design is validated instantly against the rules.
4. The runs go to the simulator.
5. You see the physics, and the optimiser keeps improving.

## Stack (keep it boring)
- Vite + React + TypeScript and Plotly.js (`react-plotly.js`).
- Plain CSS variables. No UI kit, no Tailwind, unless you are already fast with one.
- Use `npm`. Read the API URL from `import.meta.env.VITE_API_URL ?? "http://localhost:8000"`.
- **Start against the mock:** `python contracts/mock_server.py` (stdlib only, port 8000).
  - It implements every endpoint, runs take about 4 s, and progress streams over SSE.
  - Example JSON is in `contracts/fixtures/`.
- The real backend will serve the same API later. Switching should need zero code changes.

## Views (priority order: ship 1–3 first, polish later)
1. **Cockpit (home).**
   - Left side, inputs:
     - A wavelength selector (351 / 527 / 1053, with the budget shown).
     - A hypothesis textarea that calls `POST /api/hypotheses`. It returns design cards, each with its rationale, its validation badge and a "Run" button.
   - Right side, a live **run feed**: the SSE stream showing status chips, progress bars and the ρR result.
   - Top bar: the best ρR per wavelength, always visible.
2. **Design editor.** Open it from a card or with "New design".
   - **Target cross-section:** concentric circles to scale. DT is in the centre, then the layers inner→outer, coloured per material, with thickness labels.
   - **Pulse editor:** a P(t) line with draggable knots. Add a knot with a click; delete one with a double-click.
     - Show a 330 TW ceiling line and the 15 ns window.
     - Show a live energy readout, e.g. "0.97 / 1.00 MJ", plus a "scale to budget" button.
   - **Live validation:** call `POST /api/validate` on every change, debounced by 150 ms.
     - Errors are shown inline, red, next to the field from `Issue.field`, with the plain `msg`.
     - **The Run button is disabled until `ok`.**
3. **Run detail.** These are the plots ICF physicists expect.
   - **r–t flow diagram** (the signature ICF plot): time on x, Lagrangian radius on y, one line per cell from `Profiles.r_um[t][cell]`, coloured by log₁₀ ρ. A filled heat map is fine too.
     - You see the shell converge, stagnate and rebound.
     - Mark the DT/ablator boundary (`material_idx`) with a thicker line.
     - Overlay the laser pulse on a secondary axis.
   - **ρR(t)** with the peak marked. That peak is the score.
   - **Profile at peak:** ρ(r) and Te(r), with a time scrubber (slider) that updates both.
   - Key numbers: ρR, peak time, reported laser energy, absorbed fraction, runtime.
4. **Campaigns / leaderboard.**
   - Start a campaign (`POST /api/campaigns` with wavelength, strategy bo|random|llm+bo, and budget).
   - Plot the **best-so-far ρR vs number of runs**, with one line per strategy. The point to show: BO climbs faster than random.
   - A table of the best design per wavelength, with buttons to "open" it and "copy deck".
5. **Efficiency panel** (answers the jury question):
   - Bars of best ρR per wavelength.
   - ρR per MJ.
   - Absorbed fraction.
   - One-sentence takeaways (the backend will supply the text later).

## Design language (minimal and scientific)
- Dark background (#0b0d10), one accent (cyan #4cc9f0) for "ours". Grey is the baseline/random.
- Materials: DT `#f72585`, Be `#b5e48c`, Al `#adb5bd`, C `#6c757d`, W `#ffd166`.
- Fonts: `Inter`/system for text, `JetBrains Mono`/monospace for numbers. Show units everywhere: g/cm², µm, ns, TW, MJ.
- Density is log-scaled with the `Inferno` colormap. No 3D, no gradients, no emojis.
- Every plot has axis titles with units and a one-line caption saying what to look at.

## Error prevention ("instant", never confusing)
- Never send a run that has not validated; still handle a 422 gracefully.
- SSE: auto-reconnect. Show a slim banner "live updates paused, reconnecting" while down. Refetch `/api/runs` on reconnect.
- No spinner that blocks the UI: use skeletons and optimistic "queued" chips.
- `GET /api/runs/{id}/profiles` returns 404 until the run is done. Show "simulating…" and retry once the run's SSE event says done.
- `failed` and `invalid` runs show `Run.error` in plain words.
- Wrap each view in an error boundary.
- Type all API calls with the contract types, in a single module `src/api/client.ts`.

## Process (GitHub: Issues + PRs)
- Repo: `Kian738/nextexp-fusion`. You work only in `web/` on branches named `fe/<feature>`, with one small PR per view or feature. Put a screenshot or GIF in the PR description.
- Pick up issues labelled `frontend`.
- **Need an API change?** Do not edit `contracts/` silently. Open an issue labelled `contract` with the exact TypeScript diff. The backend answers on the issue.
- Blocked? Add the `blocked` label and say what you need. Check issues and PR comments every time you finish a task.
- Never commit secrets (`.env`) or `node_modules`.

## Agent working rules (token-efficient)
- **Coding:** use Sonnet subagents for implementation, and keep the orchestrator for planning and review.
- **CodeGraph:** run `codegraph init` in the repo once, if not done. Then call `codegraph_explore` before grepping or reading files.
- Keep diffs small, verify in the browser after each feature, and don't refactor what works.
- **Definition of done for each view:**
  - It renders against the mock.
  - Errors are handled.
  - `npm run build` passes.
  - The screenshot is in the PR.

## Run
```
python contracts/mock_server.py      # terminal 1 (backend mock)
cd web && npm i && npm run dev       # terminal 2 -> http://localhost:5173
```
