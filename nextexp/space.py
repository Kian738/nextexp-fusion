"""Discrete candidate space: encoding and proposal validation."""
import numpy as np
import pandas as pd


class Space:
    def __init__(self, df_candidates, features, categorical):
        self.features = list(features)
        self.categorical = list(categorical)
        self.numeric = [f for f in self.features if f not in self.categorical]
        self.df = df_candidates[self.features].reset_index(drop=True)
        self.candidates = self.df  # alias used by proposer.py
        self.levels = {c: sorted(self.df[c].astype(str).unique()) for c in self.categorical}
        self.lo = {f: float(self.df[f].min()) for f in self.numeric}
        self.hi = {f: float(self.df[f].max()) for f in self.numeric}
        self.row_keys = [self.key(r) for r in self.df.to_dict("records")]
        self.keys = {}
        for i, k in enumerate(self.row_keys):
            self.keys.setdefault(k, i)
        self.measured = set()

    def key(self, params):
        out = []
        for f in self.features:
            v = params[f]
            out.append(str(v) if f in self.categorical else round(float(v), 9))
        return tuple(out)

    def index_of(self, params):
        return self.keys.get(self.key(params))

    def mark_measured(self, indices):
        self.measured.update(self.row_keys[int(i)] for i in indices)

    def encode(self, df):
        cols = []
        for c in self.categorical:
            s = df[c].astype(str).to_numpy()
            for lev in self.levels[c]:
                cols.append((s == lev).astype(float))
        for f in self.numeric:
            span = self.hi[f] - self.lo[f]
            x = df[f].to_numpy(float)
            cols.append((x - self.lo[f]) / span if span > 0 else np.zeros(len(x)))
        return np.column_stack(cols) if cols else np.zeros((len(df), 0))

    def _reason(self, params):
        if not isinstance(params, dict):
            return "proposal params is not a dict"
        missing = [f for f in self.features if f not in params]
        if missing:
            return f"missing feature(s): {missing}"
        for c in self.categorical:
            if str(params[c]) not in self.levels[c]:
                return f"unknown value for {c}: {params[c]!r}"
        for f in self.numeric:
            try:
                v = float(params[f])
            except (TypeError, ValueError):
                return f"non-numeric {f}: {params[f]!r}"
            if not np.isfinite(v):
                return f"non-finite {f}"
            if v < self.lo[f] or v > self.hi[f]:
                return f"{f}={v} out of range [{self.lo[f]}, {self.hi[f]}]"
        k = self.key(params)
        if k not in self.keys:
            return "not in enumerated candidate set"
        if k in self.measured:
            return "already measured"
        return None

    def validate(self, proposals):
        """proposals: list of {"params": {...}, "reasoning": str} or bare param dicts.
        Returns (valid_df with feature columns, rejects [{"proposal", "reason"}])."""
        valid, rejects = [], []
        for p in proposals:
            params = p.get("params", p) if isinstance(p, dict) else None
            reason = self._reason(params)
            if reason:
                rejects.append({"proposal": p, "reason": reason})
            else:
                valid.append({f: params[f] for f in self.features})
        return pd.DataFrame(valid, columns=self.features), rejects
