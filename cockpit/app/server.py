#!/usr/bin/env python3
"""MULTI-IFE Cockpit local web server (stdlib only)."""
from __future__ import annotations

import argparse
import json
import math
import numbers
import os
import re
import sys
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
MAX_BODY_BYTES = 2 * 1024 * 1024
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_:.-]+$")
COCKPIT_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_RUNNING_STATES = {"queued", "AI validation", "waiting for CPU slot", "running MULTI-IFE",
                   "parsing output", "AI analysis"}

# The supplied modules expect to be importable from app/.
os.chdir(APP_DIR)
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import runner  # noqa: E402
import importer  # noqa: E402


class HTTPStatusError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _clean_json_value(value: Any) -> Any:
    """Recursively convert non-finite numeric values to None for strict JSON."""
    if value is None or isinstance(value, (str, bool)):
        return value

    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return int(value)

    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        f = float(value)
        return f if math.isfinite(f) else None

    if isinstance(value, dict):
        return {str(_clean_json_value(k)): _clean_json_value(v) for k, v in list(value.items())}

    if isinstance(value, (list, tuple, set)):
        return [_clean_json_value(v) for v in list(value)]

    # Best-effort support for numpy arrays / scalars without importing numpy here.
    tolist = getattr(value, "tolist", None)
    if callable(tolist):
        try:
            return _clean_json_value(tolist())
        except Exception:  # noqa: BLE001
            pass
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return _clean_json_value(item())
        except Exception:  # noqa: BLE001
            pass

    return value


def _json_bytes(obj: Any) -> bytes:
    cleaned = _clean_json_value(obj)
    return json.dumps(
        cleaned,
        ensure_ascii=False,
        allow_nan=False,
        default=str,
        separators=(",", ":"),
    ).encode("utf-8")


def _content_type(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
    }.get(ext, "application/octet-stream")


def _safe_run_id(rid: str) -> bool:
    rid = rid or ""
    return bool(RUN_ID_RE.fullmatch(rid)) and ".." not in rid and "/" not in rid \
        and not rid.startswith(".")


def _is_imported_id(rid: str) -> bool:
    return rid.startswith("opt:")


def _fmt_num(value: Any, ndigits: int = 3) -> str:
    try:
        if value is None:
            return "—"
        return f"{float(value):.{ndigits}f}"
    except Exception:  # noqa: BLE001
        return str(value)


def _row_wavelength(row: dict) -> int:
    try:
        return int(row.get("wavelength_nm") or 0)
    except (TypeError, ValueError):
        return 0


def _leaderboard_context(wavelength_nm: int) -> str:
    rows = [
        row for row in runner.leaderboard()
        if row.get("ok") and _row_wavelength(row) == wavelength_nm
    ][:5]
    if not rows:
        return "No valid runs yet for this wavelength."

    lines = []
    for i, row in enumerate(rows, 1):
        lines.append(
            f"{i}. {row.get('name', 'unnamed')} "
            f"score={_fmt_num(row.get('score'))} g/cm2, "
            f"t_peak={_fmt_num(row.get('t_peak_ns'), 2)} ns, "
            f"rho_max={_fmt_num(row.get('rho_max'), 2)} g/cc, "
            f"R_DT={_fmt_num(row.get('r_dt_um'), 1)} um, "
            f"zoning={row.get('zoning', 'unknown')}, layers={row.get('layers') or '?'}, "
            f"source={row.get('source', 'cockpit')}, id={row.get('id', '')}"
        )
    return "\n".join(lines)


def _num_or_none(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _grade(row: dict) -> str:
    """Letter grade from the run outcome + the deterministic physics screen (app/physics.py).

    A: valid run, physically plausible, <=2 physics warnings
    B: valid run, physically plausible, 3+ warnings
    C: valid run, but at least one 'impossible' finding (result not credible)
    F: run failed / invalid / no score
    Rows still running get None.
    """
    if (row.get("source") or "cockpit") == "cockpit" and row.get("status") not in ("done", "failed", "invalid"):
        return None
    if not (row.get("ok") and row.get("status") == "done"):
        return "F"
    if row.get("phys_impossible"):
        return "C"
    return "A" if int(row.get("phys_warnings") or 0) <= 2 else "B"


def _why(row: dict, grade) -> str:
    """One-line reason a run does not work ('' if it works or is still running)."""
    if grade == "F":
        st = str(row.get("status") or "")
        if st == "failed":
            return "Simulation failed: MULTI-IFE did not finish this design"
        if st == "invalid":
            return "Invalid input: the design breaks the challenge rules"
        if st == "done":
            return "No usable result: the run finished without a valid score"
        return f"Run did not complete (status: {st or 'unknown'})"
    if grade == "C":
        reasons = [str(x) for x in (row.get("phys_reasons") or []) if x]
        if not reasons:
            return "Physics check: not physically possible"
        extra = f" (+{len(reasons) - 1} more)" if len(reasons) > 1 else ""
        return "Not physically possible: " + reasons[0] + extra
    return ""


def _row_group(row: dict) -> int:
    """0 = valid submission, 1 = valid, 2 = running cockpit job, 3 = invalid/failed."""
    if row.get("ok") and row.get("status") == "done":
        return 0 if row.get("source") == "submission" else 1
    if row.get("source", "cockpit") == "cockpit" and row.get("status") in _RUNNING_STATES:
        return 2
    return 3


def _runs_query(query: str) -> dict:
    qs = urllib.parse.parse_qs(query or "", keep_blank_values=False)

    def arg(name: str) -> str:
        vals = qs.get(name)
        return vals[-1].strip() if vals else ""

    rows = runner.leaderboard()
    for row in rows:
        row.setdefault("source", "cockpit")
        row["grade"] = _grade(row)
        row["works"] = row["grade"] in ("A", "B") if row["grade"] else None
        row["why"] = _why(row, row["grade"])

    facets = {
        "campaigns": sorted({str(r["campaign"]) for r in rows if r.get("campaign")}),
        "materials": sorted({str(m) for r in rows for m in (r.get("materials") or [])}),
        "sources": sorted({str(r.get("source")) for r in rows if r.get("source")}),
        "grades": {g: sum(1 for r in rows if r.get("grade") == g) for g in "ABCF"},
    }

    wl_raw = arg("wl").lower()
    wl_int = None
    if wl_raw and wl_raw != "all":
        try:
            wl_int = int(float(wl_raw))
        except ValueError as exc:
            raise HTTPStatusError(400, "wl must be 351, 527, 1053 or all") from exc
    source = arg("source").lower()
    material = arg("material")
    campaign = arg("campaign")
    status = arg("status").lower()
    zoning = arg("zoning").lower()
    grade = arg("grade").upper()
    working_only = _parse_bool(arg("working"), False) if arg("working") else False
    min_score = None
    if arg("min_score"):
        min_score = _num_or_none(arg("min_score"))
        if min_score is None:
            raise HTTPStatusError(400, "min_score must be a number")
    q = arg("q").lower()
    sort = arg("sort").lower() or "score"
    if sort not in ("score", "date"):
        raise HTTPStatusError(400, "sort must be score or date")
    try:
        limit = int(arg("limit") or 300)
    except ValueError as exc:
        raise HTTPStatusError(400, "limit must be an integer") from exc
    limit = max(1, min(6000, limit))

    zoned = [r for r in rows
             if not zoning or zoning == "all" or str(r.get("zoning") or "").lower() == zoning]

    best_pairs: dict[str, tuple[float, dict]] = {}
    for r in zoned:
        if not (r.get("ok") and r.get("status") == "done"):
            continue
        if grade and grade != "ALL" and (r.get("grade") or "") not in grade:
            continue
        if working_only and r.get("works") is False:
            continue
        s = _num_or_none(r.get("score"))
        if s is None:
            continue
        w = str(_row_wavelength(r))
        if w not in best_pairs or s > best_pairs[w][0]:
            best_pairs[w] = (s, r)
    best = {w: r for w, (_, r) in best_pairs.items()}

    def keep(r: dict) -> bool:
        if wl_int is not None and _row_wavelength(r) != wl_int:
            return False
        if source and source != "all" and str(r.get("source") or "").lower() != source:
            return False
        if material and material not in (r.get("materials") or []):
            return False
        if campaign and str(r.get("campaign") or "") != campaign:
            return False
        if status == "ok" and not (r.get("ok") and r.get("status") == "done"):
            return False
        if grade and grade != "ALL" and (r.get("grade") or "") not in grade:
            return False
        if working_only and r.get("works") is False:
            return False
        if min_score is not None:
            s = _num_or_none(r.get("score"))
            if s is None or s < min_score:
                return False
        if q:
            hay = " ".join(str(r.get(k) or "") for k in ("name", "campaign", "recipe", "tag", "id")).lower()
            if q not in hay:
                return False
        return True

    out = [r for r in zoned if keep(r)]
    if sort == "date":
        out.sort(key=lambda r: (-(_num_or_none(r.get("created")) or 0.0),
                                -(_num_or_none(r.get("score")) or 0.0)))
    else:
        out.sort(key=lambda r: (_row_group(r), -(_num_or_none(r.get("score")) or 0.0),
                                -(_num_or_none(r.get("created")) or 0.0)))
    return {"rows": out[:limit], "total": len(out), "facets": facets, "best": best,
            "sort": sort, "limit": limit}


def _imported_meta(rec: dict) -> dict:
    design = rec.get("design") or {}
    result = dict(rec.get("result") or {})
    result.setdefault("score_g_cm2", rec.get("score"))
    result.setdefault("errors", [])
    return {
        "id": rec.get("id"), "name": rec.get("name"), "created": rec.get("created"),
        "status": "done", "run_status": rec.get("status"), "source": rec.get("source"),
        "imported": True, "ok": bool(rec.get("ok")), "has_design": bool(design),
        "design": {"wavelength_nm": design.get("wavelength_nm") or rec.get("wavelength_nm"),
                   "r_dt_um": design.get("r_dt_um"), "layers": design.get("layers") or [],
                   "pulse": design.get("pulse") or [], "note": ""},
        "zoning": {"mode": rec.get("zoning") or "coarse"},
        "result": result, "warnings": [],
        "campaign": rec.get("campaign"), "recipe": rec.get("recipe"), "tag": rec.get("tag"),
        "gen": rec.get("gen"), "n": rec.get("n"), "host": rec.get("host"), "file": rec.get("file"),
        "checks": rec.get("checks"), "x": rec.get("x"), "parent_best": rec.get("parent_best"),
        "peak_tw": rec.get("peak_tw"), "ilambda2": rec.get("ilambda2"),
        "energy_kj": rec.get("energy_kj"), "r0_um": rec.get("r0_um"),
        "layers_text": rec.get("layers"), "materials": rec.get("materials") or [],
        "physics": rec.get("physics") if isinstance(rec.get("physics"), list) else None,
        "physics_result": rec.get("physics_result") if isinstance(rec.get("physics_result"), list) else None,
        "verdict": _verdict({"source": rec.get("source"), "status": rec.get("status"), "ok": rec.get("ok"),
                             "phys_impossible": rec.get("phys_impossible"),
                             "phys_warnings": rec.get("phys_warnings"),
                             "phys_reasons": rec.get("phys_reasons")}),
    }


def _verdict(row: dict) -> dict:
    g = _grade(row)
    return {"grade": g, "works": (g in ("A", "B")) if g else None, "why": _why(row, g)}


def _cockpit_verdict(meta: dict) -> dict:
    warns, reasons = runner._phys_counts(meta)
    return _verdict({"source": "cockpit", "status": meta.get("status"), "ok": meta.get("ok"),
                     "phys_impossible": bool(reasons), "phys_warnings": warns, "phys_reasons": reasons})


def _parse_bool(raw: Any, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    return str(raw).strip().lower() not in ("0", "false", "no", "off", "")


class Handler(BaseHTTPRequestHandler):
    server_version = "MULTIIFEHTTP/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Quiet request logging.
        return

    def _send_bytes(
        self,
        data: bytes,
        status: int = 200,
        content_type: str = "application/octet-stream",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: Any, status: int = 200) -> None:
        # Job metadata dicts are mutated by worker threads; serialising one while it
        # changes can raise RuntimeError ("dictionary changed size"). Retry briefly.
        data = b""
        for attempt in range(5):
            try:
                data = _json_bytes(obj)
                break
            except RuntimeError:
                if attempt == 4:
                    raise
                time.sleep(0.02)
        self._send_bytes(
            data,
            status=status,
            content_type="application/json; charset=utf-8",
            extra_headers={"Cache-Control": "no-store"},
        )

    def _send_404(self) -> None:
        self._send_json({"error": "not found"}, status=404)

    def _read_json_body(self) -> Any:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise HTTPStatusError(400, "missing Content-Length")

        try:
            length = int(raw_len)
        except ValueError as exc:
            raise HTTPStatusError(400, "invalid Content-Length") from exc

        if length < 0:
            raise HTTPStatusError(400, "invalid Content-Length")
        if length > MAX_BODY_BYTES:
            raise HTTPStatusError(413, "request body too large")

        data = self.rfile.read(length)
        try:
            return json.loads(data.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise HTTPStatusError(400, "request body must be UTF-8 JSON") from exc
        except json.JSONDecodeError as exc:
            raise HTTPStatusError(400, f"invalid JSON: {exc.msg}") from exc

    def _serve_static(self, rel: str) -> None:
        # `rel` is already URL-decoded exactly once by the caller.
        rel = rel.lstrip("/")
        if not rel or "\x00" in rel or "\\" in rel:
            self._send_404()
            return

        static_root = STATIC_DIR.resolve()
        path = (static_root / rel).resolve()
        try:
            path.relative_to(static_root)
        except ValueError:
            self._send_404()
            return

        if not path.is_file():
            self._send_404()
            return

        self._send_bytes(path.read_bytes(), content_type=_content_type(path),
                         extra_headers={"Cache-Control": "no-cache"})

    def _serve_index(self) -> None:
        path = STATIC_DIR / "index.html"
        if not path.is_file():
            self._send_json({"error": "static/index.html not found"}, status=404)
            return
        self._send_bytes(path.read_bytes(), content_type="text/html; charset=utf-8",
                         extra_headers={"Cache-Control": "no-cache"})

    def do_GET(self) -> None:
        try:
            self._handle_get()
        except HTTPStatusError as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": f"{type(exc).__name__}: {exc}"}, status=500)

    def do_POST(self) -> None:
        try:
            self._handle_post()
        except HTTPStatusError as exc:
            self._send_json({"error": exc.message}, status=exc.status)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": f"{type(exc).__name__}: {exc}"}, status=500)

    def _handle_get(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)

        if path in ("", "/", "/index.html"):
            self._serve_index()
            return

        if path.startswith("/static/"):
            self._serve_static(path[len("/static/"):])
            return

        if path == "/api/params":
            self._send_json(runner.PARAMS)
            return

        if path == "/api/runs":
            self._send_json(_runs_query(parsed.query))
            return

        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "run":
            rid = parts[2]
            if not _safe_run_id(rid):
                self._send_404()
                return

            if _is_imported_id(rid):
                if len(parts) == 3:
                    rec = importer.get_imported(rid)
                    if rec is None:
                        self._send_404()
                        return
                    meta = _imported_meta(rec)
                    rp = runner.replay_id(rid)
                    if rp:
                        meta["replay_id"] = rp
                    self._send_json(meta)
                    return
                # Imported runs have no viz / input file.
                self._send_404()
                return

            if not COCKPIT_ID_RE.fullmatch(rid):
                self._send_404()
                return

            if len(parts) == 3:
                meta = runner.load_meta(rid)
                if meta is None:
                    self._send_404()
                    return
                if isinstance(meta, dict):
                    meta = dict(meta)
                    meta["verdict"] = _cockpit_verdict(meta)
                self._send_json(meta)
                return

            if len(parts) == 4 and parts[3] == "viz":
                path_viz = runner.APP_RUNS / rid / "viz.json"
                if not path_viz.is_file():
                    self._send_404()
                    return
                data = path_viz.read_bytes()
                # viz.json is written with Python's json (allow_nan=True); NaN/Infinity
                # tokens would make JSON.parse in the browser fail.
                if b"NaN" in data or b"Infinity" in data:
                    data = _json_bytes(json.loads(data.decode("utf-8")))
                self._send_bytes(
                    data,
                    content_type="application/json; charset=utf-8",
                    extra_headers={"Cache-Control": "no-store"},
                )
                return

            if len(parts) == 4 and parts[3] == "input":
                path_input = runner.APP_RUNS / rid / "fort.12"
                if not path_input.is_file():
                    self._send_404()
                    return
                text = path_input.read_text(encoding="utf-8", errors="replace")
                text = text.replace("'../../../tables/", "'tables/")
                self._send_bytes(
                    text.encode("utf-8"),
                    content_type="text/plain; charset=utf-8",
                    extra_headers={
                        "Content-Disposition": f'attachment; filename="{rid}.input"',
                        "Cache-Control": "no-store",
                    },
                )
                return

        self._send_404()

    def _handle_post(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)

        if path == "/api/preview":
            form = self._read_json_body()
            if not isinstance(form, dict):
                raise HTTPStatusError(400, "request body must be a JSON object")
            self._send_json(runner.preview(form))
            return

        if path == "/api/run":
            body = self._read_json_body()
            if not isinstance(body, dict):
                raise HTTPStatusError(400, "request body must be a JSON object")
            form = body.get("form")
            if not isinstance(form, dict):
                raise HTTPStatusError(400, "missing form object")
            ai_validation = _parse_bool(body.get("ai_validation"), True)
            try:
                result = runner.submit(form, ai_validation=ai_validation)
            except (KeyError, ValueError, TypeError, ZeroDivisionError) as exc:
                self._send_json({"error": "invalid design form",
                                 "errors": [f"{type(exc).__name__}: {exc}"]}, status=400)
                return
            is_err = isinstance(result, dict) and bool(result.get("error"))
            self._send_json(result, status=400 if is_err else 200)
            return

        if path.startswith("/api/replay/"):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if 0 < length <= MAX_BODY_BYTES:
                self.rfile.read(length)
            rid = path[len("/api/replay/"):]
            if not (_safe_run_id(rid) and _is_imported_id(rid)):
                self._send_404()
                return
            result = runner.replay(rid)
            if result.get("id"):
                self._send_json({"id": result["id"]})
                return
            status = 404 if result.get("not_found") else 400
            self._send_json({"error": result.get("error") or "replay failed",
                             "errors": result.get("errors") or []}, status=status)
            return

        if path == "/api/design":
            body = self._read_json_body()
            if not isinstance(body, dict):
                raise HTTPStatusError(400, "request body must be a JSON object")
            hypothesis = str(body.get("hypothesis") or "")
            try:
                wavelength_nm = int(body.get("wavelength_nm"))
            except Exception as exc:  # noqa: BLE001
                raise HTTPStatusError(400, "wavelength_nm must be an integer") from exc
            if wavelength_nm not in (351, 527, 1053):
                raise HTTPStatusError(400, "wavelength_nm must be one of 351, 527, 1053")

            context = _leaderboard_context(wavelength_nm)
            self._send_json(runner.ai_design_validated(hypothesis, wavelength_nm, context))
            return

        self._send_404()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="MULTI-IFE Cockpit local web server")
    parser.add_argument("--port", type=int, default=8050, help="TCP port on 127.0.0.1")
    args = parser.parse_args()

    runner.recover()

    addr = ("127.0.0.1", args.port)
    httpd = Server(addr, Handler)
    print(f"MULTI-IFE Cockpit running at http://127.0.0.1:{args.port}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
