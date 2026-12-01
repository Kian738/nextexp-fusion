# Pitch script (5 min, deck: `pitch/index.html`)

**Props:**
- a 100 kcal chocolate bar (420 kJ; 2½ bars = 1 MJ);
- one coarse grain of salt (about 1.5 mm, the size of the fuel ball).

Keep both in your pockets until their slide.

**Controls:** → or click to advance, ← to go back, `f` for full screen, `r` to replay an animation.

---

**1. "One megajoule."** Bars pop in.
- Hold up the chocolate bar. "420 kilojoules. Two and a half of these: one megajoule."

**2. "Now burn it in 15 nanoseconds. 330 TW."**
- "Light travels four and a half metres in that time." Point across the stage.
- Bars grow: "The world uses 3.4 TW on average. We fire a hundred times that."

**3. "A grain of salt."**
- Hold up the grain of salt between two fingers. Pause.
- "Frozen fusion fuel. All of that energy goes into this."

**4. "Squeeze too hard, and it pushes back."**
- "The challenge is to get the fuel as dense as possible: maximise ρR."
- "Push too hard and the fuel heats up and resists. Push too gently and you run out of time."
- "Pulse shape, radius and layers all have to be right at once."

**5. "5,000 tries."** The chart animates.
- "We didn't guess. An optimiser proposed designs, and the real MULTI-IFE code simulated every one."
- "It ran overnight on a gaming PC and a four-euro cloud server."
- "Each dot is one simulation. The lines are the best design so far."

**6. Streak camera.** This is the WOW moment. Let it play, and stay silent until it flashes.
- "This is our best design, imploding. Time runs left to right, radius bottom to top."
- "Watch it collapse… there." It flashes, and the counter stops at about 0.94.

**7. "Eight times denser than lead."** Bars: water, lead, our fuel.
- "A millimetre and a half of ice, squeezed into a ball a fifth of a millimetre across."
- "At 0.3, fusion starts heating itself. We reach three times that."

**8. "+45% in one night."** Bars grow.
- "Our first tries reached 0.65. The final design: 0.94, re-checked at full scoring fidelity."
- Point at the ticks: "Every rule of the brief, met. And it's robust: move the radius 1%, ρR moves 0.3%."

**9. "Nobody told it what to build."**
- "It put 22 µm of aluminium inside as a heat shield, and carbon outside as the ablator."
- "Then it tuned the pulse into the steepening ramp of Kidder's isentropic compression from the 1970s. Fifty-year-old physics, found by search."

**10. "Shorter light squeezes harder."**
- Read the three numbers: 351, 527 and 1053 nm.
- "Twice the energy in infrared still loses to UV. With the power capped, extra energy only stretches the slow part."
- "Caveat: the code has no laser–plasma instabilities, so the infrared result is optimistic."

**11. "The AI never sets a score."**
- "The language model plans and explains. The physics code decides. A human approves before any compute is spent."
- "It also flags suspicious results, such as spikes in a single time step."

**12. "Add a machine, get more tries."** Orange dots = our 7 workers; the grid fills in.
- "Any machine appends to the same log. Our €4 ARM server matched the gaming PC bit for bit."
- "Tomorrow it's a cluster. Next, the agent picks its own hypotheses, and humans review verdicts."

**13. "Ask it something."** Live demo, 60 seconds; switch to the cockpit.
- Ask: *"Does a high-Z inner layer help at 351 nm?"*
- Approve the plan. Runs stream in.
- Punchline: tungsten makes it worse in every position. Aluminium works.

**14. Close.**
- Put the chocolate bar and the grain of salt on the table.
- "Two and a half chocolate bars. One grain of salt. 0.94."
- "Thank you."

---

**Backup answers:**
- **Fidelity:** the final numbers are re-run at scoring fidelity (400 DT cells, 100 ns). Quick runs can overstate ρR by a few percent.
- **Rules:** energy is calibrated to within 0.5% of the budget, P ≤ 330 TW, the pulse stays inside 0–15 ns, and there is no CH or HDC. The C layer is 2.0 g/cc graphite.
- **Robustness:** ρR stays within 0.939–0.943 (±0.3%) when the DT radius is perturbed by ±1%.
- **Negative results:**
  - Three-layer stacks didn't help.
  - Be alone reached 0.85.
  - W was worse in every position.
- **Scaling:** workers on any machine append JSONL; the API merges them.
