# Marvel Fusion hackathon: plan

**Goal (from the brief):** use laser direct drive to compress a solid cryogenic DT sphere with ablator layers until the volume-averaged ρR of a core holding at least 50% of the DT mass is as large as possible. There is one design per wavelength: 351 nm with 1.0 MJ, 527 nm with 1.5 MJ and 1053 nm with 2.0 MJ. Power is capped at 330 TW and the pulse must fit in 0–15 ns. We also answer which wavelength is most efficient.
**Judged on:** (1) compression (main criterion), (2) an interface and agent workflow a physicist would actually use, (3) how it scales in parameters, compute and autonomy. Creativity counts.

---

## 1. Where we stand

| Item | Status |
|---|---|
| MULTI-IFE m150304 | Compiled unmodified with gfortran. Matches the reference output bit for bit. |
| Toolkit `sim/mf/` | Input writer, rule checker (every fixed setting in the brief), exact jury scorer, parallel runner, run log (`runs/db.jsonl`) |
| Pitfalls found | (a) MULTI truncates input lines at 80 characters, which silently corrupted pulse tables. Now guarded. (b) Fortran writes 3-digit exponents without "E". Parser fixed. (c) The Be tables (30 groups) and Al tables (20 groups) can't be mixed in one design. |
| API keys | OpenAI works (gpt-5.5, gpt-6.x, o3). Anthropic works (Opus 5.5, Sonnet 5.5). |
| Runs so far | 180 seed designs plus CMA-ES running in the background |

### What the first 144 valid runs tell us
| | R_DT 250 | 400 | 600 | 900 | 1300 µm |
|---|---|---|---|---|---|
| 351 nm | 0.10 | 0.17 | 0.32 | **0.44** | 0.43 |
| 527 nm | 0.10 | 0.17 | 0.24 | **0.43** | 0.36 |
| 1053 nm | 0.10 | 0.16 | 0.20 | 0.18 | **0.39** |

Best ρR (g/cm²) on the coarse grid. Main findings:
1. **Be is far better than Al** (0.44 vs 0.11). Al's higher Z means more radiative preheat and radiation losses. Tungsten tables aren't in the distribution.
2. **The best spheres have a radius of about 0.9–1.3 mm.** Smaller spheres can't use the energy well with the 330 TW cap and 15 ns window. Larger ones don't finish compressing in time.
3. **Steeper ramps (Kidder exponent 1.6) beat shallower ones.** At 1053 nm the Kidder ramp beats foot+ramp. The pulse shape is the main lever.
4. **There is a lot of headroom.** Peak densities are only about 40 g/cc and the score peaks over the whole sphere (mass fraction ≈ 1), so the compression is weak and shock-dominated. An ideal isentropic compression of 0.7 mg of DT using about 5% of 1 MJ would reach well over 10× that. Shock timing and entropy control are where the gains are.
5. **The coarse grid tracks the scoring grid well:** 0.443 coarse vs 0.470 on the jury grid (+6%), with runs taking 7 s vs 74 s. So we search on the coarse grid and confirm on the scoring grid, which saves 10×.
6. **Laser-plasma instabilities are the hidden constraint.** The best 351 nm seed puts 1.8×10¹⁵ W/cm² on the target. Li et al. capped at 8×10¹⁴ W/cm² at 351 nm. MULTI has no model of laser-plasma instabilities, so an unconstrained optimiser will exploit that gap. The jury explicitly rejects "physically unreasonable" designs.

---

## 2. Research basis

- **Kidder (1974–76): isentropic compression of solid spheres.** A rising power law P ∝ (1 − t/τ)^−p compresses fuel without shock heating. This is our physics prior and starting point.
- **Shiroto, PFR 21, 1404018 (2026): solid-sphere implosions with 1D rad-hydro and flux limit 0.06,** the same setting as ours. Multi-step pulses give denser cores than Gaussian pulses. Uses three-step pulses (low foot, intermediate step, main step) and a scaling law ρ_max ∝ τ^(−12/19), where τ is the confinement time.
- **Li et al., arXiv 2305.15434: random walk + Bayesian optimisation with MULTI-IFE.** 15-point pulse (pre-pulse, foot, ramp, flat top), 25 parameters, energy-constrained. Intensity capped at 8×10¹⁴ W/cm² because of laser-plasma instabilities. Hybrid optimisation needed about 2× fewer runs than plain Bayesian optimisation. Hydro-equivalent scaling: R ∝ E^1/3, P ∝ E^2/3, t ∝ E^1/3.
- **Machine-learning ICF design:** Bayesian optimisation reaches the best result in the fewest runs, while particle-swarm methods win on wall-clock time. A BO + CMA-ES hybrid (First Light Fusion) needs fewer iterations than either alone. Multi-fidelity surrogates (Imperial, 2025).
- **Ablation physics for the wavelength question:** ablation pressure P_a ∝ (I/λ)^2/3 and mass ablation rate ∝ I^1/3 λ^−4/3. The critical density n_c ∝ λ^−2, so shorter wavelengths deposit energy at higher density, with better absorption and hydro efficiency. Laser-plasma instability thresholds scale roughly with Iλ², which hits 1053 nm hardest.
- **FunSearch / AlphaEvolve (DeepMind):** LLMs evolve programs, not numbers, with a hard evaluator in the loop. This is the template for our unconventional approach.

Sources: [Shiroto 2026](https://www.jstage.jst.go.jp/article/pfr/21/0/21_1404018/_html/-char/en) · [Li et al. 2023](https://arxiv.org/abs/2305.15434) · [Multi-fidelity active learning for direct drive](https://arxiv.org/html/2508.20878v1) · [LLE parallel BO of direct-drive implosions](https://meetings-archive.aps.org/dpp/2024/to07/6/) · [Constrained multi-fidelity BO](https://arxiv.org/pdf/2510.10984) · [Ablation pressure scaling](https://arxiv.org/pdf/2304.14851) · [LLE TPD hot electrons](https://www.lle.rochester.edu/media/publications/lle_review/documents/v126/126_03%20Hot_Electron_Myatt.pdf) · [FunSearch (Nature 2023)](https://www.nature.com/articles/s41586-023-06924-6.pdf) · [AlphaEvolve-style math discovery](https://arxiv.org/pdf/2511.02864)

---

## 3. The approach: three layers

### Layer A: numerical optimisation (to maximise compression, criterion 1)
- **Pulse parameterisation following Li et al.:** picket, foot, ramp and flat top, about 12–25 parameters, with the energy fixed by construction and power clipped at 330 TW. Kidder ramps act as a prior.
- **Bayesian optimisation followed by CMA-ES:** start with a wide, cheap sweep, fit a Gaussian-process surrogate and use it to pick candidates, then let CMA-ES fine-tune locally. Run 7 workers in parallel, about 1 coarse run per second.
- **Multi-fidelity:** about 95% of runs on the coarse grid. The top 3 per generation are automatically confirmed on the scoring grid (400 DT cells, ablator cells ≤ 0.15 µm, 100 ns).
- **Warm starts across wavelengths:** hydro-equivalent scaling (R ∝ E^1/3, P ∝ E^2/3, t ∝ E^1/3) turns the best 351 nm design into the starting point for 527 and 1053 nm.
- **Plausibility guard:** a configurable intensity cap on the initial surface (see decision D1). Designs above it are marked invalid, not merely penalised.

### Layer B: the unconventional approach, "Pulse-program evolution with a shock-timing autopilot"
Optimisers tune numbers. Physicists invent strategies. So this layer **evolves programs that generate pulses (and targets)**, the way FunSearch and AlphaEvolve do, with MULTI-IFE as the evaluator nobody can argue with.

1. **The genome is code.** Each candidate is a short Python function `design(E, λ, limits) -> (target, pulse)`. Its physics idea is readable, for example "three pickets spaced by shock transit times, then a Kidder ramp with exponent 1.8 and a flat top at 90% of P_max". It also exposes 3–8 constants.
2. **Two models with distinct roles, using both keys:**
   - **Claude Opus 5.5 is the mutator.** It writes and edits the program code: new pulse structures, timing logic, and layer stacks with several Be layers of different thickness. Sonnet 5.5 handles cheap bulk variations. These are coding tasks only, as requested.
   - **GPT-5.5 is the physics critic.** It reads each program's diagnostics: shock arrival times at the centre, adiabat, implosion velocity, absorption fraction, and the radius–time density map. It writes a short physical diagnosis ("the second shock overtakes the first inside the fuel, so delay picket 2 by about 0.4 ns"), which is passed to the mutator as guidance.
3. **Two-level optimisation:** the LLM evolves the structure of the program, and CMA-ES tunes its constants in an inner loop of about 20 coarse runs per program. A program's fitness is its tuned score, so a good idea isn't thrown out because of badly chosen constants.
4. **Shock-timing autopilot, a deterministic physics operator.** It reads the radius–time pressure history, detects each shock, finds where and when they merge, and re-times each pulse step so they merge just after reaching the fuel centre. This automates the "keyhole" shock-timing tuning used at NIF and OMEGA. The mutator can call it as a tool.
5. **Island database (MAP-Elites style):** programs are binned by physics strategy (number of pickets, ramp type, layer count). This keeps diverse ideas alive and makes the outcome an atlas of strategies, not just a single best answer.
6. **Why it scales:** one program generates designs for all three wavelengths and any energy, because it takes E and λ as inputs. It produces an **interpretable design rule**, not an opaque point estimate. The same loop applies unchanged to new materials, freely chosen settings, or 2D codes.

### Layer C: the physicist's cockpit (criterion 2)
A local web app built with Streamlit and Plotly:
- **Hypothesis box, in plain language:** "A thicker Be layer with a slower foot reduces preheat at 1053 nm." The GPT-5.5 planner turns it into an experiment card with a control design, a variable to sweep, how many runs, a prediction and a falsification criterion. The physicist approves the card, it runs, and an analyst agent returns a verdict ("supported / refuted / inconclusive") with plots.
- **Live views:** scores per wavelength, best design so far, a radius–time density map (the classic r–t diagram), pulse and intensity plots, ρR(t), and the gap between coarse and scoring-grid scores.
- **Steering controls:** lock or unlock parameters, edit the pulse by hand, set the plausibility cap, and choose which optimiser or evolution island gets the compute.
- **Lab notebook:** every run, hypothesis and verdict is searchable and reproducible (input file plus hash). One click exports any design as a submission-ready input file.

### The efficiency question (the wavelength answer)
- **Matched-energy comparison:** run each wavelength's optimised strategy at 1.0, 1.5 and 2.0 MJ (9 cells, re-optimised briefly). That separates the effect of wavelength from the effect of energy.
- **Diagnostics:** absorption fraction (from MULTI's reflection output), hydro efficiency (peak fuel kinetic energy divided by laser energy), and ρR per MJ.
- **Expected answer, to be confirmed by our runs:** 351 nm couples best, since critical density is 9× higher and ablation pressure scales as λ^−2/3. 527 nm is a sensible compromise, because its 1.5 MJ budget partly makes up the difference. 1053 nm with 2 MJ doesn't pay off once realistic intensity limits apply (Iλ²), because the target has to be larger and less intense, which costs compression. We'll also state where the 1D code is optimistic: it has no laser-plasma instability or hot-electron preheat model.

---

## 4. Schedule (about 4 hours left)

| Time | Track 1: compression | Track 2: unconventional approach | Track 3: cockpit |
|---|---|---|---|
| 0:00–0:45 | Li-style parameterisation, BO→CMA-ES, automatic scoring-grid confirmation, warm starts across wavelengths | Diagnostics extractor (shock tracking, adiabat, v_imp, absorption) | Streamlit skeleton reading `db.jsonl` |
| 0:45–2:00 | Continuous optimisation for all three wavelengths | Program evolution loop (Opus mutates, GPT critiques, CMA inner loop) + shock-timing operator | Hypothesis → experiment card → run → verdict loop |
| 2:00–3:00 | Feed the best evolved programs into Track 1 | Run evolution; collect the strategy atlas | Plots and steering controls |
| 3:00–3:30 | Efficiency matrix (3 λ × 3 E) | — | Polish, live demo script |
| 3:30–4:00 | **Freeze:** final scoring-grid runs, energy calibration, write 3 input files | Slide: design rule found | Slide: "next steps / scaling" |

**Submission checklist:** energy matches the budget in MULTI's own report (calibrated to within 0.1%). Peak power ≤ 330 TW. Window 0–15 ns. Spacing ≥ 0.1 ns. Table starts and ends at P = 0. All fixed settings as written in the brief. Paths are `tables/...`. Every line ≤ 79 characters. Re-run with the jury's zoning and confirm the score.

## 5. Scaling story (criterion 3)
- **More parameters:** the program genome grows naturally (several layers, own EOS/opacity tables, all settings freed). The Gaussian-process surrogate switches to a neural-network surrogate trained on the growing run log.
- **More compute:** the evaluator is stateless, so the same code runs on a SLURM cluster or cloud batch. Multi-fidelity extends naturally: 1D coarse → 1D scoring grid → 2D/3D codes for robustness.
- **More autonomy:** today the physicist approves each experiment card. Next, the agent proposes its own hypotheses from gaps in the strategy atlas, under a compute budget and the plausibility guard, and humans review only the verdicts.

## 6. Risks
- The optimiser could exploit the missing laser-plasma instability model, mitigated by the intensity cap and a visible flag on every design.
- The jury's energy check may be strict, mitigated by calibrating against MULTI's reported energy, which integrates over time steps rather than as a trapezoid.
- LLM programs could be unsafe or broken, so they run in a restricted function signature, the output always passes the rule checker, and runs have timeouts.
- Running out of time is covered by freezing submissions 30 minutes before the end. Track 1 alone already yields valid designs for all three wavelengths.

## 7. Decisions needed
- **D1: plausibility cap on laser intensity.** Recommendation: cap Iλ² ≤ 2.5×10¹⁴ W µm²/cm² on the initial surface. That is about 2× current OMEGA/NIF direct-drive practice, roughly 2×10¹⁵ W/cm² at 351 nm. Also show a short curve of score versus cap so the jury sees the trade-off.
- **D2: team split.** Who owns physics, the optimiser, the cockpit and the pitch.
