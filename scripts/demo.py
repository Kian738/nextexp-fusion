"""One command for the pitch: start API (:8001), cockpit (:8050) and deck (:8090), then open them.
python scripts/demo.py        (Ctrl+C stops what this script started; servers already running are left alone)
"""
import socket, subprocess, sys, time, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
SERVERS = [
    ("api", 8001, [PY, "-m", "nextexp.api", "8001"]),
    ("cockpit", 8050, [PY, str(ROOT / "cockpit/app/server.py"), "--port", "8050"]),
    ("pitch", 8090, [PY, "-m", "http.server", "8090", "--bind", "127.0.0.1", "--directory", str(ROOT / "pitch")]),
]
PAGES = ["http://127.0.0.1:8090/", "http://127.0.0.1:8050/", "http://127.0.0.1:8050/static/board.html"]


def up(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


procs = []
for name, port, cmd in SERVERS:
    if up(port):
        print(f"{name:8} :{port} already running")
        continue
    log = open(ROOT / "runs" / f"demo_{name}.log", "w")
    procs.append(subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT))
    print(f"{name:8} :{port} starting")

for name, port, _ in SERVERS:
    for _ in range(60):
        if up(port):
            break
        time.sleep(0.5)
    print(f"{name:8} :{port} {'OK' if up(port) else 'FAILED (see runs/demo_' + name + '.log)'}")

for u in PAGES:
    webbrowser.open(u)
print("Deck: f = full screen, arrows = next/back, r = replay. Ctrl+C to stop.")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    for p in procs:
        p.terminate()
