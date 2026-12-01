"""Export r-t profiles of the top-N distinct designs per wavelength to data/profiles/<run_id>.json.gz (committed),
so the cockpit can show implosions without MULTI. Run logs themselves are committed under runs/campaigns/."""
import gzip, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nextexp import api

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
api.ingest()
api.PROF_DIR.mkdir(parents=True, exist_ok=True)
for wl, rows in api.leaderboard(N).items():
    for r in rows:
        f = api.PROF_DIR / f"{r['id']}.json.gz"
        if f.exists():
            continue
        pr = api.run_profiles(r["id"])
        if pr:
            f.write_bytes(gzip.compress(json.dumps(pr, separators=(",", ":")).encode(), 6))
        print(wl, r["id"], r["rhoR_gcm2"], "ok" if pr else "no profiles", flush=True)
