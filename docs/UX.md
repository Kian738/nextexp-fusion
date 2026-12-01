# Cockpit UX: what should wow a Marvel Fusion physicist (besides ρR)

Principle: **the optimiser finds designs and the AI makes them understandable and actionable.** The LLM never scores; MULTI does.

## 1. Ask → Plan → Approve → Run → Explain (the hero flow)
- The physicist types an idea, for example "thicker Al at 527, does a picket help?".
- The agent (`POST /api/agent`) turns it into a **plan card**: N controlled variations, a compute estimate, and what would confirm or refute the idea.
- The human clicks **Approve**; nothing spends compute unseen. The runs stream live (SSE).
- The answer comes back as a verdict plus a chart: "Picket +5.7% at 527 nm, −5% at 351 nm (raises the adiabat)."
- The demo moment: a question in plain language turns into a physics answer backed by real simulations within about a minute.

## 2. Trust panel per design ("survived 6/6")
- Badges:
  - re-run at scoring zoning
  - finer output step
  - ±1% radius robustness
  - energy ≤ budget, as reported by MULTI
  - peak ≤ 330 TW
  - physics checks: convergence ratio, late-stagnation rebound, single-dump spike
- A red badge opens the AI explanation (`/api/triage?llm=1`).
- Message: we know which numbers are 1D artefacts. Our winners have convergence ratios of 5–7, not 30+.

## 3. Explain the implosion, not just the number
- The r–t plot is styled as strata, one band per material, with the stagnation point and the ρR(t) curve over the laser pulse.
- "Ask the physicist" chat (`POST /api/chat`) is grounded in the run data: "Why is Al inside C better?" gets an answer from our runs, not from generic text.

## 4. Lab notebook / lineage
- Every run stores its parent, the hypothesis behind it and its verdict, so the history displays as a tree of ideas: what we tried, what died, what won.
- An AI-written **daily report** (markdown/PDF) covers what was tested, what was learned, and the next three hypotheses.

## 5. Engineering realism
- A **tolerance view**: ρR versus ±% error in layer thickness, radius and pulse timing, which together give the manufacturing window.
- A **wavelength/energy frontier**: ρR and ρR/MJ across 351/527/1053 nm and 1.0/1.5/2.0 MJ. This answers the efficiency question in one chart.
- **One-click export** of the ready `fort.12` deck plus a JSON description of the design, which reproduces bit-for-bit.

## 6. Simulator-agnostic (the company pitch)
- `runner.run(design) -> result` is the only coupling, so Marvel Fusion's in-house codes plug in the same way.
- The optimiser, trust checks, agent and notebook carry over unchanged.
- **Multi-fidelity:** fast 1D for search, expensive codes only for the top-k.

## Build order (today)
1. Plan card + Approve on the existing agent endpoint (backend: `dry_run` returns the plan without running).
2. Trust badges from the `submission/*.json` checks plus `physics_checks`.
3. The chat panel.
4. The frontier chart.
