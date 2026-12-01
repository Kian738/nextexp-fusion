# Feasibility envelope for laser direct drive of a solid cryogenic DT sphere (MULTI-IFE m150304, 1D)

## How to read this report

Statements are tagged as follows:

- A **URL** means the statement is a sourced fact.
- **[derived]** means my own arithmetic on sourced numbers or on the brief's inputs.
- **[judgement]** means no published hard threshold exists and I chose one. Every number tagged [judgement] can be changed in code.
- **[brief]** means a rule set by the hackathon organisers.

Status levels are **OK**, **INFO**, **WARNING** and **NOT-POSSIBLE**. In the post-run table I use **NOT-CREDIBLE** instead of NOT-POSSIBLE: the result exists, but a 1D code cannot be trusted there.

---

## 1. Executive summary

1. **The binding physical constraint is laser-plasma instability (LPI), not laser hardware.**
   - 330 TW and 1–2 MJ are within NIF-class capability.
   - The intensity on a 1–1.3 mm target at 330 TW is (1.5–2.6)×10¹⁵ W/cm². This is above every measured LPI onset at every wavelength.
   - MULTI-IFE models none of these instabilities (no TPD, SRS, SBS, CBET or hot electrons), so its coupling and compression are optimistic above the thresholds.
2. **351 nm** is the only wavelength where the brief's design space (R_DT ≈ 0.9–1.3 mm, P_max up to 330 TW) is defensible.
   - It is still above the 1D-credible envelope of Iλ² ≤ 10¹⁴ W µm²/cm².
3. **527 nm at 1.5 MJ** needs a peak intensity of at most ~10¹⁵ W/cm². This is a judgement limit based on 2ω transmission data.
   - At 330 TW that forces R0 ≥ 1.62 mm. Alternatively, P_max must drop to ~181 TW at R0 = 1.2 mm.
   - The f = 0.06 flux limiter is outside its calibrated range above 2×10¹⁴ W/cm².
4. **1053 nm at 2 MJ** is effectively ruled out for R0 ≲ 1.46 mm under a conservative intensity cap of 5×10¹⁴ W/cm².
   - Reason: delivering 2 MJ within 15 ns needs an average power of at least 133 TW.
   - The flux limiter of 0.06 is wrong for 1ω at any useful intensity; the calibrated value is ~0.14–0.2.
5. **Pulse-shape hardware limits:**
   - About 0.1 ns minimum edges.
   - About 0.4 ns internal rise.
   - Dynamic range (peak:foot) ≲ 275–300:1.
6. **Fabrication:**
   - Be coatings up to ~170 µm on ~2 mm spheres are demonstrated.
   - No ICF capsule data exist for Al.
   - An ICF-grade *solid* DT sphere of ~1 mm radius has never been demonstrated. This is a technology-readiness risk, not a physics no-go.
7. **1D credibility for solid-sphere compression:**
   - The convergence ratio (CR) for uniform compression is CR = (ρ/0.225)^{1/3}, so peak densities of ~40 g/cc mean CR ≈ 5.6.
   - There is headroom up to ~900 g/cc (CR ≈ 16) before the 1D-credible convergence limit is reached.
   - Expect the real areal density ρR to be ≤ ~80% of the 1D value, even with better transport.

---

## 2. Research findings by topic

### 2.1 The code: what MULTI-IFE models and what it omits

- **Physics included:** two-temperature hydrodynamics, 3D ray tracing, thermal diffusion, multigroup radiation, DT burn and alpha diffusion, in a 1D spherical Lagrangian frame. https://data.mendeley.com/datasets/cnrvy8czt7/1
- **Intensity range:** intended for laser-matter interaction below 10¹⁶ W/cm². https://ui.adsabs.harvard.edu/abs/2016CoPhC.203..226R/abstract
- **Multi-D effects:** the authors state that it leaves aside hydrodynamic instabilities. https://attoworld.de/fileadmin/user_upload/tx_attoworld/publications/paper_ComputerPhysicsCommunications_Y2016_M02_D24_V203_Pageref226.pdf
- **[derived] Consequences:**
  - It has no CBET, TPD, SRS, SBS, hot-electron or nonlocal-transport models.
  - Every rule below that concerns LPI is therefore a rule about *where the code's answer stops being physical*.

### 2.2 Thermal transport and the flux limiter f = 0.06

- **Standard practice:** f = 0.06 has been the direct-drive standard for many years. https://www.osti.gov/pages/servlets/purl/1662037
- **Where it fails at 351 nm:** it disagrees with experiment at ~10¹⁵ W/cm² but agrees at lower intensity. https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.101.055002
- **Effect on areal density:** with nonlocal transport, measured ρR is typically ~80% of predicted. https://www-internal.psfc.mit.edu/research/hedp/Papers/McCroryPoP2008.pdf
- **Wavelength dependence:** nonlocal effects matter above ~1×10¹³ (1ω), ~2×10¹⁴ (2ω) and ~1×10¹⁵ W/cm² (3ω).
  - For 1ω the fitted flux limiter is f ≈ 0.14 at 10¹³–10¹⁴ W/cm² and f ≈ 0.20 at 10¹⁴–10¹⁵ W/cm².
  - Source: https://arxiv.org/pdf/2304.14851
- **Preheat:** preheat remains under-predicted even with a flux limiter. https://www.osti.gov/servlets/purl/1562403

### 2.3 Intensity on target and coupling to the beam

- **Definition:** I₀ = P/(4πr²). https://www.osti.gov/pages/servlets/purl/17427744
- **[derived] Caveats when evaluated at R0 (the initial outer radius):**
  - This gives a *nominal* intensity, not a strict upper bound.
  - Early in the pulse, light is absorbed at the critical radius r_c > R0, so the true intensity is lower.
  - Late in the pulse the critical surface moves inward. The beam stays at 1.78 R0 FWHM, so some light misses or refracts away.
- **Beam-to-target ratio:**
  - The CBET-optimal ratio is ~0.7–0.8. https://ui.adsabs.harvard.edu/abs/2011APS..DPPYI3001I/abstract
  - Below 0.8, imprint-driven nonuniformity grows. https://www.researchgate.net/publication/372169334
  - The brief fixes fwhm/(2R0) = 0.89, so this is not a design variable (INFO only).
- **[derived] Intensity and Iλ² at P = 330 TW** (λ² = 0.123, 0.278 and 1.109 µm² for 351, 527 and 1053 nm):

| R0 (µm) | I (W/cm²) | Iλ² @351 | Iλ² @527 | Iλ² @1053 |
|---|---|---|---|---|
| 1000 | 2.6e15 | 3.2e14 | 7.3e14 | 2.9e15 |
| 1300 | 1.55e15 | 1.9e14 | 4.3e14 | 1.7e15 |
| 1500 | 1.17e15 | 1.4e14 | 3.2e14 | 1.3e15 |
| 2000 | 6.6e14 | 0.8e14 | 1.8e14 | 7.3e14 |

### 2.4 Laser-plasma instabilities and hot electrons

**General scaling**
- Parametric instabilities scale with Iλ². https://www.osti.gov/servlets/purl/941389
- At 1 µm, LLNL found that hot electrons and low absorption are problems above ~5×10¹⁴ W/cm². https://www.osti.gov/servlets/purl/5222645

**Thresholds**
- Single-beam absolute thresholds (I in units of 10¹⁴ W/cm² at 351 nm; L in µm; T in keV):
  - SRS: I_thr = 2377/L^{4/3}.
  - TPD: I_thr = 233·T/L.
  - Source: https://link.aps.org/accepted/10.1103/PhysRevLett.120.055001
- The TPD threshold parameter η = I₁₄λL/(70.9 T) exceeds the threshold when η > 1. https://pubs.aip.org/aip/pop/article/22/5/052704/110767
  - **[derived]** η ∝ λ. At equal I, L and T, 527 nm is 1.5× and 1053 nm is 3× closer to threshold than 351 nm.
- **[derived] Example:** for L ≈ 500 µm and T ≈ 4 keV, I_TPD ≈ 1.9×10¹⁴ and I_SRS ≈ 0.6×10¹⁴ W/cm². An ignition-scale corona exceeds both.
- At NIF scale, SRS dominates over TPD near quarter-critical density. https://link.aps.org/accepted/10.1103/PhysRevLett.120.055001

**Measured onsets and practical ceilings**
- The hot-electron onset is ~3.5×10¹⁴ W/cm² for CH and ~6×10¹⁴ W/cm² for Si at 351 nm. https://www.osti.gov/servlets/purl/1617890
- TPD preheat limits direct-drive peak intensity to ~10¹⁵ W/cm². https://www.osti.gov/pages/servlets/purl/1432355

**Hot-electron tolerance**
- Measured hot-electron fractions are 0.7–2.9%; 0.5–1% at ~50 keV is typically tolerated. https://link.aps.org/accepted/10.1103/PhysRevLett.120.055001
- The fuel adiabat suffers if more than ~0.15% of laser energy reaches the fuel. https://www.osti.gov/servlets/purl/1617890
- Ignition fails if 1–2% of shell kinetic energy goes into fuel preheat. https://www.osti.gov/servlets/purl/1227898
- Hot-electron temperatures are 40–100 keV, with range ∝ E^1.2. https://pubs.aip.org/aip/mre/article/2/2/37/152262

**527 nm data**
- SBS onset is 0.2×10¹⁴ W/cm² and SRS onset is 1.4×10¹⁴ W/cm². https://ui.adsabs.harvard.edu/abs/2024PhPl...31b2107W/abstract
- Beam transmission is good at ≤2×10¹⁴ W/cm² and strongly reduced up to 10¹⁵ W/cm². https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.94.085005

**1053 vs 351 nm**
- On Be/Al disks at 10¹⁴ W/cm²: absorption is 32–39% at 1.06 µm versus 90% at 0.35 µm.
- Hot-electron fractions in the same experiment are ~10⁻² versus ~10⁻⁴. https://www.researchgate.net/publication/238024341
- Spherical theory gives absorption >0.5 below ~10¹⁵ W/cm² at 1.06 µm. https://www.osti.gov/etdeweb/biblio/5343740

**CBET (not modelled)**
- CBET reduces absorption by 10–20%. https://ui.adsabs.harvard.edu/abs/2011APS..DPPYI3001I/abstract
- It reduces ablation pressure by ~40% and implosion velocity by ~15% on OMEGA. https://www.osti.gov/pages/servlets/purl/1255561
- It becomes significant above ~5×10¹⁴ W/cm². https://www.researchgate.net/publication/234898115

### 2.5 Ablation pressure

**Scaling laws**
- P_abl ≈ 40 (I₁₅/λ_µm)^{2/3} Mbar. Reaching ~100 Mbar needs ~10¹⁵ W/cm². https://www.sciencedirect.com/science/article/pii/S2468080X17300249
- A variant with material dependence: 45 (A/Z)^{1/3} (I/λ)^{2/3}. https://www.nature.com/articles/s41467-026-69667-8
  - **[derived]** (A/Z)^{1/3} ≈ 1.31 for Be and 1.28 for Al.

**The ~300 Mbar regime depends on hot electrons**
- More than 300 Mbar has been inferred at ~3×10¹⁵ W/cm² absorbed. https://www.researchgate.net/publication/325304635
- About 300 Mbar at 2×10¹⁵ W/cm² (351 nm) is ~2× the collisional-only expectation. https://theses.hal.science/tel-01242131/
- **[derived]** A collisional-only 1D code cannot credibly produce more than ~150–200 Mbar.

**2ω penalty**
- At 1.6×10¹⁵ W/cm², 2ω needs ~40% more energy than 3ω.
- Ablation velocity is ~3.6 µm/ns (2ω) versus ~5 µm/ns (3ω).
- Source: https://arxiv.org/pdf/2605.26701

**[derived] Values at 330 TW on R0 = 1 mm** (incident intensity taken as absorbed, so these are upper bounds):

| λ (nm) | P_abl (Mbar) |
|---|---|
| 351 | ~150 |
| 527 | ~117 |
| 1053 | ~74 |

### 2.6 Mass ablation and burn-through

- An experimental scaling ṁ ∝ I^{1/3} λ^{-4/3} Z^{3/8} is reported. https://www.researchgate.net/publication/224552185
  - **[judgement]** The prefactor in the available snippet is truncated or ambiguous in units. Use the *exponents only*, and calibrate the prefactor against one MULTI-IFE run.
- Hydro-equivalent direct-drive designs ablate ~15–20% of mass during the foot and ~25–30% overall. https://iopscience.iop.org/article/10.1088/1741-4326/add74f
- **[derived]** For a solid DT sphere, burning through the Be is *not* catastrophic: DT then acts as its own ablator. Ablator thickness is therefore an optimisation variable, not a feasibility rule.

### 2.7 Be vs Al ablators

**Be advantages**
- Be gives higher ablation pressure than CH. https://www.researchgate.net/publication/299549614
- Its low opacity and high density give high rocket efficiency. https://researchgate.net/publication/326664868

**Mid-Z (Al-like) drawbacks**
- Mid-Z ablators radiate more in the corona and preheat the fuel radiatively, which decompresses the ablator and lowers peak density.
- Designs that use them place a CH layer underneath as a shield. https://pubs.aip.org/aip/pop/article/22/3/032703/1079495
- **[derived]** In this brief Be and Al cannot be mixed, so an Al design cannot have a low-Z shield.

**Mid-Z advantages (none of which the code credits)**
- Higher collisional absorption. https://link.aps.org/accepted/10.1103/PhysRevLett.116.155002
- A higher hot-electron threshold (Si ~6×10¹⁴ vs CH ~3.5×10¹⁴ W/cm²). https://www.osti.gov/servlets/purl/1617890
- The code models no LPI, so it gives Al no credit for this.

**Conclusion:** the finding from earlier sweeps that Be beats Al is consistent with this literature.

### 2.8 Rayleigh-Taylor stability, convergence and the 1D-credibility envelope

**Growth and shell integrity**
- RT growth rate: Γ = 0.9√(kg) − β k V_a, with β ≈ 3–4. https://www.researchgate.net/publication/228600955
- The shell risks breakup when the in-flight aspect ratio (IFAR) exceeds ~30.
- Typical direct-drive designs use v ≈ 400 km/s and adiabat 2–3. https://pubs.aip.org/aip/pop/article/22/11/110501/109006

**Conservative 1D-credible envelope**
- Limits: CR ≤ 16, IFAR ≤ 30, v ≤ 400 km/s, Iλ² ≤ 10¹⁴ W µm²/cm². https://www.osti.gov/servlets/purl/1867097
- Basis: high-adiabat OMEGA shots agreed with 1D for CR < 17.
- An IFAR limit below 30 may be needed. https://www.osti.gov/pages/servlets/purl/1804412

**How far real implosions fall short of 1D**
- Low-adiabat OMEGA cryogenic shots reached less than 10% of 1D yield. https://www.osti.gov/biblio/22220652
- The best shots reach Y/Y1D ≈ 0.3. https://arxiv.org/pdf/1803.10276
- Velocity nonuniformity is amplified as δv/v ∼ (C−1)⁻¹. https://www.sciencedirect.com/science/article/pii/S2468080X17300249

**[derived] Solid-sphere geometry**
- There is no shell, so IFAR is not defined before a run.
- For uniform compression CR = (ρ/0.225)^{1/3}:

| Density (g/cc) | CR |
|---|---|
| 40 | 5.6 |
| 200 | 9.6 |
| 922 | 16 |

- Kidder solid-sphere ρR is dominated by a narrow central density spike. https://iopscience.iop.org/article/10.1088/1741-4326/ae70a3
  - The score uses the radius holding ≥50% of the mass, which penalises that spike.

### 2.9 Kidder compression, adiabat and energy budget

- Kidder computed compressions above 10⁴-fold, assuming *programmed absorbed power and perfect uniformity*. https://www.osti.gov/biblio/4327348
- Adiabat definition: α = P[Mbar] / (2.2 ρ^{5/3}). https://dspace.mit.edu/bitstream/handle/1721.1/58747/Smalyuk-2010-Implosion%20Experiment.pdf
- **[derived] Minimum (Fermi) energy per mass:** ε_F = 1.5 × 2.2 ρ^{2/3} Mbar·cm³/g ≈ 0.33 ρ^{2/3} kJ/mg.
  - This is 33 kJ/mg at 1000 g/cc.
  - Writing the mean density at convergence CR as ρ̄ = 0.225·CR³ gives E_F ≈ 0.122 · M[mg] · CR² kJ.
- **[derived] Shock timing:** a strong first shock into DT gives ρ₁ ≈ 4 × 0.225 = 0.9 g/cc, so α₁ ≈ P₁/1.85 Mbar.
  - A ~2–5 Mbar first shock therefore corresponds to α ≈ 1–3.
  - In a Kidder ramp, the goal is that no later shock overtakes this first one before the fuel is compressed.

### 2.10 Laser technology

**Power and energy**
- NIF: 2.2 MJ and ~450 TW at 3ω, up to 500 TW for lower-energy pulses. https://nifuserguide.llnl.gov/home/4-laser-system/41-nif-laser-configuration
- 2ω energy capacity is ~1.5× that of 3ω. https://www.researchgate.net/publication/241333907
- **[derived]** All three slots and 330 TW lie within NIF-class capability.

**Pulse shaping**
- Initial rise ~100 ps; internal rise ~400 ps. https://www.osti.gov/pages/servlets/purl/1259761
- Pulse durations of 0.1–30 ns with contrast up to 275:1. https://www.sciencedirect.com/science/article/abs/pii/S0920379612004310
- More than 300:1 has been demonstrated. https://www.osti.gov/pages/servlets/purl/1259761

**Frequency conversion**
- More than 80% peak efficiency at 3 GW/cm² 1ω drive. https://www.academia.edu/26844370
- About 75% energy efficiency. https://www.osti.gov/servlets/purl/503421
- **[judgement]** Efficiency falls in the low-power foot.

**Optics damage**
- Damage growth is avoided below ~4 J/cm² at 3ω.
- The 2.05 MJ shot had local maxima of ~12 J/cm². https://www.osti.gov/servlets/purl/2205295
- Mean fluence at the final optics is ~8 J/cm². https://www.osti.gov/servlets/purl/1113431
- Fluence scales with pulse length as τ^½. https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6920765
- 1ω damage is not limiting. https://www.osti.gov/servlets/purl/923116
- **[derived]** Assuming 192 beams of 37 cm (2.63×10⁵ cm²), 1 MJ at 3ω gives ~3.8 J/cm² average. This is not binding.

### 2.11 Cryogenic DT and ablator fabrication

**DT ice**
- DT solidifies at 19.7 K and cannot be machined. https://www.osti.gov/servlets/purl/936493
- The ice roughness specification is ~1 µm rms in all modes. https://higherlogicdownload.s3.amazonaws.com/APS/.../CryogenicDTandDT2TargetsForInterialConfinementFusion.pdf
- Demonstrated ICF ice layers are thin shells: 68 µm in a 2 mm capsule (NIF). https://www.osti.gov/servlets/purl/1114721
- Solid hydrogen pellets of 1–10 mm diameter exist, but for magnetic-fusion fuelling and not to ICF tolerances. https://www.researchgate.net/publication/244311693

**Be coatings**
- Up to 170 µm demonstrated on spheres. https://www.researchgate.net/publication/255527507
- 7–120 µm on mandrels, with roughness of 250 nm rms (13 µm films) down to 75 nm rms (80 µm films). https://digital.library.unt.edu/ark:/67531/metadc689564/
- Reference design: 2 mm diameter, 150 µm wall. https://www.osti.gov/servlets/purl/936493
- Cracking and delamination grow with thickness. https://www.osti.gov/servlets/purl/1022892

**Al**
- I found no ICF capsule fabrication data. Only a 7 µm Al layer appears in a design study. https://arxiv.org/pdf/1702.05587

### 2.12 Zoning

- The ablation region is inherently under-resolved, and coarse zoning raises the computed ablation pressure. https://pubs.aip.org/aip/adv/article/11/10/105208/661197
- Fine initial zoning recovers agreement with Eulerian simulations and analytic scaling laws. https://www.osti.gov/biblio/1829629
- Shocks are smeared over 3–4 zones. https://iopscience.iop.org/article/10.1088/1749-4699/1/1/015005/pdf
- **[derived]** DT cell size is R_DT/400, i.e. 2.5 µm at 1 mm. At CR ≈ 6 the core still spans tens of cells.

---

## 3. Derived design-space consequences

Formulas: R0_min = √(P / (4π I_cap)), and P_allowed = I_cap · 4πR0².

### 3.1 Minimum outer radius R0 at P_max = 330 TW

| λ | WARNING I-cap | R0_min (WARNING) | NOT-POSSIBLE I-cap | R0_min (NOT-POSSIBLE) | Brief-only cap (Iλ² = 1e15) | R0_min (brief) |
|---|---|---|---|---|---|---|
| 351 | 1e15 | 1.62 mm | 3e15 | 0.94 mm | 8.1e15 | 0.57 mm |
| 527 | 2e14 | 3.62 mm | 1e15 | 1.62 mm | 3.6e15 | 0.85 mm |
| 1053 | 1e14 | 5.1 mm | 5e14 | 2.29 mm | 9.0e14 | 1.71 mm |

### 3.2 Energy-in-window constraint

The constraint is P_avg ≥ E / 15 ns, using the NOT-POSSIBLE intensity cap with a flat-top pulse:

| λ | E | Minimum P_avg | R0_min even with a flat-top pulse |
|---|---|---|---|
| 351 | 1.0 MJ | 66.7 TW | 0.42 mm |
| 527 | 1.5 MJ | 100 TW | 0.89 mm |
| 1053 | 2.0 MJ | 133 TW | **1.46 mm** |

**Conclusion:** with a real shaped pulse (peak > average), 1053 nm needs R0 ≳ 1.7–2.3 mm.

### 3.3 Allowed peak power at R0 = 1.2 mm (area 0.181 cm²)

| λ | Allowed peak power |
|---|---|
| 351 | 543 TW, so the 330 TW cap binds |
| 527 | 181 TW |
| 1053 | 90 TW, which is below the 133 TW average needed, so NOT-POSSIBLE |

---

## 4. Table A — Pre-run feasibility rules (computable from inputs only)

**Notation and units:**
- t in ns, P in TW, R in µm.
- R0 = R_DT + Σd_i.
- I_max = P_max / (4π (R0·10⁻⁴ cm)²) in W/cm².
- λ in µm.
- E_pulse = ∫P dt (TW·ns = kJ), trapezoidal on the linear table.
- M_DT = (4/3)π R_DT³ × 0.225.
- Layers are listed inside → out.

| ID | Quantity / formula | WARNING | NOT-POSSIBLE | Justification & source |
|---|---|---|---|---|
| A1 | Slot (λ, E) ∈ {(351, 1.0 MJ), (527, 1.5 MJ), (1053, 2.0 MJ)} | – | any other pair | [brief] |
| A2 | Pulse table: t strictly increasing, t₀ = 0, t_end ≤ 15, P₀ = P_end = 0, all P ≥ 0, every Δt ≥ 0.1 ns | interior P = 0 point (multi-pulse gap; [judgement]) | any violation | [brief] |
| A3 | P_max = max P_i | – | > 330 TW | [brief]. NIF is capable of ~450–500 TW (https://nifuserguide.llnl.gov/home/4-laser-system/41-nif-laser-configuration) |
| A4 | E_pulse vs E_slot | \|E_pulse/E_slot − 1\| > 1% ([judgement] tolerance) | E_pulse > 1.01·E_slot | [brief]. Note E_slot/330 TW ≥ 3.0, 4.5 and 6.1 ns of full-power-equivalent duration |
| A5 | Materials: every layer ∈ {Be (1.85), Al (2.70)}; not both | – | other material, or Be and Al mixed | [brief] |
| A6 | Geometry: R_DT > 0 and all d_i > 0 | – | any ≤ 0 | [brief] |
| A7 | I_max (code validity) | – | > 1e16 W/cm² | MULTI-IFE range (https://ui.adsabs.harvard.edu/abs/2016CoPhC.203..226R/abstract) |
| A8 | Iλ² = I_max·λ² (W µm²/cm²) | > 5e14 ([judgement]; anchored on LLNL 1 µm problems at 5e14 W/cm², https://www.osti.gov/servlets/purl/5222645). INFO if > 1e14 (outside the 1D-credible envelope, https://www.osti.gov/servlets/purl/1867097) | ≥ 1e15 | [brief] ("already aggressive"). LPI scales with Iλ² (https://www.osti.gov/servlets/purl/941389) |
| A9a | I_max at 351 nm | > 1e15 (TPD-limited ceiling, https://www.osti.gov/pages/servlets/purl/1432355; CBET > 5e14, https://www.researchgate.net/publication/234898115). INFO > 3.5e14 (hot-electron onset, https://www.osti.gov/servlets/purl/1617890) | > 3e15 [judgement]: beyond the database, where >300 Mbar relies on hot electrons (https://www.researchgate.net/publication/325304635) | At 330 TW this means R0 ≥ 0.94 mm |
| A9b | I_max at 527 nm | > 2e14 (transmission degrades, https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.94.085005) | > 1e15 [judgement]: strong transmission loss up to 1e15 (same source). Brief-only limit would be 3.6e15 | At 330 TW this means R0 ≥ 1.62 mm |
| A9c | I_max at 1053 nm | > 1e14 (32–39% absorption and ~1e-2 hot-electron fraction already at 1e14, https://www.researchgate.net/publication/238024341) | > 5e14 [judgement]: LLNL hot-electron/absorption problems (https://www.osti.gov/servlets/purl/5222645). Brief-only limit would be 9e14 | Combined with A4, R0 must be ≳ 1.46 mm |
| A10 | Ablation-pressure estimate P_abl = 40 (I_max/1e15/λ)^{2/3} Mbar | > 150 Mbar (collisional-only limit, [derived] from https://theses.hal.science/tel-01242131/) | > 300 Mbar (requires hot electrons, not modelled; https://www.researchgate.net/publication/325304635) | Scaling law from https://www.sciencedirect.com/science/article/pii/S2468080X17300249 |
| A11 | Flux-limiter validity: I_max vs 1e15 (351) / 2e14 (527) / 1e13 (1053) | above the limit (f = 0.06 outside its calibrated range) | – (model credibility, not physics) | https://arxiv.org/pdf/2304.14851, https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.101.055002 |
| A12 | Final rise time t₁₀₋₉₀ to P_max (linear interpolation, last 10% crossing before the peak) | < 0.4 ns | < 0.1 ns | NIF pulse generator: ~100 ps initial edge, ~400 ps internal (https://www.osti.gov/pages/servlets/purl/1259761) |
| A13 | Dynamic range C = P_max / min(P_i > 0, interior points, t_i < t_peak) | > 275 | > 1000 [judgement]: >3× demonstrated, so not reproducible | 275:1 spec (https://www.sciencedirect.com/science/article/abs/pii/S0920379612004310); >300:1 shown (https://www.osti.gov/pages/servlets/purl/1259761) |
| A14 | Average optics fluence F = E/(192 × 37² cm²) = E/2.63e5 cm² (NIF aperture assumption) | > 8 J/cm² at 351 or 527 ([judgement]: 351 limits applied to 527) | > 12 J/cm² | https://www.osti.gov/servlets/purl/1113431, https://www.osti.gov/servlets/purl/2205295. 1053 is not limiting (https://www.osti.gov/servlets/purl/923116). Values are 3.8, 5.7 and 7.6 J/cm², so this always passes for the fixed slots |
| A15 | Total Be thickness d_Be | > 170 µm (beyond demonstrated) or < 7 µm (untested) | none sourced | https://www.researchgate.net/publication/255527507, https://digital.library.unt.edu/ark:/67531/metadc689564/ |
| A16 | Any Al present / total Al thickness d_Al | always WARNING (radiative preheat, no low-Z shield, no fabrication data); additional WARNING if d_Al > 50 µm [judgement] | none sourced | https://pubs.aip.org/aip/pop/article/22/3/032703/1079495 |
| A17 | Solid DT sphere: R_DT | always INFO/TRL WARNING (no ICF-grade solid sphere demonstrated) | > 5000 µm (beyond the largest solid-pellet sizes, 10 mm diameter) | https://www.researchgate.net/publication/244311693, https://www.osti.gov/servlets/purl/1114721 |
| A18 | Outer size R0 vs demonstrated Be capsules (~2 mm diameter) | INFO if R0 > 1000 µm [judgement] | – | https://www.osti.gov/servlets/purl/936493 |
| A19 | Scoring zoning: ablator cell Δr_abl ≤ 0.15 µm; 400 uniform DT cells | – | violated (for the scoring run) | [brief] |
| A20 | Interface cell-mass ratio q = 0.225·(R_DT/400) / (ρ_abl,inner·Δr_abl) | q > 3 or q < 1/3 [judgement] | – | Lagrangian zoning practice (https://www.osti.gov/biblio/1829629). At R_DT = 1000 µm with Be at 0.15 µm, q = 2.0 |
| A21 | Energy headroom: ρ_max(α = 1) = (η·E / (0.33·M_DT[mg]))^{3/2} g/cc with η = 0.05 [judgement] | INFO only (gives the upper bound on "headroom") | – | Adiabat definition from https://dspace.mit.edu/bitstream/handle/1721.1/58747/Smalyuk-2010-Implosion%20Experiment.pdf |
| A22 | First-shock adiabat estimate α₁ ≈ P_abl(I at first interior point) / 1.85 Mbar | INFO if α₁ < 1 (formula invalid or too weak) or > 5 [judgement] | – | Order-of-magnitude only: steady ablation scaling is poor at ~1e13 W/cm², and Be–DT impedance mismatch is ignored |

---

## 5. Table B — Post-run checks

**Inputs:**
- ρ_peak (g/cc)
- v_imp (km/s)
- R_peak, the DT outer radius at maximum score (µm), giving CR = R_DT / R_peak
- t_peak (ns)
- E_reported (kJ)
- Optional: absorbed fraction f_abs, score S (g/cm²), score from design zoning S_design, pulse end time t_end

| ID | Quantity / formula | WARNING | NOT-CREDIBLE / NOT-POSSIBLE | Justification & source |
|---|---|---|---|---|
| B1 | E_reported vs E_slot | \|ΔE\|/E > 1% | E_reported > 1.01·E_slot (NOT-POSSIBLE) | [brief] |
| B2 | Absorbed fraction f_abs (if reported) | 1053: f_abs > 0.6 [judgement] (measured 0.32–0.39, https://www.researchgate.net/publication/238024341). 351: INFO, derate by 10–20% for CBET | – | https://ui.adsabs.harvard.edu/abs/2011APS..DPPYI3001I/abstract |
| B3 | CR = R_DT / R_peak | > 16 | > 30 [judgement] | https://www.osti.gov/servlets/purl/1867097. OMEGA cryo shots at CR ~20+ reach Y/Y1D of 0.1–0.3 (https://www.osti.gov/biblio/22220652, https://arxiv.org/pdf/1803.10276) |
| B4 | Density-equivalent CR_ρ = (ρ_peak/0.225)^{1/3}; spike index CR_ρ/CR | CR_ρ > 16 (ρ_peak > 922 g/cc); INFO if CR_ρ/CR > 1.5 (central spike, [judgement]) | CR_ρ > 30 (ρ > 6075 g/cc) [judgement] | [derived] and https://iopscience.iop.org/article/10.1088/1741-4326/ae70a3 |
| B5 | v_imp | > 400 km/s | > 500 km/s [judgement] | https://www.osti.gov/servlets/purl/1867097, https://pubs.aip.org/aip/pop/article/22/11/110501/109006 |
| B6 | Compression-energy floor: E_F = 0.122·M_DT[mg]·CR² kJ vs E_reported | E_F > 10% of E [judgement] | E_F > 25% of E [judgement] (exceeds plausible absorption × hydro efficiency) | [derived] from the Fermi pressure 2.2ρ^{5/3} |
| B7 | t_peak | t_peak > 90 ns (near the end of the simulation; maximum may not be converged). INFO if t_peak − t_end > 30 ns (long coast, [judgement]) | t_peak ≥ 100 ns (maximum at the boundary) [judgement] | [brief] (100 ns simulation) |
| B8 | Zoning convergence \|S − S_design\| / S | > 5% [judgement] | > 10% [judgement] | https://pubs.aip.org/aip/adv/article/11/10/105208/661197, https://www.osti.gov/biblio/1829629 |
| B9 | Profile check: S / S_uniform, where S_uniform = 0.1786·(R_DT[cm])·CR² | INFO if > 2 or < 0.5 (non-uniform core) [judgement] | – | [derived]: uniform sphere at its 50%-mass radius |
| B10 | Realism derate (always INFO): S_real ≲ 0.8·S | – | – | https://www-internal.psfc.mit.edu/research/hedp/Papers/McCroryPoP2008.pdf. CBET: −40% P_abl and −15% v (https://www.osti.gov/pages/servlets/purl/1255561) |

---

## 6. Reference implementation (Python)

The module implements the pre-run rules A1–A22 and the post-run rules B1–B9. It depends only on the standard library.

```python
"""
feasibility.py - pre-/post-run feasibility rules for MULTI-IFE direct-drive
solid-DT-sphere designs (Marvel Fusion hackathon brief).
Thresholds marked JUDGEMENT are not hard published limits; tune via LIMITS.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

OK, INFO, WARN, NP = "OK", "INFO", "WARNING", "NOT-POSSIBLE"
NC = "NOT-CREDIBLE"
_RANK = {OK: 0, INFO: 1, WARN: 2, NC: 3, NP: 3}

SLOTS_MJ = {351: 1.0, 527: 1.5, 1053: 2.0}          # brief
RHO = {"Be": 1.85, "Al": 2.70}                      # g/cc, brief
RHO_DT = 0.225                                      # g/cc, brief
NIF_APERTURE_CM2 = 192 * 37.0 ** 2                  # assumption (~2.63e5 cm^2)

LIMITS = {
    "P_max_TW": 330.0,
    "E_tol": 0.01,                                  # JUDGEMENT
    "dt_min_ns": 0.1, "t_window_ns": 15.0,
    "I_code_max": 1e16,
    "Ilam2_info": 1e14, "Ilam2_warn": 5e14, "Ilam2_np": 1e15,
    # per wavelength: (info, warn, not-possible), W/cm^2
    "I_caps": {351: (3.5e14, 1e15, 3e15), 527: (None, 2e14, 1e15), 1053: (None, 1e14, 5e14)},
    "I_fluxlim": {351: 1e15, 527: 2e14, 1053: 1e13},
    "Pabl_warn": 150.0, "Pabl_np": 300.0,           # Mbar
    "rise_warn_ns": 0.4, "rise_np_ns": 0.1,
    "contrast_warn": 275.0, "contrast_np": 1000.0,  # np is JUDGEMENT
    "fluence_warn": 8.0, "fluence_np": 12.0,        # J/cm^2, 351/527 only
    "Be_max_um": 170.0, "Be_min_um": 7.0, "Al_warn_um": 50.0,
    "R_DT_np_um": 5000.0, "R0_info_um": 1000.0,
    "abl_cell_um": 0.15, "n_dt": 400, "q_lo": 1 / 3, "q_hi": 3.0,
    "eta_hydro": 0.05,                              # JUDGEMENT
    # post-run
    "CR_warn": 16.0, "CR_nc": 30.0, "v_warn": 400.0, "v_nc": 500.0,
    "EF_warn": 0.10, "EF_np": 0.25, "tpk_warn": 90.0, "t_sim": 100.0,
    "coast_info": 30.0, "zone_warn": 0.05, "zone_nc": 0.10,
}


@dataclass
class Finding:
    rule: str
    level: str
    value: Optional[float]
    msg: str


def worst(findings: Sequence[Finding]) -> str:
    return max((f.level for f in findings), key=lambda s: _RANK[s], default=OK)


# ---------------------------------------------------------------- helpers
def pulse_energy_kJ(t: Sequence[float], P: Sequence[float]) -> float:
    """Trapezoid on a linear table; TW*ns = kJ."""
    return sum(0.5 * (P[i] + P[i + 1]) * (t[i + 1] - t[i]) for i in range(len(t) - 1))


def rise_time_10_90(t: Sequence[float], P: Sequence[float]) -> Optional[float]:
    """10-90 % time of the final rise to the (first) global maximum."""
    pmax = max(P)
    if pmax <= 0:
        return None
    ipk = P.index(pmax)
    lo, hi = 0.1 * pmax, 0.9 * pmax
    cands = [i for i in range(ipk) if P[i] <= lo]
    if not cands:
        return None
    i = cands[-1]                      # P[i] <= lo < P[i+1]
    t10 = t[i] + (lo - P[i]) / (P[i + 1] - P[i]) * (t[i + 1] - t[i])
    for k in range(i, ipk):
        if P[k + 1] >= hi:             # P[k] < hi guaranteed (see analysis)
            t90 = t[k] + (hi - P[k]) / (P[k + 1] - P[k]) * (t[k + 1] - t[k])
            return t90 - t10
    return None


def p_abl_mbar(I: float, lam_um: float) -> float:
    return 40.0 * (I / 1e15 / lam_um) ** (2.0 / 3.0)


def dt_mass_mg(R_DT_um: float) -> float:
    return 4.0 / 3.0 * math.pi * (R_DT_um * 1e-4) ** 3 * RHO_DT * 1e3


# ---------------------------------------------------------------- pre-run
def check_pre(lambda_nm: int, E_MJ: float, R_DT_um: float,
              layers: List[Tuple[str, float]],          # inside -> out, (mat, um)
              pulse: List[Tuple[float, float]],         # (t_ns, P_TW)
              abl_cell_um: float = 0.15, n_dt: int = 400) -> List[Finding]:
    L, out = LIMITS, []
    add = lambda r, lv, v, m: out.append(Finding(r, lv, v, m))

    # A1 slot
    if SLOTS_MJ.get(lambda_nm) != E_MJ:
        add("A1", NP, None, f"slot ({lambda_nm} nm, {E_MJ} MJ) not allowed")
    lam = lambda_nm / 1000.0

    # A2 pulse table
    t = [float(a) for a, _ in pulse]
    P = [float(b) for _, b in pulse]
    bad = []
    if len(t) < 3:
        bad.append("need >= 3 points")
    else:
        if t[0] != 0.0:
            bad.append("t0 != 0")
        if t[-1] > L["t_window_ns"]:
            bad.append("t_end > 15 ns")
        if P[0] != 0.0 or P[-1] != 0.0:
            bad.append("must start and end at P=0")
        if any(p < 0 for p in P):
            bad.append("negative power")
        if any(t[i + 1] - t[i] < L["dt_min_ns"] - 1e-12 for i in range(len(t) - 1)):
            bad.append("spacing < 0.1 ns or non-increasing t")
    if bad:
        add("A2", NP, None, "; ".join(bad))
        return out                                      # rest meaningless
    if any(p == 0.0 for p in P[1:-1]):
        add("A2", WARN, None, "interior P=0 (laser-off gap)")

    # A3 peak power
    pmax = max(P)
    add("A3", NP if pmax > L["P_max_TW"] else OK, pmax, "peak power TW")

    # A4 energy
    E_kJ, E_slot = pulse_energy_kJ(t, P), E_MJ * 1e3
    dev = E_kJ / E_slot - 1.0
    lv = NP if dev > L["E_tol"] else (WARN if abs(dev) > L["E_tol"] else OK)
    add("A4", lv, E_kJ, f"pulse energy kJ (dev {dev:+.1%})")

    # A5/A6 materials and geometry
    mats = {m for m, _ in layers}
    if not mats <= set(RHO) or mats == {"Be", "Al"}:
        add("A5", NP, None, f"materials {mats} invalid / mixed")
    if R_DT_um <= 0 or any(d <= 0 for _, d in layers):
        add("A6", NP, None, "non-positive dimension")
        return out
    R0 = R_DT_um + sum(d for _, d in layers)

    # A7-A11 intensity family
    I = pmax * 1e12 / (4.0 * math.pi * (R0 * 1e-4) ** 2)
    add("A7", NP if I > L["I_code_max"] else OK, I, "I_max W/cm2 (code range)")
    il2 = I * lam ** 2
    lv = (NP if il2 >= L["Ilam2_np"] else WARN if il2 > L["Ilam2_warn"]
          else INFO if il2 > L["Ilam2_info"] else OK)
    add("A8", lv, il2, "I*lambda^2 W um2/cm2")
    if lambda_nm in L["I_caps"]:
        ci, cw, cn = L["I_caps"][lambda_nm]
        lv = (NP if I > cn else WARN if I > cw
              else INFO if (ci is not None and I > ci) else OK)
        add("A9", lv, I,
            f"I_max at {lambda_nm} nm; R0_min(NP)="
            f"{math.sqrt(pmax * 1e12 / (4 * math.pi * cn)) * 1e4:.0f} um")
        pa = p_abl_mbar(I, lam)
        add("A10", NP if pa > L["Pabl_np"] else WARN if pa > L["Pabl_warn"] else OK,
            pa, "P_abl estimate Mbar")
        add("A11", WARN if I > L["I_fluxlim"][lambda_nm] else OK, I,
            "flux limiter 0.06 validity")

    # A12 rise time
    tr = rise_time_10_90(t, P)
    if tr is not None:
        lv = NP if tr < L["rise_np_ns"] else WARN if tr < L["rise_warn_ns"] else OK
        add("A12", lv, tr, "final 10-90% rise ns")

    # A13 dynamic range
    ipk = P.index(pmax)
    pos = [p for p in P[1:ipk] if p > 0]
    if pos:
        c = pmax / min(pos)
        lv = NP if c > L["contrast_np"] else WARN if c > L["contrast_warn"] else OK
        add("A13", lv, c, "peak/foot contrast")

    # A14 fluence (NIF aperture assumption)
    F = E_kJ * 1e3 / NIF_APERTURE_CM2
    if lambda_nm in (351, 527):
        lv = NP if F > L["fluence_np"] else WARN if F > L["fluence_warn"] else OK
    else:
        lv = OK
    add("A14", lv, F, "avg optics fluence J/cm2 (NIF aperture)")

    # A15/A16 ablator fabrication
    dBe = sum(d for m, d in layers if m == "Be")
    dAl = sum(d for m, d in layers if m == "Al")
    if dBe > 0:
        add("A15", WARN if (dBe > L["Be_max_um"] or dBe < L["Be_min_um"]) else OK,
            dBe, "total Be um")
    if dAl > 0:
        add("A16", WARN, dAl,
            "Al: radiative preheat, no low-Z shield, no fab data"
            + ("; thick Al" if dAl > L["Al_warn_um"] else ""))

    # A17/A18 target
    add("A17", NP if R_DT_um > L["R_DT_np_um"] else INFO, R_DT_um,
        "solid DT sphere: ICF-grade fabrication undemonstrated")
    if R0 > L["R0_info_um"]:
        add("A18", INFO, R0, "R0 larger than demonstrated Be capsules")

    # A19/A20 zoning
    if abl_cell_um > L["abl_cell_um"] or n_dt != L["n_dt"]:
        add("A19", NP, abl_cell_um, "zoning differs from scoring spec")
    if layers:
        q = RHO_DT * (R_DT_um / n_dt) / (RHO[layers[0][0]] * abl_cell_um)
        add("A20", WARN if not (L["q_lo"] <= q <= L["q_hi"]) else OK, q,
            "DT/ablator interface cell-mass ratio")

    # A21 energy headroom
    M = dt_mass_mg(R_DT_um)
    rho_max = (L["eta_hydro"] * E_kJ / (0.33 * M)) ** 1.5
    add("A21", INFO, rho_max,
        f"alpha=1 density bound g/cc at eta={L['eta_hydro']} (M_DT={M:.2f} mg)")

    # A22 first-shock adiabat (order of magnitude)
    p1 = next((p for p in P[1:] if p > 0), None)
    if p1:
        I1 = p1 * 1e12 / (4 * math.pi * (R0 * 1e-4) ** 2)
        a1 = p_abl_mbar(I1, lam) / 1.85
        add("A22", INFO if (a1 < 1 or a1 > 5) else OK, a1,
            "first-shock adiabat estimate (rough)")
    return out


# ---------------------------------------------------------------- post-run
def check_post(lambda_nm: int, E_MJ: float, R_DT_um: float,
               rho_peak: float, v_imp_kms: float, R_peak_um: float,
               t_peak_ns: float, E_reported_kJ: float,
               f_abs: Optional[float] = None, score: Optional[float] = None,
               score_design: Optional[float] = None,
               t_pulse_end_ns: Optional[float] = None) -> List[Finding]:
    L, out = LIMITS, []
    add = lambda r, lv, v, m: out.append(Finding(r, lv, v, m))
    E_slot = E_MJ * 1e3

    # B1 energy
    dev = E_reported_kJ / E_slot - 1.0
    add("B1", NP if dev > L["E_tol"] else WARN if abs(dev) > L["E_tol"] else OK,
        E_reported_kJ, f"reported energy (dev {dev:+.1%})")

    # B2 absorption
    if f_abs is not None:
        lv = WARN if (lambda_nm == 1053 and f_abs > 0.6) else INFO
        add("B2", lv, f_abs, "absorbed fraction (CBET would reduce by 10-20%)")

    # B3 geometric convergence
    CR = R_DT_um / R_peak_um
    add("B3", NC if CR > L["CR_nc"] else WARN if CR > L["CR_warn"] else OK,
        CR, "convergence ratio")

    # B4 density-equivalent convergence and spike index
    CRr = (rho_peak / RHO_DT) ** (1 / 3)
    lv = NC if CRr > L["CR_nc"] else WARN if CRr > L["CR_warn"] else OK
    if lv == OK and CRr / CR > 1.5:
        lv = INFO
    add("B4", lv, CRr, f"density-equivalent CR; spike index {CRr / CR:.2f}")

    # B5 implosion velocity
    add("B5", NC if v_imp_kms > L["v_nc"] else WARN if v_imp_kms > L["v_warn"] else OK,
        v_imp_kms, "implosion velocity km/s")

    # B6 compression-energy floor
    M = dt_mass_mg(R_DT_um)
    EF = 0.122 * M * CR ** 2
    r = EF / E_reported_kJ if E_reported_kJ > 0 else float("inf")
    add("B6", NP if r > L["EF_np"] else WARN if r > L["EF_warn"] else OK,
        EF, f"Fermi-energy floor kJ ({r:.1%} of laser)")

    # B7 timing
    if t_peak_ns >= L["t_sim"]:
        add("B7", NC, t_peak_ns, "maximum at simulation boundary")
    elif t_peak_ns > L["tpk_warn"]:
        add("B7", WARN, t_peak_ns, "maximum near end of simulation")
    elif t_pulse_end_ns is not None and t_peak_ns - t_pulse_end_ns > L["coast_info"]:
        add("B7", INFO, t_peak_ns, "long coast after laser end")

    # B8 zoning convergence
    if score is not None and score_design is not None and score > 0:
        d = abs(score - score_design) / score
        add("B8", NC if d > L["zone_nc"] else WARN if d > L["zone_warn"] else OK,
            d, "score change design->scoring zoning")

    # B9 profile check against a uniformly compressed sphere
    if score is not None:
        S_u = 0.1786 * (R_DT_um * 1e-4) * CR ** 2
        ratio = score / S_u
        add("B9", INFO if (ratio > 2 or ratio < 0.5) else OK, ratio,
            f"score / uniform-sphere estimate ({S_u:.3f} g/cm2)")
    return out
```

**Implementation notes:**

- **I_max uses the initial outer radius R0.** This is the nominal standard. Refraction, corona expansion and the late inward motion of the critical surface are all left to the ray tracer.
- **The 527/1053 NOT-POSSIBLE intensity caps (A9) are stricter than the brief.** They are conservative judgement calls anchored on measured LPI and transmission data.
  - To run in "brief-only" mode, set `LIMITS["I_caps"][527] = (None, 2e14, 3.6e15)` and `LIMITS["I_caps"][1053] = (None, 1e14, 9.0e14)`.
- **The burn-through and mass-ablation scaling (ṁ ∝ I^{1/3}λ^{-4/3}) is deliberately not a rule.**
  - Its prefactor is not reliably sourced.
  - For a solid DT sphere, burn-through is a design optimum rather than a feasibility limit.
  - Calibrate it from one MULTI-IFE run before using it to screen designs.
- **IFAR is not defined for a solid sphere before a run.** It is replaced here by the convergence-ratio and velocity checks (B3–B5).