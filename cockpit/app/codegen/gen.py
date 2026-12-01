"""Code generation / review through the two APIs.

python app/codegen/gen.py generate          # GPT-5.5 -> server.py, Claude Opus 5.5 -> static/*
python app/codegen/gen.py review            # cross-review: each model fixes the other's files
python app/codegen/gen.py fix "<notes>" f1 f2 ...   # Claude applies notes to given files
"""
from __future__ import annotations

import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
import llm  # noqa: E402

SPEC = (APP / "codegen" / "SPEC.md").read_text(encoding="utf-8")
LOG = APP / "codegen" / "log"
LOG.mkdir(exist_ok=True)
FMT = ("Output every file in full, each as:\n=== FILE: <relative path> ===\n<content>\n"
       "=== END FILE ===\nNo markdown fences, no commentary outside the files.")


def claude_long(system, user, max_tokens=64000):
    c = llm._claude_client()
    with c.messages.stream(model=llm.CLAUDE_MODEL, max_tokens=max_tokens, system=system,
                           messages=[{"role": "user", "content": user}]) as s:
        m = s.get_final_message()
    print("  [claude stop_reason]", m.stop_reason, m.usage.output_tokens, flush=True)
    return "".join(b.text for b in m.content if getattr(b, "type", "") == "text")


def gpt_long(system, user, max_tokens=64000):
    r = llm._openai_client().responses.create(model=llm.OPENAI_MODEL, instructions=system,
                                               input=user, max_output_tokens=max_tokens)
    return r.output_text


def write_files(text: str, tag: str) -> list[str]:
    (LOG / f"{tag}_{time.strftime('%H%M%S')}.txt").write_text(text, encoding="utf-8")
    out = []
    for m in re.finditer(r"=== FILE: (.+?) ===\n(.*?)\n=== END FILE ===", text, re.S):
        rel = m.group(1).strip().removeprefix("app/")
        if ".." in rel or rel.startswith(("/", "\\")):
            continue
        p = APP / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(m.group(2).rstrip() + "\n", encoding="utf-8")
        out.append(rel)
    return out


def src(*rels):
    return "\n".join(f"=== FILE: app/{r} ===\n{(APP / r).read_text(encoding='utf-8')}\n=== END FILE ==="
                     for r in rels)


SYS = "You are a meticulous senior engineer. You write complete, correct, production-quality code."
CTX = src("runner.py", "llm.py")


def generate():
    srv = (f"{SPEC}\n\nExisting modules for reference:\n{CTX}\n\nWrite FILE 1 only: app/server.py.\n{FMT}")
    fe = (f"{SPEC}\n\nWrite FILES 2-4 only: app/static/index.html, app/static/style.css, "
          f"app/static/app.js.\n{FMT}")
    with ThreadPoolExecutor(2) as ex:
        fg = ex.submit(gpt_long, SYS, srv)
        fc = ex.submit(claude_long, SYS, fe)
        print("GPT-5.5 wrote:", write_files(fg.result(), "gen_gpt"))
        print("Claude Opus 5.5 wrote:", write_files(fc.result(), "gen_claude"))


REVIEW = ("Review the files below against the spec and the other modules. Find every real "
          "bug: wrong API contract/field names, crashes, broken logic, security issues "
          "(XSS, path traversal), missing spec features. Then output ONLY the files you "
          "changed, complete and corrected. If a file needs no change, do not output it. "
          "At the very end add a block:\n=== NOTES ===\n<bullet list of fixes>\n")


def review():
    fe_files = ["static/index.html", "static/style.css", "static/app.js"]
    gpt_task = f"{SPEC}\n\nContext (server):\n{src('server.py')}\n\n{REVIEW}\n{FMT}\n\nFILES TO REVIEW:\n{src(*fe_files)}"
    cl_task = f"{SPEC}\n\n{REVIEW}\n{FMT}\n\nFILES TO REVIEW:\n{src('server.py', 'runner.py', 'llm.py')}\n\nAlso the core toolkit it imports (read-only, do not output):\n" + \
        (APP.parent / "sim" / "mf" / "core.py").read_text(encoding="utf-8")
    with ThreadPoolExecutor(2) as ex:
        fg = ex.submit(gpt_long, SYS, gpt_task)
        fc = ex.submit(claude_long, SYS, cl_task)
        for name, f, tag in (("GPT-5.5", fg, "rev_gpt"), ("Claude Opus 5.5", fc, "rev_claude")):
            t = f.result()
            print(name, "changed:", write_files(t, tag))
            print(t.split("=== NOTES ===")[-1].strip()[:3000] if "=== NOTES ===" in t else "(no notes)")


def fix(notes, files):
    t = claude_long(SYS, f"{SPEC}\n\nApply these validated fixes:\n{notes}\n\n"
                         f"Output only changed files in full.\n{FMT}\n\nFILES:\n{src(*files)}")
    print("Claude Opus 5.5 changed:", write_files(t, "fix_claude"))


def genfiles(files):
    def one(f):
        u = (f"{SPEC}\n\nAlready written (must match its ids/classes):\n{src('static/index.html')}\n\n"
             f"Write ONLY app/{f}, complete.\n{FMT}")
        return claude_long(SYS, u)
    with ThreadPoolExecutor(len(files)) as ex:
        for f, t in zip(files, ex.map(one, files)):
            print("Claude Opus 5.5 wrote:", write_files(t, "gen_claude_" + f.split("/")[-1]))


if __name__ == "__main__":
    if sys.argv[1] == "genfiles":
        genfiles(sys.argv[2:]); sys.exit()
    cmd = sys.argv[1]
    if cmd == "generate":
        generate()
    elif cmd == "review":
        review()
    elif cmd == "fix":
        fix(sys.argv[2], sys.argv[3:])
