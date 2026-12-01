# Feasibility envelope for laser direct drive of a solid cryogenic DT sphere (MULTI-IFE m150304, 1D)

This document defines the advisory physics screen implemented in `app/physics.py`.
The screen is deliberately conservative. It is not a jury rule set; it identifies
where a 1D MULTI-IFE result is likely to be optimistic or physically non-credible.

## 1. Brief rules and fixed assumptions

- Geometry: 1D spherical (`igeo=3`) direct drive.
- DT core: solid cryogenic DT at 0.225 g/cm³.
- Ablators: Be at 1.85 g/cm³ and Al at 2.70 g/cm³ (run by the cockpit runner), and Carbon (`C`) at graphite-like density ~2.0 g/cm³.
  - Be cannot be combined with Al or C in one design because the material blocks use different opacity-table groups.
  - Carbon (team decision, validated; pending mentor confirmation, see SUBMISSION.md): graphite-like Carbon at ~2.0 g/cm³ using MULTI's distributed Carbon tables (EOS entry labelled DLC) is allowed. It is not HDC (diamond, ~3.5 g/cm³). The screen emits an INFO finding `MAT-C` for Carbon designs, noting that the cockpit runner itself only runs Be/Al and Carbon designs must go through the optimiser backend. If a Carbon layer density is supplied and is ≥3.0 g/cm³ (HDC), the design is marked impossible.
- Laser slots:
  - 351 nm: 1.0 MJ delivered energy.
  - 527 nm: 1.5 MJ delivered energy.
  - 1053 nm: 2.0 MJ delivered energy.
- Peak power: ≤330 TW.
- Pulse table:
  - Linear interpolation.
  - Pulse window 0-15 ns.
  - Table must start at t=0 and with P=0, and end with P=0.
  - Point spacing ≥0.1 ns.
  - The supplied Fortran input path has a 100-point pulse-table limit.
- Scoring rerun: 400 uniform DT cells; ablator cell size ≤0.15 µm.
- Fixed transport/model assumptions: Spitzer-Haerm with flux limiter `flf=0.06`, multigroup radiation diffusion, 3D ray tracing with 100 rays, super-Gaussian order 8, `fwhm=1.78 R0`, `rmax=3.55 R0`.

## 2. Units and formulas checked

### 2.1 Pulse energy

The pulse table is linear, so trapezoidal integration is exact:

`E_pulse[kJ] = ∫ P[TW] dt[ns]`

because `1 TW ns = 10^12 W × 10^-9 s = 10^3 J = 1 kJ`.

### 2.2 Nominal intensity

The screen uses the standard spherical direct-drive nominal intensity

`I_max = P_max / (4π R0²)`

with:
- `P_max` in W,
- `R0 = R_DT + Σ d_ablator` in cm,
- `I_max` in W/cm².

For `P_max=330 TW`:

| R0 (µm) | I (W/cm²) |
|---:|---:|
| 1000 | 2.63e15 |
| 1300 | 1.55e15 |
| 1500 | 1.17e15 |
| 2000 | 6.56e14 |

This is a nominal surface intensity. The actual absorption surface evolves in the ray-traced simulation, but the LPI/coupling literature is normally expressed in terms of comparable nominal laser intensity.

### 2.3 Iλ²

The screen computes

`Iλ² = I_max × (λ_µm)²`

with λ in µm. For the three slots:

| λ (nm) | λ (µm) | λ² (µm²) |
|---:|---:|---:|
| 351 | 0.351 | 0.123201 |
| 527 | 0.527 | 0.277729 |
| 1053 | 1.053 | 1.108809 |

At `P=330 TW` and `R0=1000 µm`, the values are:
- 351 nm: `3.24e14 W µm²/cm²`
- 527 nm: `7.29e14 W µm²/cm²`
- 1053 nm: `2.91e15 W µm²/cm²`

### 2.4 Ablation-pressure estimate

The screen uses the common direct-drive scaling

`P_abl[Mbar] ≈ 40 (I15 / λ_µm)^(2/3)`

where `I15 = I / 1e15 W/cm²`.

This is an order-of-magnitude collisional estimate. Above roughly 150-200 Mbar, a purely collisional 1D model is increasingly suspect; inferred pressures near or above 300 Mbar in experiments depend on physics such as hot electrons that MULTI-IFE does not model.

At `P=330 TW`, `R0=1000 µm`:

| λ (nm) | P_abl estimate (Mbar) |
|---:|---:|
| 351 | 153 |
| 527 | 117 |
| 1053 | 74 |

### 2.5 DT mass

For `R_DT` in µm:

`M_DT[mg] = (4/3)π (R_DT×1e-4 cm)^3 × 0.225 g/cm³ × 1000 mg/g`

For example, `R_DT=1000 µm` gives `M_DT=0.942 mg`.

### 2.6 Degenerate-compression energy floor

Using the usual adiabat normalization

`α = P[Mbar] / (2.2 ρ^(5/3))`

the minimum pressure-energy scale per mass is estimated as

`ε_F ≈ 1.5 × 2.2 ρ^(2/3) Mbar cm³/g ≈ 0.33 ρ^(2/3) kJ/mg`.

For uniform convergence `CR`, mean density is

`ρ̄ = 0.225 CR³`

so

`E_F ≈ 0.122 M_DT[mg] CR² kJ`.

This is only a floor. A laser-driven implosion must also pay for ablation, kinetic energy, shocks, radiation, conduction and coupling losses.

## 3. Main physical limitations

### 3.1 MULTI-IFE omissions

MULTI-IFE includes 1D spherical Lagrangian hydrodynamics, two-temperature plasma physics, heat transport, radiation diffusion, burn/alpha physics and ray tracing. It does not model:
- cross-beam energy transfer (CBET),
- two-plasmon decay (TPD),
- stimulated Raman scattering (SRS),
- stimulated Brillouin scattering (SBS),
- hot-electron generation and transport,
- laser imprint,
- Rayleigh-Taylor or other multidimensional hydrodynamic instabilities.

Therefore, any LPI threshold in this screen is a credibility threshold for the simulation, not a hard mathematical bound on the input file.

### 3.2 Flux limiter

`flf=0.06` is a common direct-drive flux limiter for 351 nm modeling at moderate intensity, but it is not wavelength-universal.

Advisory validity limits used by the screen:
- 351 nm: warning above `1e15 W/cm²`
- 527 nm: warning above `2e14 W/cm²`
- 1053 nm: warning above `1e13 W/cm²`

The 1ω limit is intentionally severe: experiments and nonlocal-transport studies require much larger effective flux limiters at useful 1ω intensities.

### 3.3 Laser-plasma instabilities

The conservative 1D-credible envelope uses:
- `Iλ² ≤ 1e14 W µm²/cm²` as an information threshold,
- `Iλ² > 5e14 W µm²/cm²` as a warning,
- `Iλ² ≥ 1e15 W µm²/cm²` as not-possible/not-credible.

The last value is aligned with the brief’s statement that `~1e15 W µm²/cm²` is already aggressive.

Wavelength-specific nominal-intensity caps used by the screen:

| Wavelength | INFO | WARNING | NOT-POSSIBLE / NOT-CREDIBLE | Rationale |
|---:|---:|---:|---:|---|
| 351 nm | >3.5e14 W/cm² | >1e15 W/cm² | >3e15 W/cm² | hot-electron onset at few 1e14; TPD/preheat and CBET become serious; >3e15 is beyond the useful collisional database |
| 527 nm | — | >2e14 W/cm² | >1e15 W/cm² | 2ω transmission/LPI data degrade strongly between these values |
| 1053 nm | — | >1e14 W/cm² | >5e14 W/cm² | 1ω absorption and hot-electron production are already problematic around 1e14 W/cm² |

These 527 nm and 1053 nm caps are judgement calls stricter than the minimal brief-only `Iλ²` cap.

### 3.4 Minimum R0 implied by the caps at 330 TW

Using

`R0_min = sqrt(P / (4π I_cap))`

with `P=330 TW`:

| λ | WARNING cap | R0_min at warning | NOT-POSSIBLE cap | R0_min at not-possible | Brief-only Iλ²=1e15 cap | R0_min brief-only |
|---:|---:|---:|---:|---:|---:|---:|
| 351 nm | 1e15 | 1.62 mm | 3e15 | 0.94 mm | 8.12e15 | 0.57 mm |
| 527 nm | 2e14 | 3.62 mm | 1e15 | 1.62 mm | 3.60e15 | 0.85 mm |
| 1053 nm | 1e14 | 5.12 mm | 5e14 | 2.29 mm | 9.02e14 | 1.71 mm |

### 3.5 Energy-in-window constraint

The minimum average power needed to deliver the slot energy in 15 ns is:
- 351 nm, 1.0 MJ: 66.7 TW
- 527 nm, 1.5 MJ: 100 TW
- 1053 nm, 2.0 MJ: 133 TW

For 1053 nm, the 5e14 W/cm² not-possible cap implies `R0 ≥ 1.46 mm` even for a flat-top 133 TW pulse. Real shaped pulses have peak power above average, so practical 1053 nm designs need still larger `R0` or become non-credible by the screen’s LPI/absorption criteria.

## 4. Pre-run rules implemented in `assess_design`

| ID | Quantity | INFO | WARNING | IMPOSSIBLE | Notes |
|---|---|---|---|---|---|
| A1 | Wavelength slot | — | — | not one of 351/527/1053 nm | Energy budget is checked by A4 |
| A2 | Pulse table | — | interior P=0 points | malformed, t0≠0, t_end>15 ns, P endpoints not 0, P<0, Δt<0.1 ns, >100 points | >100 is a supplied-runner limit |
| A3 | Peak power | — | — | >330 TW | Brief rule |
| A4 | Pulse energy | — | more than 1% below slot | more than 1% above slot, or zero energy | 1% is an advisory tolerance; core checker may be stricter |
| A5 | Ablator material | — | — | material other than Be/Al/C; or Be combined with Al or C | Opacity-group mismatch |
| MAT-C | Carbon ablator | C present (graphite-like ~2.0 g/cm³): allowed per team/mentor note, not HDC; cockpit runner only runs Be/Al — use the optimiser backend | — | C density ≥3.0 g/cm³ if a density is given (HDC) | Never impossible for graphite-like C |
| A6 | Geometry | — | — | non-positive radius/thickness | Brief rule |
| A7 | MULTI intensity range | — | — | I>1e16 W/cm² | Code-validity envelope |
| A8 | Iλ² | >1e14 | >5e14 | ≥1e15 | LPI credibility |
| A9 | Wavelength-specific intensity | 351 nm >3.5e14 | 351 nm >1e15; 527 nm >2e14; 1053 nm >1e14 | 351 nm >3e15; 527 nm >1e15; 1053 nm >5e14 | Judgement caps based on LPI/absorption data |
| A10 | Ablation pressure estimate | — | >150 Mbar | >300 Mbar | >300 Mbar needs physics absent from the code |
| A11 | Flux-limiter validity | — | above wavelength-specific limit | — | Model credibility warning |
| A12 | Final 10-90% rise time | — | <0.4 ns | <0.1 ns | Pulse-shaping practicality |
| A13 | Peak/foot contrast | — | >275:1 | >1000:1 | 1000:1 is a reproducibility judgement |
| A14 | Final-optics fluence | — | >8 J/cm² at 351/527 nm | >12 J/cm² at 351/527 nm | NIF-aperture context only |
| A15 | Be thickness | — | <7 µm or >170 µm | — | Fabrication evidence range |
| A16 | Al thickness | — | any Al; extra note if >50 µm | — | Mid-Z/radiative-preheat risk |
| A17 | Solid DT sphere | normal designs get INFO | — | R_DT>5000 µm | ICF-grade solid sphere is undemonstrated |
| A18 | Outer target size | R0>1000 µm | — | — | Reference Be capsule scale |
| A19 | Zoning | non-scoring exploration grid | — | — | Jury reruns on scoring grid |
| A20 | Interface cell-mass ratio | — | q<1/3 or q>3 | — | Lagrangian zoning judgement (Be/Al inner layer) |
| A21 | Energy headroom | always INFO if computable | — | — | α=1 density bound |
| A22 | First-shock adiabat estimate | α1<1 or α1>5 | — | — | Very rough estimate only |

## 5. Post-run rules implemented in `assess_result`

The core toolkit reports `r_peak_um` as the scoring radius, not necessarily the full DT outer radius. If the reported scored mass fraction is `m`, the convergence of the scored mass shell is

`CR_shell = R_DT m^(1/3) / R_score`.

If `m` is unavailable, the fallback is `CR≈R_DT/R_score`.

| ID | Quantity | INFO | WARNING | IMPOSSIBLE / NOT-CREDIBLE | Notes |
|---|---|---|---|---|---|
| B0 | Positive score present | no positive score | — | — | Limits later checks |
| B1 | Reported laser energy | missing reported energy | differs by >1% | exceeds slot by >1% | Brief consistency |
| B2 | Absorbed fraction | reported value; CBET reminder | 1053 nm f_abs>0.6 | — | Only if result supplies absorption |
| B3 | Scored-shell convergence | — | CR>16 | CR>30 | 1D credibility |
| B4 | Density-equivalent convergence `CRρ=(ρ_peak/0.225)^(1/3)` | spike index >1.5 | CRρ>16 | CRρ>30 | Identifies narrow central spikes |
| B5 | Implosion velocity | — | >400 km/s | >500 km/s | If result supplies velocity |
| B6 | Compression-energy floor | — | >10% of laser energy | >25% of laser energy | Coupling plausibility |
| B7 | Peak timing | long coast after laser | peak near simulation end | peak at/near 100 ns scoring boundary | Convergence of time maximum |
| B8 | Zoning convergence | — | score shift >5% | score shift >10% | If both scores are supplied |
| B9 | Uniform-sphere profile comparison | outside factor 0.5-2 | — | — | Uses corrected mass-fraction formula |
| B10 | Realism derate | always if score>0 | — | — | Suggests `S_real ≲ 0.8 S` before additional LPI losses |

### B9 uniform-sphere formula

For a self-similarly compressed uniform sphere evaluated at scored mass fraction `m`,

`S_uniform = ρ_DT0 R_DT[cm] CR_shell² m^(1/3)`.

The old half-mass special case `0.1786 R_DT[cm] CR²` is valid only when `m=0.5`, because `0.1786 = 0.225 × 0.5^(1/3)`. It is not valid for arbitrary reported `mass_frac`.

## 6. Design-space implications

- Be remains the sensible ablator for the cockpit runner. Al is allowed by the brief but carries radiative-preheat and fabrication risk, and earlier numerical sweeps finding Be better are physically plausible. Graphite-like Carbon (~2.0 g/cm³) is allowed per the team/mentor note but must be run through the optimiser backend, not the cockpit runner.
- 351 nm is the only slot that can plausibly use ~1 mm targets at high peak power. It still operates above the conservative 1D-credible `Iλ²` envelope.
- 527 nm can be run, but credible designs need either larger targets or lower peak power than 351 nm designs.
- 1053 nm is very difficult to make credible in this geometry: the energy budget forces high average power, while 1ω absorption/hot-electron limits force low intensity or large targets.
- Peak densities around 40 g/cm³ correspond to `CRρ≈(40/0.225)^(1/3)=5.6`, far below the `CR≈16` credibility warning; there is convergence headroom in 1D, but LPI and real multidimensional uniformity are the limiting concerns.

## 7. Source-quality notes

The screen intentionally does not depend on exact single-paper thresholds where the literature is geometry- and platform-dependent. The numerical guard rails combine:
- hackathon brief rules,
- standard direct-drive intensity and ablation-pressure scalings,
- OMEGA/NIF direct-drive credibility envelopes,
- published evidence that LPI, CBET, hot electrons and nonlocal transport are not captured by this 1D model,
- conservative engineering judgement where no hard threshold exists.

Dubious or unverifiable items from the research draft were not used as hard rules:
- a future-looking “Nature Communications 2026” material-dependent ablation-pressure citation,
- a future-looking “arXiv 2605...” 2ω penalty citation,
- a claimed velocity-nonuniformity formula `δv/v ∼ (C−1)^−1`, which has the wrong qualitative convergence trend.

The Carbon allowance (graphite-like ~2.0 g/cm³, not HDC) is a validated team decision pending mentor confirmation; see SUBMISSION.md.
