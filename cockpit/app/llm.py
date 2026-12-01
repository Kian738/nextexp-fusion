"""Thin wrappers around the two LLM providers.

Claude Opus 5.5  (Anthropic): designer + rule/plausibility validator + result verifier
GPT-5.5          (OpenAI):    physics critic + result analyst

Every call is best-effort: on failure it returns {"error": "..."} and the
simulation pipeline carries on without the AI text.
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MODEL = "claude-opus-5-5"
OPENAI_MODEL = "gpt-5.5"


def _load_env():
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ[k.strip()] = v.strip().strip('"').strip("'")  # .env wins


_load_env()
_anthropic = None
_openai = None


def _claude_client():
    global _anthropic
    if _anthropic is None:
        import anthropic
        _anthropic = anthropic.Anthropic()
    return _anthropic


def _openai_client():
    global _openai
    if _openai is None:
        import openai
        _openai = openai.OpenAI()
    return _openai


def claude(system: str, user: str, max_tokens: int = 6000) -> str:
    msg = _claude_client().messages.create(
        model=CLAUDE_MODEL, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def gpt(system: str, user: str, max_tokens: int = 3000) -> str:
    resp = _openai_client().responses.create(
        model=OPENAI_MODEL, instructions=system, input=user,
        max_output_tokens=max_tokens)
    return resp.output_text


def parse_json(text: str) -> dict:
    """Extract the first JSON object from a model reply."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in reply")
    return json.loads(m.group(0))


def safe(fn, *a, as_json=False, **kw) -> dict:
    try:
        txt = fn(*a, **kw)
        if as_json:
            out = parse_json(txt)
            out["model"] = CLAUDE_MODEL if fn is claude else OPENAI_MODEL
            return out
        return {"text": txt.strip(), "model": CLAUDE_MODEL if fn is claude else OPENAI_MODEL}
    except Exception as e:  # noqa: BLE001 - AI is advisory, never fatal
        return {"error": f"{type(e).__name__}: {e}"[:400],
                "model": CLAUDE_MODEL if fn is claude else OPENAI_MODEL}


def both(claude_call: tuple, gpt_call: tuple) -> tuple[dict, dict]:
    """Run one Claude and one GPT call in parallel. Each tuple: (args, kwargs)."""
    with ThreadPoolExecutor(2) as ex:
        fc = ex.submit(safe, claude, *claude_call[0], **claude_call[1])
        fg = ex.submit(safe, gpt, *gpt_call[0], **gpt_call[1])
        return fc.result(), fg.result()


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------
BRIEF = """Marvel Fusion hackathon brief (MULTI-IFE m150304, 1D spherical rad-hydro):
- Goal: maximise volume-averaged rhoR = 3 M(R) / (4 pi R^2) of the DT core, where the
  sphere of radius R must hold >= 50% of DT mass; max over R and time is scored.
- Three designs: 351 nm @ 1.0 MJ, 527 nm @ 1.5 MJ, 1053 nm @ 2.0 MJ delivered energy.
- Peak power <= 330 TW at any time. Pulse window 0-15 ns, table starts and ends at
  P=0, point spacing >= 0.1 ns, linear interpolation. Simulation to 100 ns.
- Target: solid cryogenic DT sphere (0.225 g/cc) + any number of ablator layers.
  Available ablators: Be (1.85 g/cc, 30-group tables) and Al (2.70 g/cc, 20-group
  tables); Be and Al cannot be mixed in one design. No CH, no HDC/carbon.
- Fixed physics: igeo=3, Spitzer-Haerm flf=0.06, model=0, zmin=0.1, multigroup
  diffusion, 3D ray tracing 100 rays super-Gaussian 8, fwhm=1.78 R0, rmax=3.55 R0.
- Scoring re-run: 400 uniform DT cells, ablator cells <= 0.15 um.
- Designs must be physically sensible (e.g. laser-plasma instabilities limit
  I*lambda^2; ~1e15 W um^2/cm^2 is already aggressive).
Known from earlier sweeps: Be beats Al; best R_DT ~ 900-1300 um; steep Kidder ramps
(exponent ~1.6) work well; peak densities are only ~40 g/cc so there is headroom."""

DESIGN_SCHEMA = """Reply with ONLY a JSON object:
{"name": str, "wavelength_nm": 351|527|1053, "r_dt_um": number,
 "layers": [{"material": "Be"|"Al", "thickness_um": number}],   // inner -> outer
 "pulse": {"mode": "kidder", "t_end": 6-15, "tau_frac": 1.0-1.3, "expo": 0.5-2.5,
           "p_foot": number>0, "picket_p": number>=0, "picket_t": ns, "picket_w": ns}
        OR {"mode": "foot_ramp", "t_foot": ns, "p_foot_frac": 0-1, "t_ramp": ns,
            "t_flat": ns, "picket_p_frac": 0-1, "picket_w": ns},
 "rationale": "2-4 sentences of physics reasoning"}
The pulse energy is auto-scaled to the budget and clipped at 330 TW."""


def ai_design(hypothesis: str, wavelength: int, context: str) -> dict:
    """Claude drafts a design from a plain-language idea; GPT critiques it."""
    d = safe(claude,
             "You are an expert ICF target designer working with MULTI-IFE. " + BRIEF,
             f"Physicist's idea / hypothesis:\n{hypothesis}\n\nWavelength: {wavelength} nm\n"
             f"Current leaderboard context:\n{context}\n\n{DESIGN_SCHEMA}",
             as_json=True, max_tokens=8000)
    if "error" in d:
        return {"design": None, "claude": d, "gpt": {}}
    critique = safe(gpt,
                    "You are a sceptical laser-fusion physicist reviewing a colleague's "
                    "1D direct-drive design. " + BRIEF,
                    f"Hypothesis: {hypothesis}\nProposed design JSON:\n{json.dumps(d)}\n\n"
                    "In <=120 words: will it improve volume-averaged rhoR? Name the biggest "
                    "physics risk and one concrete parameter change.", max_tokens=4000)
    return {"design": d, "claude": {"model": d.get("model")}, "gpt": critique}


def ai_validate(summary: dict) -> tuple[dict, dict]:
    """Pre-run review by both models (advisory; hard rule check is deterministic)."""
    ask = ("Review this MULTI-IFE design before it is run. Reply with ONLY JSON: "
           '{"verdict": "ok"|"warn"|"reject", "notes": ["short bullet", ...]} '
           "(max 4 notes). Judge brief compliance and physical plausibility.\n\n"
           + json.dumps(summary))
    sysmsg = "You validate laser-fusion simulation inputs. " + BRIEF
    return both(((sysmsg, ask), {"as_json": True, "max_tokens": 6000}),
                ((sysmsg, ask), {"as_json": True, "max_tokens": 4000}))


def ai_analyse(summary: dict) -> tuple[dict, dict]:
    """Post-run: Claude verifies the numbers, GPT writes the physics analysis."""
    verify = ("Verify this finished MULTI-IFE run. Check consistency: delivered laser "
              "energy vs budget, score definition (mass fraction >= 0.5), plausibility of "
              "peak density/time/radius, and whether the design would pass the jury. Reply "
              'with ONLY JSON: {"valid": true|false, "checks": ["...", ...], '
              '"summary": "one sentence"}\n\n' + json.dumps(summary))
    analyse = ("Analyse this MULTI-IFE result for the physicist in <=170 words: what "
               "limited compression (shock timing, adiabat, implosion velocity, "
               "coupling), and 2-3 concrete next parameter changes to raise the "
               "volume-averaged rhoR. Use plain markdown bullets.\n\n" + json.dumps(summary))
    sysmsg = "You are a senior inertial-fusion physicist. " + BRIEF
    return both(((sysmsg, verify), {"as_json": True, "max_tokens": 6000}),
                ((sysmsg, analyse), {"max_tokens": 5000}))
