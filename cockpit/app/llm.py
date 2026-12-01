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
  tables); Be and Al cannot be mixed in one design. No CH, no HDC (diamond, ~3.5 g/cc).
  Carbon at graphite-like density (~2.0 g/cc, MULTI 'Carbon' table, EOS entry labelled DLC)
  is considered allowed by the team pending mentor confirmation; Be cannot be mixed with C.
- Fixed physics: igeo=3, Spitzer-Haerm flf=0.06, model=0, zmin=0.1, multigroup
  diffusion, 3D ray tracing 100 rays super-Gaussian 8, fwhm=1.78 R0, rmax=3.55 R0.
- Scoring re-run: 400 uniform DT cells, ablator cells <= 0.15 um.
- Designs must be physically sensible (e.g. laser-plasma instabilities limit
  I*lambda^2; ~1e15 W um^2/cm^2 is already aggressive).
Known from earlier sweeps: Be beats Al; best R_DT ~ 900-1300 um; steep Kidder ramps
(exponent ~1.6) work well; peak densities are only ~40 g/cc so there is headroom."""

DESIGN_SCHEMA = """Reply with ONLY a JSON object:
{"name": str, "wavelength_nm": 351|527|1053, "r_dt_um": number,
 "layers": [{"material": "Be"|"Al"|"C", "thickness_um": number}],   // inner -> outer
 "pulse": {"mode": "kidder", "t_end": 6-15, "tau_frac": 1.0-1.3, "expo": 0.5-2.5,
           "p_foot": number>0, "picket_p": number>=0, "picket_t": ns, "picket_w": ns}
        OR {"mode": "foot_ramp", "t_foot": ns, "p_foot_frac": 0-1, "t_ramp": ns,
            "t_flat": ns, "picket_p_frac": 0-1, "picket_w": ns},
 "rationale": "2-4 sentences of physics reasoning"}
The pulse energy is auto-scaled to the budget and clipped at 330 TW."""

COARSE_NOTE = "coarse estimate - confirm on scoring grid"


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


def _as_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("true", "yes", "1", "valid")
    return False


def _zoning_mode(summary: dict) -> str:
    z = summary.get("zoning") if isinstance(summary, dict) else None
    if isinstance(z, dict):
        return str(z.get("mode") or "coarse")
    return "coarse"


def _finalise_verification(c: dict, summary: dict) -> dict:
    """Normalise Claude's verification: boolean valid, coarse note, deterministic jury_ready."""
    if not isinstance(c, dict) or "error" in c:
        return c
    valid = _as_bool(c.get("valid"))
    c["valid"] = valid
    checks = c.get("checks")
    if not isinstance(checks, list):
        checks = [str(checks)] if checks else []
    checks = [str(x) for x in checks]
    zmode = _zoning_mode(summary)
    if zmode != "scoring" and not any("scoring grid" in x.lower() for x in checks):
        checks.append(COARSE_NOTE)
    c["checks"] = checks
    if not isinstance(c.get("summary"), str):
        c["summary"] = str(c.get("summary") or "")
    c["jury_ready"] = bool(valid and zmode == "scoring")
    return c


def ai_analyse(summary: dict) -> tuple[dict, dict]:
    """Post-run: Claude verifies the numbers, GPT writes the physics analysis."""
    verify = (
        "Verify this finished MULTI-IFE run.\n"
        "Set 'valid' = true if and only if ALL of the following hold:\n"
        "1. The design obeys every brief rule: delivered laser energy matches the wavelength "
        "budget (laser_MJ_reported within ~0.1%), peak power <= 330 TW, pulse inside the "
        "0-15 ns window starting and ending at 0, allowed ablator materials (Be, Al, or carbon "
        "at graphite-like ~2.0 g/cc density is ALLOWED; Be never mixed with Al or C; no CH, no "
        "HDC), and the fixed organiser settings.\n"
        "2. It passes the physics-feasibility screen: no finding marked [IMPOSSIBLE] in "
        "physics_feasibility_pre_run / physics_feasibility_post_run (warnings alone are not a "
        "reason for invalid).\n"
        "3. The run terminated normally (normal_end true, no errors) and reached stagnation: the "
        "rhoR peak time t_peak_ns lies clearly before the end of the simulation "
        "(zoning.texit_ns, or 100 ns if not given), i.e. the score is a real maximum, not a "
        "value still rising at the end; the score uses mass fraction >= 0.5.\n"
        "Coarse or custom (non-scoring) zoning is NOT a reason for valid=false; in that case "
        f"add the check note '{COARSE_NOTE}'.\n"
        "Set 'jury_ready' = true only if zoning.mode is 'scoring' AND valid is true.\n"
        "Also comment in the checks on plausibility of peak density, time and radius.\n"
        'Reply with ONLY JSON: {"valid": true|false, "jury_ready": true|false, '
        '"checks": ["...", ...], "summary": "one sentence"}\n\n' + json.dumps(summary))
    analyse = ("Analyse this MULTI-IFE result for the physicist in <=170 words: what "
               "limited compression (shock timing, adiabat, implosion velocity, "
               "coupling), and 2-3 concrete next parameter changes to raise the "
               "volume-averaged rhoR. Use plain markdown bullets.\n\n" + json.dumps(summary))
    sysmsg = "You are a senior inertial-fusion physicist. " + BRIEF
    c, g = both(((sysmsg, verify), {"as_json": True, "max_tokens": 6000}),
                ((sysmsg, analyse), {"max_tokens": 5000}))
    return _finalise_verification(c, summary), g
