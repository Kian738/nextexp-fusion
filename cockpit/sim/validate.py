"""Re-run a design with the jury's scoring zoning (400 DT cells, ablator <=0.15um, 100 ns)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mf.core import Design, run
from mf.sweep import log

def validate(design_json, tag="val"):
    d = Design.from_json(design_json)
    r = run(d, "scoring", keep=False, tag=tag, dt_out_ps=10)
    log(r, {"source": "validate", "tag": tag})
    return r

if __name__ == "__main__":
    src = json.loads(Path(sys.argv[1]).read_text())
    d = src.get("design", src)
    r = validate(d, Path(sys.argv[1]).stem)
    print(json.dumps({"score": r.score, "t_peak_ns": r.t_peak_ns, "laser_mj": r.laser_mj,
                      "ok": r.ok, "errors": r.errors, "runtime_s": r.runtime_s,
                      "mass_frac": r.mass_frac, "rho_max": r.rho_max}, indent=1))
