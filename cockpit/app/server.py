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
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# The supplied modules expect to be importable from app/.
os.chdir(APP_DIR)
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import runner  # noqa: E402
import llm  # noqa: E402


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
    return bool(RUN_ID_RE.fullmatch(rid or ""))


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
            f"zoning={row.get('zoning', 'unknown')}, id={row.get('id', '')}"
        )
    return "\n".join(lines)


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
            self._send_json(runner.leaderboard())
            return

        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "run":
            rid = parts[2]
            if not _safe_run_id(rid):
                self._send_404()
                return

            if len(parts) == 3:
                meta = runner.load_meta(rid)
                if meta is None:
                    self._send_404()
                    return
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
            self._send_json(llm.ai_design(hypothesis, wavelength_nm, context))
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
