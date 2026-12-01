"""One port for the tunnel: python scripts/proxy.py [port=8080]
  /deck/...  -> pitch deck   (:8090)
  /b/...     -> results API  (:8001, used by the board)
  everything else -> cockpit (:8050), board at /static/board.html
Streams responses (SSE works). Binds 127.0.0.1 only; expose it through cloudflared.
"""
import http.client, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROUTES = [("/deck", 8090), ("/b", 8001)]
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authorization", "proxy-authenticate", "host"}


def target(path):
    for pre, port in ROUTES:
        if path == pre or path.startswith(pre + "/") or path.startswith(pre + "?"):
            return port, path[len(pre):] or "/"
    return 8050, path


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _go(self):
        if self.path in ("/deck",):
            self.send_response(301); self.send_header("Location", "/deck/"); self.send_header("Content-Length", "0"); self.end_headers(); return
        port, path = target(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        hdr = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        hdr["Host"] = f"127.0.0.1:{port}"
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=600)
            c.request(self.command, path, body=body, headers=hdr)
            r = c.getresponse()
        except OSError as e:
            msg = f"backend :{port} unreachable: {e}".encode()
            self.send_response(502); self.send_header("Content-Length", str(len(msg))); self.end_headers(); self.wfile.write(msg); return
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP and k.lower() != "content-length":
                self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            while True:
                chunk = r.read1(65536)
                if not chunk:
                    break
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk)); self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            c.close()

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = _go


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"proxy on http://127.0.0.1:{port}  (/ cockpit, /static/board.html board, /deck/ pitch, /b/ API)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
