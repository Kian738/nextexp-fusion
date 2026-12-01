"""Smoke tests. Run: python tests/test_smoke.py  (or pytest)."""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nextexp import loop  # noqa: E402
from nextexp.qc import z_prime  # noqa: E402
from nextexp.space import Space  # noqa: E402

FAKE = os.path.join(ROOT, "tests", "fake")


def _load():
    oracle = pd.read_csv(os.path.join(FAKE, "oracle.csv"))
    with open(os.path.join(FAKE, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    return oracle, meta


def test_run_shapes_and_monotone():
    oracle, meta = _load()
    for strat in ("random", "gp_ucb"):
        for seed in (0, 1):
            best = loop.run(oracle, meta, strat, n_init=8, q=4, n_rounds=10, seed=seed)
            assert best.shape == (11,), (strat, best.shape)
            assert np.all(np.diff(best) >= 0)


def test_validate_reasons():
    oracle, meta = _load()
    sp = Space(oracle, meta["features"], meta["categorical"])
    good = oracle.iloc[0][meta["features"]].to_dict()
    missing = {k: v for k, v in good.items() if k != "x"}
    unknown = dict(good, a="zz")
    oor = dict(good, x=1.5)
    notenum = dict(good, x=0.123456)  # off the enumerated grid
    props = [{"params": good}, {"params": missing}, {"params": unknown},
             {"params": oor}, {"params": notenum}]
    valid, rejects = sp.validate(props)
    assert len(valid) == 1 and len(rejects) == 4
    reasons = " | ".join(r["reason"] for r in rejects)
    assert "missing" in reasons and "unknown value" in reasons
    assert "out of range" in reasons and "not in enumerated" in reasons
    sp.mark_measured([sp.index_of(good)])
    valid, rejects = sp.validate([{"params": good}])
    assert len(valid) == 0 and rejects[0]["reason"] == "already measured"


def test_z_prime_toy():
    z = z_prime([10, 10.1, 9.9], [0, 0.1, -0.1])
    assert abs(z - 0.94) < 1e-9, z


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
