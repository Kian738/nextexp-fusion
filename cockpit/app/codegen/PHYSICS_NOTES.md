I'll run parallel searches on the main topic areas.# Research notes: what is physically feasible for a laser-direct-drive solid cryogenic DT sphere (MULTI-IFE m150304)

Lines marked **[derived]** are my own arithmetic from the brief's inputs, not a sourced figure. Lines marked **[judgement]** have no hard published threshold behind them. Everything else is cited.

---

## 0. The code: MULTI-IFE (what it models and what it leaves out)

- **What it includes:** two-component hydrodynamics (ions and electrons), 3D laser ray tracing, thermal diffusion, multigroup radiation transport, DT burn and alpha-particle diffusion, discretized in spherical 1D Lagrangian coordinates. Source: https://data.mendeley.com/datasets/cnrvy8czt7/1
- **Intensity range:** the code is meant for laser-matter interaction at moderate intensities (<10^16 W cm^-2) (https://ui.adsabs.harvard.edu/abs/2016CoPhC.203..226R/abstract). **[derived]** It has no CBET, hot-electron, TPD/SRS or nonlocal-transport models. So above the LPI thresholds below, its coupling and compression are optimistic.
- **Being 1D:** the authors say it leaves aside important multi-dimensional effects such as hydrodynamic instabilities (https://attoworld.de/fileadmin/user_upload/tx_attoworld/publications/paper_ComputerPhysicsCommunications_Y2016_M02_D24_V203_Pageref226.pdf).

## 1. Flux limiter f = 0.06 (Spitzer-Härm), nonlocal transport

- **Standard practice:** direct-drive simulations have largely adopted a flux limiter of f = 0.06 for a large number of years. https://www.osti.gov/pages/servlets/purl/1662037
- **Where it fails:** The standard local thermal-transport model with a constant flux limiter of 0.06 disagrees with experimental measurements at a high intensity of ∼10^15 W/cm2 but agrees at lower intensities. https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.101.055002
- **ρR over-prediction:** with the nonlocal model included, the measured areal density is typically 80% of that predicted. https://www-internal.psfc.mit.edu/research/hedp/Papers/McCroryPoP2008.pdf
- **Wavelength dependence (key for 1053 nm):** nonlocal transport needs to be considered above ∼1×10^13, ∼2×10^14 and ∼1×10^15 W/cm2 for 1ω, 2ω and 3ω lasers, respectively. The same paper suggests that for a 1ω laser, f = 0.14 with Iin in the range of 10^13∼10^14W/cm2, and f = 0.20 with Iin in the range of 10^14∼10^15W/cm2. https://arxiv.org/pdf/2304.14851
  - **[derived]** f = 0.06 is a credible approximation only for 351 nm at ≲1e15 W/cm². At 527 nm above ~2e14, and at 1053 nm essentially always, it is outside its calibrated range.
- **Preheat:** The underprediction of preheat still remains a problem even with a flux limiter https://www.osti.gov/servlets/purl/1562403

## 2. Laser intensity on target versus radius and power

- **Definition:** the incident laser intensity, I0 = P/4πr^2 https://www.osti.gov/pages/servlets/purl/17427744
- **[derived] Values at P = 330 TW, using the outer radius R0 (R_DT plus ablator):**

  | R0 (µm) | I (W/cm²) | Iλ² at 351 nm | Iλ² at 527 nm | Iλ² at 1053 nm |
  |---|---|---|---|---|
  | 1000 | 2.6e15 | 3.2e14 | 7.3e14 | 2.9e15 |
  | 1300 | 1.55e15 | 1.9e14 | 4.3e14 | 1.7e15 |
  | 1500 | 1.17e15 | 1.4e14 | 3.2e14 | 1.3e15 |
  | 2000 | 6.6e14 | 0.8e14 | 1.8e14 | 7.3e14 |

  Units of Iλ² are W µm²/cm². The λ² values are 0.123, 0.278 and 1.109 µm².
- **[derived]** The beam's fwhm = 1.78 R0 is set from the *initial* radius, so the beam does not shrink as the target implodes. As the critical surface moves inward, more light refracts away. The ray tracer captures this, but it means late high-power light couples poorly.
- **Beam-to-target ratio:** OMEGA experiments have demonstrated the reduction of CBET in implosions with a smaller ratio of the beam-to-target diameters. Simulations predict the optimum range of this ratio to be 0.7 to 0.8. https://ui.adsabs.harvard.edu/abs/2011APS..DPPYI3001I/abstract
  - Going lower costs uniformity: When reducing the ratio of laser-spot size to a target radius below 0.8, the rms amplitudes of the nonuniformities imposed by the smaller laser spots are measured at a convergence ratio of 2.5 to exceed 8 μm https://www.researchgate.net/publication/372169334
  - **[derived]** The brief's fwhm/(2R0) = 0.89 is near this window. Spot size is fixed by the brief, so this is not a design variable.

## 3. Laser-plasma instabilities (TPD, SRS, SBS, CBET) and hot electrons

**How instabilities scale with wavelength**
- Theoretical scalings suggest that laser-plasma instabilities scale with Iλ^2 https://www.osti.gov/servlets/purl/941389
- as for all the laser-plasma parametric instabilities, is proportionnl to Iλ^2 (SBS growth). LLNL found that hot electrons and low absorption are problems for one micron irradiation at intensities above about 5x10^14 W/cm^2 https://www.osti.gov/servlets/purl/5222645

**TPD thresholds**
- Absolute single-beam thresholds: SRS (I^SRS,thr = 2377/L^4/3 n,µm) and TPD (I^TPD,thr = 233 T e,keV/L n,µm), with I in units of 1e14 W/cm² (351 nm). https://link.aps.org/accepted/10.1103/PhysRevLett.120.055001
- An alternative general form: The threshold parameter η≡I14λμmLμm/TkeV/70.9 defined in Ref. 5 for β≫1 is widely used in the current ICF experiments, with η>1 meaning that the TPD threshold is exceeded. https://pubs.aip.org/aip/pop/article/22/5/052704/110767
  - **[derived]** η is proportional to λ. At equal I, L and T, 527 nm is 1.5× and 1053 nm is 3× closer to threshold than 351 nm.
- **[derived] Example:** T = 4 keV and L = 500 µm give a TPD threshold of about 1.9e14 W/cm² and an absolute SRS threshold of about 0.6e14. An ignition-scale corona is above both at any useful drive.
- **Measured hot-electron onset:** increasing the threshold laser intensity for hot-electron generation from ~3.5 × 10^14 W/cm^2 in plastic to ~6 × 10^14 W/cm^2 in silicon. https://www.osti.gov/servlets/purl/1617890
- **Practical ceiling:** TPD-driven preheat currently limits the peak laser intensity in direct-drive ICF implosions to ∼10^15 W/cm^2. https://www.osti.gov/pages/servlets/purl/1432355
- **At NIF scale SRS dominates:** scattered-light data on the NIF show that the near-quarter-critical LPI physics is dominated by stimulated Raman scattering (SRS) rather than by two-plasmon decay (TPD). https://link.aps.org/accepted/10.1103/PhysRevLett.120.055001

**Hot-electron fractions and tolerances**
- Measured fraction of laser energy converted to hot electrons is ∼0.7% to 2.9%.
- Typically tolerated: f hot ∼0.5% to 1% for T hot around 50 keV https://link.aps.org/accepted/10.1103/PhysRevLett.120.055001
- Stricter tolerance: adiabat and performance will be negatively affected if more than ~0.15% of the laser energy is coupled to the fuel as preheat https://www.osti.gov/servlets/purl/1617890
- Ignition failure: ignition can fail if 1% to 2% of the shell kinetic energy is deposited into the main fuel because of suprathermal electron preheat. https://www.osti.gov/servlets/purl/1227898
- Hot-electron energy and range: The effective temperature of electrons generated by these instabilities can be 40 keV–100 keV and can have sufficient range ∼(E_e)^1.2 https://pubs.aip.org/aip/mre/article/2/2/37/152262

**527 nm data**
- ELI L4n experiment: The measured onset intensities are 0.2 × 10 14 W cm - 2 for SBS and 1.4 × 10 14 W cm - 2 for SRS. At the maximum intensity, the total fraction of backscattered energy reaches 2.5% for SBS and 0.1% for SRS. https://ui.adsabs.harvard.edu/abs/2024PhPl...31b2107W/abstract
- Propagation through long plasmas: We observe good beam transmission at laser intensities at or below 2×10^14 W/cm2 and a strong reduction at intensities up to 10^15 W/cm2 due to the onset of parametric scattering instabilities. https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.94.085005

**1053 nm versus 351 nm, absorption and hot electrons**
- On Be-on-Al disks at 1e14 W/cm²: Absorptions of 32%–39% (1.06 μm) and 90% (0.35 μm) are largely due to inverse bremsstrahlung. The hard x-ray spectra indicate low hot-electron fractions of 10−2 (1.06 μm) and 10−4 (0.35 μm). https://www.researchgate.net/publication/238024341
- Spherical theory: substantial absorption (>0.5) is found up to moderate intensities, say below 10^15 W cm^-2 for 1.06 μm light. https://www.osti.gov/etdeweb/biblio/5343740

**CBET (not in MULTI-IFE)**
- The CBET reduces the laser absorption in a target corona by ~10% to 20% https://ui.adsabs.harvard.edu/abs/2011APS..DPPYI3001I/abstract
- Including CBET reduces ablation pressure by nearly 40% in OMEGA implosions and implosion velocity by nearly 15% https://www.osti.gov/pages/servlets/purl/1255561
- CBET becomes significant at I>5×10^14 W/cm2 https://www.researchgate.net/publication/234898115

## 4. Ablation pressure and the ~100 Mbar scale

- Required intensity: To achieve the required initial ablation pressures (Pabl ∼ 100 Mbar), peak laser on-target intensities are in the range of 10^15 W/cm^2 (simple steady-state analytic models give Pabl(Mbar)∼40(I15/λμm)2/3 https://www.sciencedirect.com/science/article/pii/S2468080X17300249
- Scaling with intensity: implosion velocity (v_imp ∼ I^1/3) or ablation pressure (P_abl ∼ I^2/3) (same source).
- Variant with material dependence: PDD(Mbar)=45×(A/Z)^1/3×(IL/λ)^2/3 https://www.nature.com/articles/s41467-026-69667-8
  - **[derived]** (A/Z)^1/3 ≈ 1.31 for Be and 1.28 for Al.
- **[derived] Pressure at 330 TW on R0 = 1 mm (I15 = 2.6):** about 150 Mbar at 351 nm, 117 Mbar at 527 nm and 74 Mbar at 1053 nm (absorbed basis, so an upper bound).
- Beyond 300 Mbar needs hot electrons: Peak ablation pressures exceeding 300 Mbar are inferred at absorbed laser intensities of ∼3 × 10^15 W/cm2. https://www.researchgate.net/publication/325304635
- About half of that comes from hot electrons: a shock pressure close to 300 Mbar near the ablation zone has been reached with an absorbed laser intensity up to 2 x 10(15) W:cm-2 and a laser wavelength of 351 nm. This value is two times higher than the one expected from collisional laser absorption only. https://theses.hal.science/tel-01242131/
  - **[derived]** A collisional-only 1D code cannot credibly be expected to produce ablation pressures above ~150–200 Mbar. Reaching that regime implies I ≳ 2e15, where LPI dominates.
- 2ω efficiency penalty: At high intensity (∼1600 TW/cm2), pure 2ω requires about 40% more target-incident energy than pure 3ω
- Ablation velocity drops with wavelength: for I = 1600 TW/cm2, Va increases from about 3.6 µm/ns for pure 2ω drive to about 5 µm/ns for pure 3ω drive. https://arxiv.org/pdf/2605.26701

## 5. Mass ablation rate and burn-through

- Experimental scaling: m˙(kg/s cm^2)≂55 [I a (W/cm^2)/10^14]^1/3λ L ^-4/3(μm) Z^3/8 https://www.researchgate.net/publication/224552185
  - **[judgement]** The snippet is truncated. Treat the Z^3/8 term, and the ~10× uncertainty in absolute magnitude, with caution. Use it only for a rough check of whether the ablator burns through.
- Scaling exponents: δm/δt ∼ I^1/3 and δp/p ∼ I^2/3 https://www.sciencedirect.com/science/article/pii/S2468080X17300249
- Typical ablated fraction in hydro-equivalent DD designs: During the foot duration, laser power is relatively low, with ablation ratios around 15%–20%. Later, the ablation velocity increased rapidly, and the ablation ratio reaches 25%–30%. https://iopscience.iop.org/article/10.1088/1741-4326/add74f

## 6. Be versus Al: radiative preheat and Z

- Be's ablation advantage: Beryllium (Be) offers a higher ablation pressure than the historically used plastic (CH) ablator https://www.researchgate.net/publication/299549614
- Why, in indirect drive: the low opacity and relatively high density of Be lead to higher rocket efficiencies https://researchgate.net/publication/326664868
- Mid-Z drawbacks: high-Z materials present higher radiation losses in the hot coronal plasma as well as more radiation preheat of the fuel. Also, Significant radiation preheat of the main fuel due to radiation from the coronal plasma results in the rapid decompression of the ablator and a lower peak density. https://pubs.aip.org/aip/pop/article/22/3/032703/1079495
- In that paper's designs, a plastic layer sits under the mid-Z ablator as a protective layer for the DT fuel from possible radiation preheat produced by the mid-Z ablator
  - **[derived]** In this brief the only low-Z option is Be, and Be and Al cannot be mixed. So an Al design has no low-Z shield layer.
- Mid-Z helps against LPI: collisional laser absorption and radiation preheat increase with atomic number (Z), while Si raises the hot-electron threshold (section 3). https://link.aps.org/accepted/10.1103/PhysRevLett.116.155002
- **[derived]** The brief's earlier sweeps found Be beats Al. That is consistent with the radiation-preheat penalty, especially since the 1D code gives Al no LPI credit.

## 7. Rayleigh-Taylor: IFAR, convergence ratio, implosion velocity

- **Growth rate:** Γ=α(kg)1/2 −βkVa, where α=0.9, β≈3–4 https://www.researchgate.net/publication/228600955
- **IFAR limit:** It has been found that if the IFAR exceeds a value of ∼30, the shell is in danger of breaking apart during the acceleration phase of the implosion. https://pubs.aip.org/aip/pop/article/22/11/110501/109006
- **Typical direct-drive designs:** targets implode with velocities at or near 4 × 10^7 cm/s with an average fuel adiabat of 2–3. (same source)
- **Conservative "1D-credible" envelope (Paddock et al.):** upper limit of 16 applied to convergence ratio, of 30 to IFAR, of 400 km s−1 to implosion velocity, and of 10^14 (W cm−2) µm2 for Iλ2 https://www.osti.gov/servlets/purl/1867097
  - Experimental basis: OMEGA shots with adiabat >3.5 showed much closer agreement with 1D simulations for convergence ratios below 17 (same source).
  - The authors also note previous work has suggested that an IFAR limit lower than 30 may be required https://www.osti.gov/pages/servlets/purl/1804412
- **How far real implosions fall short of 1D:** low-adiabat OMEGA cryo implosions yield less than 10% of the neutrons predicted in one-dimensional hydrodynamic simulations. https://www.osti.gov/biblio/22220652
  - The best shots reached about 0.3: The neutron yields are ∼4×10^13, at a yield degradation level Y/Y1D∼0.3. https://arxiv.org/pdf/1803.10276
- **Nonuniformity amplification:** δvimp/vimp∼(C−1)−1 https://www.sciencedirect.com/science/article/pii/S2468080X17300249
- **[derived] Solid sphere geometry:** there is no shell, so IFAR is not well defined before a run. For a uniformly compressed sphere, CR = (ρ/ρ0)^1/3:
  - ρ = 40 g/cc gives CR 5.6; 200 g/cc gives 9.6; ~900 g/cc gives CR 16.
  - So the brief's peak densities sit well inside the CR ≤ 16 envelope. "Headroom" up to a few hundred g/cc stays 1D-credible on the CR criterion.
- **Central density spike:** for solid-sphere Kidder compression, the high ρR is due to the extremely high density localized in a narrow area at the center https://iopscience.iop.org/article/10.1088/1741-4326/ae70a3
  - The score uses a volume average at ≥50% of the mass, which penalises that spike.

## 8. Kidder / isentropic compression of solid spheres

- Kidder's original result: a close approximation to compressions of this type may be accomplished by light-induced pellet ablation if the light absorbed by the pellet is properly programmed with time, and is spatially uniform over the pellet surface. Pellet compressions in excess of ten thousand-fold are computed. https://www.osti.gov/biblio/4327348
  - That relies on ideal absorbed power and perfect uniformity. **[judgement]** Steep Kidder ramps push peak intensity into the LPI regime.
- Adiabat definition: adiabat α = P(Mb)/[2.2(g/cc)^5/3], the ratio of the plasma pressure to the Fermi pressure of a fully degenerate electron gas https://dspace.mit.edu/bitstream/handle/1721.1/58747/Smalyuk-2010-Implosion%20Experiment.pdf
- **[derived] Energy check:** Fermi energy per mass is about 1.5·2.2ρ^(2/3) Mbar·cm³/g, which is ≈33 kJ/mg at 1000 g/cc and α = 1.
  - **[derived]** A 1 mg core (R_DT ≈ 1 mm, 0.94 mg) at 1000 g/cc needs ≳33 kJ in the fuel. With ~5–10% hydrodynamic efficiency (judgement), that is near the limit of 1 MJ.

## 9. Laser technology: power, pulse shaping, frequency conversion, damage

**Power and energy**
- NIF can deliver up to 2.2 MJ of total energy with a peak power of approximately 450 TW at the third harmonic (351 nm, commonly referred to as "3ω") of the fundamental 1.053 nm Nd:YLF frequency ("1ω"), and up to 500 TW of peak power for lower-total-energy pulses. https://nifuserguide.llnl.gov/home/4-laser-system/41-nif-laser-configuration
  - **[derived]** 330 TW and 1.0–2.0 MJ are within NIF-class capability.
- 2ω: In the NIF, the maximum energy of a 2ω laser is 1.5 times higher than that of 3ω laser https://www.researchgate.net/publication/241333907

**Rise time and contrast**
- Current configuration of the variable amplitude impulse generators supports an initial rise time of ~100 ps and a rise time of an internal section of the pulse of ~400 ps. https://www.osti.gov/pages/servlets/purl/1259761
- Pulse-shaping hardware must support waveforms from 0.1 ns to 30 ns in pulse duration, with contrast ratios of up to 275:1 https://www.sciencedirect.com/science/article/abs/pii/S0920379612004310
- >300:1 has been shown: the dynamic range for the July 5, 2012 shot was greater than 300:1 https://www.osti.gov/pages/servlets/purl/1259761
- **[derived]**
  - The table spacing of ≥0.1 ns matches a ~100 ps edge.
  - Internal ramps faster than ~0.4 ns (10→90%) are aggressive.
  - Peak-to-foot ratios above ~300 are beyond demonstrated shaping contrast. A foot at 1.1 TW or less under a 330 TW peak is the limit.

**Frequency conversion**
- The frequency converter achieves greater than 80% peak power conversion efficiency to the third harmonic at a 1ω drive irradiance of 3 GW/cm². https://www.academia.edu/26844370
- Energy efficiency is lower, with the conversion the energy efficiency was 75% and the peak efficiency was 80% https://www.osti.gov/servlets/purl/503421
- **[judgement]** Conversion efficiency falls at low 1ω irradiance, i.e. in the low-power foot.

**Optics damage**
- Growth threshold: To avoid growth, the fluence incident on optics exposed to nanosecond-3ω light would need to remain below approximately 4 J/cm2.
- NIF's 2.05 MJ shot required some local fluence maximums as high as ~12 J/cm2. https://www.osti.gov/servlets/purl/2205295
- Average operation: the mean fluence is around 8 J/cm2 at the final fused-silica optics. https://www.osti.gov/servlets/purl/1113431
- Pulse-length scaling: fluence is scaled from the system temporal pulse width to an equivalent 3-nsec wide pulse by τ½ https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6920765
- 1ω is not the problem: At this wavelength, the laser-induced damage threshold as a function of fluence (J/cm^2) is sufficiently high to enable operation of the NIF with minimal risk https://www.osti.gov/servlets/purl/923116
- **[judgement/derived]** Fluence cannot be computed without a beam aperture. With NIF's 192 beams of ~37 cm (≈2.6e5 cm²):
  - 1 MJ at 351 nm is ~3.8 J/cm² average, or ~2 J/cm² 3ns-equivalent for a ~10 ns pulse. Not binding.
  - 1.5 MJ at 2ω and 2 MJ at 1ω are also not binding.

## 10. Cryogenic DT and ablator fabrication

**DT ice**
- DT solidifies at 19.7 K with a vapor pressure of 140 torr, thus effectively eliminating the option of mechanical machining or polishing. https://www.osti.gov/servlets/purl/936493
- Ice-layer specification: The ignition specification for both direct and x-ray drive is ~1.0-μm rms in all modes. https://higherlogicdownload.s3.amazonaws.com/APS/.../CryogenicDTandDT2TargetsForInterialConfinementFusion.pdf
- Layers actually demonstrated are thin shells:
  - NIF: The 68 µm-thick ice layer is formed inside of a 2 mm target capsule at temperatures of approximately 18.3 Kelvin. https://www.osti.gov/servlets/purl/1114721
  - OMEGA: ~95–100 µm.
- **Solid DT pellets do exist, but for magnetic-fusion fuelling, not ICF:** Cryogenic solid pellets of all three hydrogen isotopes have been produced in a size range of 1- to 10-mm diameter https://www.researchgate.net/publication/244311693
  - **[judgement]** These are extruded cylinders with no ICF-grade sphericity or surface finish.
  - **[judgement]** An ICF-quality, β-layered *solid* DT sphere of R = 0.9–1.3 mm inside a Be shell has not been demonstrated. Treat it as a technology-readiness risk, not a physics no-go.
- **[derived] Fuel mass:** M = (4/3)πR³·0.225 gives 0.94 mg at R = 1000 µm and 2.07 mg at R = 1300 µm. The initial ρR = 0.225·R is 0.0225 g/cm² at 1 mm.

**Be coatings**
- Sputtered beryllium and copper-doped beryllium coatings as thick as 170 μm have been deposited on spherical substrates to produce hollow shells https://www.researchgate.net/publication/255527507
- Earlier work: Films ranging in thickness from 7 to ~120 µm have been deposited on spherical polymer mandrels, with surface finish of these films ranged from ~250 nm rms for 13-µm-thick films to a minimum of ~75 nm rms for an 80-µm-thick film. https://digital.library.unt.edu/ark:/67531/metadc689564/
- Reference design: a 2 mm diameter, 150 µm wall beryllium shell https://www.osti.gov/servlets/purl/936493
- **[derived] Be thickness rules:**
  - Up to ~170 µm on ~2 mm spheres is demonstrated.
  - Beyond that is unproven, and stress causes cracking or delamination: the deposited material develop with thickness is important so that we can minimize film cracking and delamination. https://www.osti.gov/servlets/purl/1022892
  - Below ~7 µm is untested as a free-standing ablator.

**Al:** I found no ICF capsule-fabrication data for Al. A 7 µm Al pusher layer appears in indirect-drive design studies (https://arxiv.org/pdf/1702.05587). **[judgement]** Al thickness limits are unknown, so treat thick Al (>~50 µm) as unproven.

## 11. Zoning credibility (Lagrangian)

- The ablation region is under-resolved by nature, since the critical density for 351 nm light (ρc = 9 × 10^21 cm^−3) is much less than that of the solid density material.
- Coarse zoning biases the result upward: Larger constant zoning causes an increase in ablation pressure via the previously described mechanism. https://pubs.aip.org/aip/adv/article/11/10/105208/661197
- These considerations place stringent requirements on the initial t = 0 zoning in the solid density shell for simulations aiming at resolving the ablation and laser absorption region. However, with sufficiently fine zoning in the t = 0 shell, agreement with Eulerian simulations and analytic scaling laws can be recovered. https://www.osti.gov/biblio/1829629
- Shocks are smeared numerically: The monotonicity constraints of a finite-difference scheme will smear a sharp shock over 3 or 4 zones https://iopscience.iop.org/article/10.1088/1749-4699/1/1/015005/pdf
- **[derived]** The scoring re-run uses ≤0.15 µm ablator cells and 400 uniform DT cells.
  - At R_DT = 1000 µm, a DT cell is 2.5 µm. A compressed core at CR ~6 then spans ~65 cells, which is adequate.
  - Designs whose score changes by more than ~5–10% between the design zoning and the scoring zoning should be flagged (judgement).

## 12. Hackathon-specific implications [derived/judgement]

1. **351 nm** can reach ~1.5–2.6e15 W/cm² at 330 TW for R0 = 1–1.3 mm, giving Iλ² ≈ 1.9–3.2e14. That is above the 1e14 1D-credible limit, below the brief's ~1e15 "aggressive" line, and well above the measured TPD/SRS hot-electron onset (3.5–6e14 W/cm²).
2. **527 nm** at the same power gives Iλ² of 4–7e14. Measured 2ω transmission degrades above 2e14 W/cm², and f = 0.06 is outside its calibrated range there.
3. **1053 nm** gives Iλ² ≥ 1e15 for any R0 ≤ ~2 mm at peak power. Absorption is 30–50%, hot-electron fractions are ~1%, and the flux limiter would need to be ~0.14–0.2. Treat high-power 1ω designs as at least "warning", and as "not possible" above ~1e15. The ~1e15 limit comes from the brief itself, not from data at these conditions.
4. **Pulse table rules:** ~0.1 ns edges, ≤~0.4 ns internal rise, peak/foot ≤~275–300.
5. **Fabrication:** Be ≤~170 µm demonstrated. A solid DT sphere of R ~1 mm is unproven, but nothing physically forbids it.
6. **After-run checks:**
   - CR = R_DT/R_peak ≤ 16 is credible; ≤ ~24 matches typical OMEGA cryo implosions, which underperform 1D. CR > 30 is a warning or worse.
   - v_imp ≤ 400 km/s.
   - Adiabat from P/(2.2ρ^5/3).
   - Energy sanity: the Fermi energy of the core must be ≪ ~10% of the delivered energy.
   - Expect real-world ρR ≲ 80% of the 1D value even with nonlocal transport.

These notes are ready to turn into the pre-run and post-run rule tables in the next step.