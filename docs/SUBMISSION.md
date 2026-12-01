# Submission: NextExp (Marvel Fusion challenge)

Decks are in `submission/<wl>_fort.12`, with the full design and checks in `submission/<wl>.json`. Every number below is from a MULTI-IFE (m150304) re-run at **scoring fidelity**: 400 DT cells, ablator cells ≤ 0.15 µm, output every 0.05 ns, and a full 100 ns run.

| λ | Energy | ρR (g/cm²) | Ablator (inner → outer) | R_DT | Peak power | ±1% radius robustness |
|---|---|---|---|---|---|---|
| 351 nm | 1.0 MJ (0.9995 reported) | **0.941** | Al 22.1 µm + C 69.7 µm | 738 µm | 329.6 TW | 0.939 – 0.943 |
| 527 nm | 1.5 MJ (1.4985 reported) | **0.813** | Al 59.2 µm + C 26.6 µm, picket pulse | 834 µm | 330 TW | 0.810 – 0.815 |
| 1053 nm | 2.0 MJ (1.9989 reported) | **0.554** | Al 61.4 µm + C 56.5 µm, picket pulse | 910 µm | 330 TW | 0.553 – 0.555 |

**Checks on every deck:**
- the design passes `rules.validate`;
- the run reaches 100 ns;
- the energy MULTI reports is within the budget (calibrated, ≤ 0.5%);
- peak power ≤ 330 TW;
- ρR is re-scored at ±1% DT radius.

## Materials
- **Al** (2.70 g/cc) and **C** (2.0 g/cc, graphite density). C is not HDC: HDC is 3.5 g/cc and banned. The EOS is the `tables/Carbon` entry 50001001 / 50001002. To confirm with the mentors: the table README labels that entry "DLC".
- **Be** and **W** were tested. Be alone peaks at 0.85 (quick run, 351 nm). W, inside or outside Be, makes ρR worse in every position tried (W inner gives 0.80–0.81; W outer gives 0.39–0.53). The opacity tables force Be and W (30 groups) to stay apart from Al and C (20 groups).
- **Three-layer stacks** (C+Al+C, Al+C+Al) did not beat Al+C.

## Efficiency answer: which wavelength gives the most ρR per MJ?
ρR in g/cm², each cell optimised separately (quick-run fidelity, `runs/efficiency.jsonl`):

| | 1.0 MJ | 1.5 MJ | 2.0 MJ |
|---|---|---|---|
| 351 nm | **0.93** | 0.86 | 0.79 |
| 527 nm | 0.77 | 0.75 | 0.71 |
| 1053 nm | 0.53 | 0.54 | 0.52 |

- **Shorter wavelength wins at every energy.** The critical density scales as n_c ∝ λ⁻², so 351 nm light deposits energy closer to the ablation front. The ablation pressure scales as P_abl ∝ (I/λ)^{2/3}.
- **More energy does not help here.** The 330 TW cap and the 15 ns window are both binding, so extra energy can only lengthen the foot, which preheats the fuel. ρR per MJ therefore falls with energy.
- **Caveat:** MULTI models inverse-bremsstrahlung absorption only. It has no hot electrons or laser–plasma instabilities (LPI), so 1053 nm looks better here than it would in reality. The frequency-conversion losses in the laser (about 75% efficient for 2ω, about 50% for 3ω) are not counted in the brief's budget.

## How we got here
1. Portfolio CMA-ES over recipes (Be, Al, C, Al+C, C+Al, three-layer stacks), with the pulse as foot + power-law ramp (5 parameters) plus an optional picket (3 parameters).
2. Refine, then **polish at scoring fidelity**. Quick-run scores can overstate ρR by a few percent, so the final ranking is done at scoring fidelity only.
3. Physics checks run on every candidate: convergence ratio, late stagnation, absorption bounds, single-dump ρR spikes. The LLM triages and explains; it never scores.
4. About 5.1k MULTI runs in total, on the PC (WSL, 5 workers) and the VPS (ARM, 2 workers). Logs are in `runs/campaigns/`.
