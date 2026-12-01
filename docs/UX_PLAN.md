# Fusion Cockpit: UX plan (prioritised)

Principle: the optimiser and MULTI find designs; the UI makes the physics legible. ρR is the score and the hero.

## 1. First run and the demo flow
Goal: Ask → Plan → Approve → Run → Explain, in under two minutes.
1. **Empty state (first run):** the Design page opens with a valid default target (Be 60 µm, 900 µm DT, Kidder ramp) and a live preview already drawn. No blank screen. Leaderboard empty state says what to do next. *Implemented in part: default form and preview exist; empty-leaderboard copy exists.*
2. **Ask:** the hypothesis box is the entry point. *Exists (Ask the AI).*
3. **Plan and approve:** the agent proposes a design, shown as a plan card with the rule check. A human clicks Run to approve. Nothing spends compute unseen. *Exists as form + "Run simulation"; a plan card with variations is left.*
4. **Runs stream in:** stepper and 2 s polling. *Exists; a live SSE stream is left.*
5. **Explain:** the AI post-run analysis sits beside the ρR curve. *Exists.*

## 2. Information hierarchy
- **Hero:** ρR in g/cm², large and monospaced, with a 0 to 1.0 gauge, a 0.9 tick and a glow above 0.9. Count-up on change. *Implemented on the run page and the best cards.*
- **Second tier:** t_peak, R at peak, ρ_max, implosion velocity, laser energy against budget.
- **Third tier:** the animation, the plots, the AI panels.

## 3. Machine selector (PC or VPS)
- Default is a combined view (all machines, one leaderboard).
- A segmented control "All · PC · VPS" filters the leaderboard and run list. Each row shows its machine as a small tag.
- *Left: the data has no machine field yet. It needs a server field (not added: runner.py is out of scope for this pass).*

## 4. Colour semantics
- Wavelength is always shown as its chip: 351 nm violet, 527 nm green, 1053 nm deep red, each with a glyph whose cycle count shrinks with wavelength. *Implemented.*
- Elements have soft category colours (alkaline earth, nonmetal, post-transition, transition) and DT is teal. *Implemented as element tiles.*
- Orange is reserved for the laser, the stagnation flash and "best". Red and green are only for pass and fail. *Convention; the existing CSS mostly follows it.*
- Dark panels are used for the score, the preview and the animation. *Existing.*

## 5. Empty, loading and error states
- Empty: explicit copy for no runs, no frames, and "fix the errors in the preview first". *Partly exists.*
- Loading: spinner and stepper, with "waiting for CPU slot" shown. *Exists.*
- Error: toasts for rejected runs, and the per-run message list. *Exists; a retry button on connection errors is left.*
- Left: plotly is still loaded from a CDN in `index.html`. The no-network rule would need it vendored into `static/`.

## 6. Keyboard shortcuts (planned, not implemented)
- `r` run (when valid), `a` focus the hypothesis, `1`/`2`/`3` switch view, `space` play/pause the animation, `←/→` step frames, `p` jump to peak.

## 7. Micro-polish
- Tabular numerals everywhere; consistent 8 px spacing grid; hover lift on tiles and chips. *Implemented.*
- Reduced motion disables the count-up, the stagnation flash and CSS animation. *Implemented.*
- Full dark theme for light surfaces is left. The site is light with dark panels; a `prefers-color-scheme` pass is not done.

## Stagnation flash
The animation flashes and draws a ring from the frame of the reported ρR peak (t_peak). This only reads the existing peak time and frame data. No physics is computed. *Implemented; not verified against a real run (none stored locally).*
