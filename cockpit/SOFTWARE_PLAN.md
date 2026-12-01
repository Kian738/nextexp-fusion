# Fusion Cockpit: software plan

*An AI-assisted design cockpit that helps a physicist find the laser pulse and target that compress a DT sphere the most in MULTI-IFE.*

Based on: the Marvel Fusion challenge deck, the detailed brief (Hackathon_furtherdetails.pdf), the spoken briefing, the MULTI-IFE source and manual, and our first ~300 simulation runs.

---

## 1. What the software is for

| The brief asks for | What the software has to do |
|---|---|
| "Find the settings that compress the fuel the most" | Search target and pulse designs automatically and score each one exactly as the jury does |
| "Hard rules: use MULTI-IFE and stay inside the parameter list" | Run the unmodified MULTI-IFE and refuse any design that breaks a rule before it runs |
| "Physically sensible, realistic, justifiable values" | Flag or block designs that only win because the 1D code leaves out real physics (for example laser-plasma instabilities) |
| "A physicist states ideas in plain language; AI agents turn them into runs; results are visualised and tracked; the physicist can step back in" | A cockpit with a hypothesis box, AI agents, live plots, a lab notebook and steering controls |
| "Which wavelength is most efficient; does more energy pay off?" | A built-in experiment that separates the effect of wavelength from the effect of energy |
| "How it scales in parameters, compute and autonomy" + "creative approaches" | A modular design where the solver, the optimisers and the level of autonomy can each be swapped out, plus an unconventional search method (evolving pulse programs) |

**Users:** (1) a design physicist, who brings hypotheses and judgement, (2) the jury and reviewers, who need valid, reproducible input files, and (3) later, a compute cluster or cloud running it unattended.

---

## 2. Architecture overview

```
 ┌──────────────────────────── COCKPIT (web UI) ────────────────────────────┐
 │ Hypothesis box · Experiment cards · Live leaderboard · r–t density map   │
 │ Pulse editor · Parameter locks · Plausibility cap · Notebook · Export     │
 └───────────────▲───────────────────────────────┬──────────────────────────┘
                 │ results, verdicts             │ approved experiments
 ┌───────────────┴───────────── AGENT LAYER ──────▼─────────────────────────┐
 │ Planner (GPT-5.5)   hypothesis → experiment card                         │
 │ Analyst (GPT-5.5)   diagnostics → verdict, physics critique              │
 │ Coder  (Claude Opus 5.5 / Sonnet 5.5)  writes pulse/target programs       │
 └───────────────▲───────────────────────────────┬──────────────────────────┘
                 │                               │ designs to evaluate
 ┌───────────────┴──────────── SEARCH LAYER ──────▼─────────────────────────┐
 │ Sweeps · Bayesian optimisation · CMA-ES · Multi-fidelity scheduler        │
 │ Pulse-program evolution · Shock-timing autopilot · Cross-λ warm start     │
 └───────────────▲───────────────────────────────┬──────────────────────────┘
                 │ scores + diagnostics          │ Design objects
 ┌───────────────┴──────────── PHYSICS CORE ──────▼─────────────────────────┐
 │ Design model · Rule checker · Plausibility guard · Input writer          │
 │ Parallel MULTI-IFE runner · Output parser · Jury scorer · Diagnostics    │
 └───────────────▲───────────────────────────────┬──────────────────────────┘
                 └──────── Run database / lab notebook (every run, forever) ─┘
```

Each layer only talks to the one below through plain data (a **Design** in, a **Result** out). Any layer can be replaced, for example a 2D code instead of MULTI, a different optimiser, or full autonomy instead of human approval, without touching the others.

---

## 3. Features and what they concretely do

### 3.1 Physics core (the trusted base)

**F1: Design model.** One object describes a complete candidate:
- wavelength (351 / 527 / 1053 nm), solid DT radius, ablator layers inside-out (material, thickness), pulse table (time, power), and a free-text note;
- it computes the outer radius, the delivered energy, peak power and peak intensity on the target;
- it saves to and loads from JSON, so any design can be shared or replayed.

**F2: Rule checker, mirroring every jury check.** It refuses a design before it runs if:
- the wavelength isn't one of the three, or the energy isn't exactly 1.0 / 1.5 / 2.0 MJ (checked against what MULTI itself reports);
- power goes above 330 TW at any time, the pulse leaves 0–15 ns, points are less than 0.1 ns apart, or the table doesn't start and end at P = 0;
- a layer has zero or negative thickness, there's a gas region or gap, or a forbidden material is used (CH or HDC);
- tables are mixed in a way the code can't handle (Be uses 30 groups, Al 20);
- any of the fixed settings differs: spherical geometry, flux limiter 0.06, model 0, zmin 0.1, multigroup diffusion, ray tracing with 100 rays, super-Gaussian exponent 8, beam width 1.78·R0 and ray range 3.55·R0, the boundary conditions, no radiation bath.

It returns a list of errors (design invalid) and warnings (design allowed but questionable).

**F3: Plausibility guard.** It catches designs that are legal but physically unrealistic:
- **intensity limit:** computes Iλ² on the initial target surface and blocks designs above a cap set in the cockpit (default 2.5×10¹⁴ W µm²/cm², about 2× today's direct-drive practice);
- flags extreme in-flight aspect ratios, implausibly thin layers, and scores that jump suspiciously between the coarse and the jury grid;
- every design carries a visible plausibility badge (green / amber / red) through the whole interface.

**F4: Input writer.** Turns a Design into a valid MULTI-IFE input file (`fort.12`):
- writes all fixed settings exactly as the brief specifies;
- two zoning modes: **coarse** for fast exploration (100 DT cells, ablator cells about 0.6 µm, stops at 30–40 ns) and **scoring**, the jury's grid (400 uniform DT cells, ablator cells ≤ 0.15 µm, runs to 100 ns);
- **guards against the 80-character input limit we found in MULTI** by wrapping long value lists, and refuses any line that's too long, so the jury's re-run reads exactly what we meant.

**F5: Parallel runner.** Runs the unmodified `m150304` binary:
- one isolated folder per run, with a timeout and NaN detection;
- runs as many simulations in parallel as there are CPU cores (about 7 on the current laptop, which is ~1 coarse run per second);
- the same interface works locally, on a SLURM cluster or on a cloud batch service (see F21).

**F6: Output parser and jury scorer.** It reads MULTI's snapshot output (handling Fortran's 3-digit exponents written without the "E") and computes the **exact jury objective** at every snapshot:
ρ·R = 3·M(R) / (4πR²), only for R where the enclosed DT mass is at least 50%, maximised over R and time.
It reports the score, when and at what radius the maximum occurs, the mass fraction there, peak density, and delivered laser energy.

**F7: Diagnostics extractor.** Turns raw output into physics a person can read:
- radius–time maps of density, pressure and temperature;
- shock trajectories: when each shock reaches the fuel and the centre, and where shocks merge;
- adiabat (pressure over Fermi pressure) of the fuel over time;
- implosion velocity, absorbed fraction (from the reflection output), and hydro efficiency (peak fuel kinetic energy ÷ laser energy);
- ρR(t) curves and the time of stagnation.

**F8: Run database (lab notebook).** Every run is stored automatically with:
- the full design, the input file's hash, coarse or scoring grid, score, diagnostics, runtime, who or what asked for it (a sweep, an optimiser, an agent, or a hypothesis ID) and a timestamp;
- full reproducibility: any entry can be re-run with one click to give the identical input.

### 3.2 Search layer (getting compression up)

**F9: Pulse and target families.** Ready-made shapes:
- **Kidder isentropic ramp**, P ∝ (1 − t/τ)^−p, the textbook way to compress a solid sphere without shock heating;
- **picket + foot + ramp + flat top**, the 15-point shape from Li et al. that was used with MULTI-IFE;
- **multi-step pulses** (three steps, from Shiroto 2026 for solid spheres);
- **free-form knots** (any shape).

Every family automatically hits the energy budget exactly and respects 330 TW by redistributing energy, not just clipping.

**F10: Sweeps.** Grid or random scans over chosen parameters, giving maps such as score versus sphere radius versus wavelength.

**F11: Optimisers.**
- **Bayesian optimisation** (a Gaussian-process surrogate) picks the most informative next designs when runs are expensive;
- **CMA-ES** refines locally and robustly once a good region is found;
- **hybrid strategy:** broad exploration first, then BO, then CMA-ES (backed by Li et al. and First Light Fusion's BO+CMA-ES results);
- constraints come from F2/F3, so infeasible designs are never "best".

**F12: Multi-fidelity scheduler.** Nearly all runs use the cheap coarse grid (≈7 s); only the most promising few move up to the jury's grid (≈75 s):
- we measured the coarse grid within 6% of the jury grid on the same design;
- the scheduler tracks how far apart the two scores are and re-ranks on the jury-grid score.

**F13: Cross-wavelength warm start.** Transfers the best design from one wavelength or energy to another with hydro-equivalent scaling (R ∝ E^1/3, P ∝ E^2/3, t ∝ E^1/3), then re-optimises. One good 351 nm design becomes a strong starting point for 527 and 1053 nm.

**F14: Shock-timing autopilot.** A deterministic physics-based tuner. It reads the shock trajectories from F7, finds shocks that merge too early or too late, and shifts the pulse steps so the shocks merge just after reaching the centre. This automates the shock-timing tuning used at NIF and OMEGA. A few runs per iteration, and the result can be explained.

**F15: Pulse-program evolution (the unconventional engine).** Modelled on DeepMind's FunSearch and AlphaEvolve, it **evolves programs, not parameter lists**:
- a candidate is a short Python function `design(E, λ, limits) → (target, pulse)` encoding a strategy, for example "two pickets spaced by shock-transit time, then a Kidder ramp, flat top at 90% of P_max";
- **Claude Opus 5.5** writes new programs and mutates existing ones, while **Sonnet 5.5** handles cheap bulk variations (coding tasks only);
- **GPT-5.5** reads each program's diagnostics (F7) and writes a physics critique ("the second shock overtakes the first inside the fuel; delay picket 2"), which feeds the next mutation;
- **CMA-ES** tunes each program's numerical constants, so a program is judged on its best version;
- an **island archive** keeps different strategy types alive (pickets, ramp types, layer counts) instead of collapsing to one;
- **output:** a readable, reusable design rule that works for all three wavelengths and any energy, not just one opaque winner;
- **safety:** programs can only return a Design, always pass F2/F3, and run with time and resource limits.

### 3.3 Agent layer (turning ideas into experiments)

**F16: Planner agent (GPT-5.5).** Turns a plain-language hypothesis into an **experiment card**:
- *hypothesis* (as stated), *prediction*, *control design*, *variables and values*, *number of runs*, *grid*, *what would refute it*;
- it only uses parameters and ranges from the brief; anything outside is refused with a reason;
- example: "Does a thicker Be ablator help at 1053 nm?" becomes a card: take the current best 1053 design, sweep Be from 20 to 120 µm in 6 steps with the pulse re-optimised briefly for each, 6 × 20 coarse runs, then a jury-grid check of the best; prediction "score peaks around 50–80 µm"; refuted if the score falls monotonically.

**F17: Analyst agent (GPT-5.5).** After an experiment finishes:
- writes a **verdict** (supported / refuted / inconclusive) with the key numbers and plots;
- explains *why* in physics terms (preheat, shock timing, absorption, mass ablation);
- proposes 1–3 follow-up hypotheses the physicist can accept with one click.

**F18: Coder agent (Claude Opus 5.5 / Sonnet 5.5).** Handles coding tasks for the physicist and the evolution engine:
- new pulse families, custom analysis plots, data exports, parsers for new outputs;
- all generated code runs in a restricted interface with tests against the rule checker.

**F19: Cost and provenance tracking.** Every LLM call logs the model, tokens and cost, and every run records which agent or person requested it. The cockpit shows how much compute and money each result took.

### 3.4 Cockpit (the physicist's interface)

**F20: Cockpit web app**, with these pages:
- **Mission control:** best score per wavelength, the plausibility badge, live progress of running searches, and the coarse-versus-jury-grid agreement.
- **Hypotheses:** a chat-style input → experiment card → *approve / edit / reject* → live run → verdict. The history doubles as a research log.
- **Design inspector:** for any run, the pulse shape, intensity over time with the plausibility cap drawn in, the layer stack, the **radius–time density map**, shock trajectories, ρR(t), adiabat and energy balance, plus a side-by-side comparison of two designs.
- **Steering panel:** lock or unlock parameters, narrow ranges, set the intensity cap, choose how compute is split between optimisers and evolution islands, pause or resume searches.
- **Pulse editor:** drag points on the pulse; it rescales to the energy budget, checks the rules and runs (coarse or jury grid) immediately.
- **Strategy atlas:** the evolution archive as a map of strategies, each with its program, score and critique.
- **Notebook and export:** searchable history; one-click **export of a submission-ready input file** (paths `tables/...`, jury zoning, energy calibrated to MULTI's own report) together with its re-run proof.

### 3.5 Studies and delivery

**F21: Compute backends.** Local processes now; SLURM and cloud batch through the same runner interface. Runs are stateless, so adding workers scales almost linearly.

**F22: Wavelength-efficiency study.** One button runs the **3 wavelengths × 3 energies (1.0 / 1.5 / 2.0 MJ)** matrix with briefly re-optimised designs, then produces:
- ρR versus energy for each wavelength, absorbed fraction, hydro efficiency and ρR per MJ;
- a drafted, physically argued answer to "which wavelength is most efficient, and does more energy at a longer wavelength pay off?", covering critical density, ablation pressure ∝ (I/λ)^2/3, frequency-conversion cost and laser-plasma instability limits (Iλ²), and stating plainly where the 1D code is optimistic;
- a sensitivity curve of **score versus intensity cap**, so the jury sees the trade-off between performance and realism.

**F23: Submission pack.** For each wavelength, produces the final input file, the jury-grid re-run log, a checklist with a pass mark on every rule (energy, power, window, spacing, materials, settings, line length), and a one-page design summary with plots.

---

## 4. Typical session

1. The physicist opens the cockpit. Mission control shows the current best: for example 351 nm at 0.47 g/cm², green badge.
2. They type: *"The foot is too strong; the first shock preheats the fuel. Try a two-picket start."*
3. The planner returns an experiment card: 2 pickets × 4 amplitudes × 3 spacings, starting from the current best, 24 coarse runs plus 2 jury-grid checks. The physicist approves it.
4. Runs stream in; the design inspector shows the radius–time map with shock trajectories for the leader.
5. The analyst's verdict: *"Supported: +18%. The two pickets lower the fuel adiabat from ~4 to ~2.5; the shocks now merge 40 µm from the centre. Follow-up: let the shock-timing autopilot fine-tune the picket spacing."* The physicist clicks *accept*.
6. Meanwhile, evolution has found a program that beats the hand-tuned design at all three wavelengths. It appears in the strategy atlas with its readable rule.
7. Before the deadline: run the efficiency study, then export the three submission files.

---

## 5. Requirements beyond the features

- **Correctness first:** the scorer is the jury's formula, every submission is re-run on the jury's grid, and energy is calibrated to MULTI's own reported number.
- **Reproducibility:** fixed binary, input hashes, seeds, every run logged.
- **Honesty about the model:** plausibility badges and a stated list of what 1D MULTI leaves out (laser-plasma instabilities, hot electrons, 3D instabilities).
- **Safety of AI-written code:** limited signature, rule checks on every output, timeouts, no file or network access from generated code.
- **Cost control:** most work runs on cheap coarse runs, LLMs only where they add judgement or code, and live token and cost tracking.

---

## 6. Status and build order

| Feature | Status |
|---|---|
| F1 Design model, F2 rule checker, F4 input writer, F5 parallel runner, F6 parser and scorer, F8 run database, F10 sweeps | **Built and tested** (~300 runs) |
| F9 pulse families (Kidder, foot/ramp, knots) | Built; Li-style 15-point and multi-step to add |
| F11 CMA-ES | Running; BO and the hybrid to add |
| F3 plausibility guard | Partly done (Iλ² warning); hard cap and badges to add |
| F12 multi-fidelity, F13 warm start, F7 diagnostics | Next (the core of compression work) |
| F14 shock autopilot, F15 program evolution, F16–F19 agents | After that (the creative core) |
| F20 cockpit | In parallel with the above |
| F22 efficiency study, F23 submission pack | Final hour |

**Scaling path (judging criterion 3):**
- *Parameters:* own EOS/opacity tables, several layers, all settings freed. The evolved programs grow with them, and a neural-network surrogate replaces the Gaussian process as data grows.
- *Compute:* cluster and cloud backends; fidelity ladder from 1D coarse to 1D jury grid to 2D/3D robustness checks.
- *Autonomy:* from approving each card, to agents proposing their own hypotheses within a budget, to fully autonomous campaigns where humans review only verdicts.
