"""Experiment proposers: LLM (OpenAI, JSON output, cached) with a deterministic mock fallback."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

MODEL_ENV = "NEXTEXP_LLM_MODEL"
DEFAULT_MODEL = "gpt-4o-mini"
CACHE_DIR = Path(".cache/llm")
MAX_CATEGORY_VALUES = 40
TOP_K = 10
BOTTOM_K = 5
MOCK_TOP = 5


def _py(v):
    return v.item() if isinstance(v, np.generic) else v


def _numeric_features(space):
    cat = set(space.categorical)
    return [f for f in space.features if f not in cat]


def _allowed_values(space) -> dict:
    """Per-feature description: categorical unique values (truncated), numeric min/max."""
    out = {}
    cands = space.candidates
    for f in space.features:
        col = cands[f]
        if f in set(space.categorical):
            vals = [_py(v) for v in pd.unique(col)]
            shown = vals[:MAX_CATEGORY_VALUES]
            desc = {"type": "categorical", "values": shown}
            if len(vals) > MAX_CATEGORY_VALUES:
                desc["note"] = f"{len(vals) - MAX_CATEGORY_VALUES} more values omitted"
        else:
            desc = {"type": "numeric", "min": _py(col.min()), "max": _py(col.max())}
        out[f] = desc
    return out


def _table(history_df, space, objective):
    cols = list(space.features) + [objective]
    if history_df is None or len(history_df) == 0:
        return "(no observations yet)"
    h = history_df.dropna(subset=[objective]).sort_values(objective, ascending=False)
    top = h.head(TOP_K)[cols]
    bottom = h.tail(BOTTOM_K)[cols] if len(h) > TOP_K else h.iloc[0:0][cols]
    parts = ["Top observed:", top.to_string(index=False)]
    if len(bottom):
        parts += ["Bottom observed:", bottom.to_string(index=False)]
    return "\n".join(parts)


def build_prompt(history_df, space, n, objective="y") -> str:
    allowed = json.dumps(_allowed_values(space), indent=1, default=str)
    return (
        "You are an experienced experimental scientist planning a sequential optimisation campaign. "
        f"The goal is to find settings that maximise the objective '{objective}' (higher is better). "
        "Use only the allowed values below; do not invent new feature names or values.\n\n"
        f"Allowed feature values:\n{allowed}\n\n"
        f"Observations so far (sample):\n{_table(history_df, space, objective)}\n\n"
        f"Propose n={n} new experiments. Balance exploitation (near the best observations) "
        "with exploration (untested regions). Do not repeat observed settings.\n"
        "Respond with a JSON object of the form:\n"
        '{"proposals": [{"params": {<feature>: <value>, ...}, "reasoning": "<one sentence>"}]}'
    )


def _cache_path(prompt: str, model: str, n: int) -> Path:
    key = hashlib.sha256(f"{model}\n{n}\n{prompt}".encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{key}.json"


def _parse_llm(content: str, space, n: int) -> list[dict]:
    data = json.loads(content)
    if isinstance(data, dict):
        items = data.get("proposals")
        if items is None:
            items = next((v for v in data.values() if isinstance(v, list)), None)
    else:
        items = data
    if not isinstance(items, list):
        raise ValueError("response has no proposals list")
    out = []
    for it in items[:n]:
        if not isinstance(it, dict) or not isinstance(it.get("params"), dict):
            continue
        params = {f: _py(it["params"].get(f)) for f in space.features if f in it["params"]}
        out.append({"params": params, "reasoning": str(it.get("reasoning", "")), "source": "llm"})
    if not out:
        raise ValueError("no usable proposals in response")
    return out


def _call_openai(prompt: str, model: str) -> str:
    import openai  # noqa: WPS433 (optional dependency)

    client = openai.OpenAI(timeout=30)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        response_format={"type": "json_object"},
    )
    return resp.choices[0].message.content or ""


def _llm_available() -> bool:
    if not os.environ.get("OPENAI_API_KEY"):
        return False
    try:
        import openai  # noqa: F401
    except Exception:
        return False
    return True


class MockProposer:
    """70% perturb a top-5 observed row, 20% random candidate, 10% deliberately invalid."""

    def __init__(self, space, history_df, objective="y"):
        self.space = space
        self.cands = space.candidates.reset_index(drop=True)
        self.features = list(space.features)
        self.numeric = _numeric_features(space)
        self.values = {f: [_py(v) for v in pd.unique(self.cands[f])] for f in self.features}
        if history_df is not None and len(history_df):
            h = history_df.dropna(subset=[objective]).sort_values(objective, ascending=False)
            self.top = [{f: _py(r[f]) for f in self.features} for _, r in h.head(MOCK_TOP).iterrows()]
        else:
            self.top = []

    def _row(self, i) -> dict:
        return {f: _py(self.cands.iloc[i][f]) for f in self.features}

    def _perturb(self, rng) -> dict:
        base = self.top[int(rng.integers(len(self.top)))]
        params = dict(base)
        k = int(rng.integers(1, 3))
        feats = [self.features[i] for i in rng.permutation(len(self.features))[:k]]
        for f in feats:
            choices = [v for v in self.values[f] if v != base[f]]
            if choices:
                params[f] = choices[int(rng.integers(len(choices)))]
        return params

    def _invalid(self, rng) -> dict:
        params = self._row(int(rng.integers(len(self.cands))))
        cat = [f for f in self.features if f not in self.numeric]
        if cat and (not self.numeric or rng.random() < 0.5):
            params[cat[int(rng.integers(len(cat)))]] = "__unknown_value__"
        elif self.numeric:
            f = self.numeric[int(rng.integers(len(self.numeric)))]
            lo, hi = float(self.cands[f].min()), float(self.cands[f].max())
            params[f] = hi + (hi - lo) + 1.0
        return params

    def propose(self, n, rng) -> list[dict]:
        out = []
        for _ in range(n):
            u = rng.random()
            if u < 0.7 and self.top:
                out.append({"params": self._perturb(rng), "reasoning": "mock-perturb", "source": "mock"})
            elif u < 0.9 or not self.top:
                out.append({"params": self._row(int(rng.integers(len(self.cands)))),
                            "reasoning": "mock-random", "source": "mock"})
            else:
                out.append({"params": self._invalid(rng), "reasoning": "mock-invalid", "source": "mock"})
        return out


def propose(history_df, space, n, rng, objective="y") -> list[dict]:
    """Return n proposals as {"params", "reasoning", "source"}; LLM if configured, else mock."""
    mock = MockProposer(space, history_df, objective)
    if not _llm_available():
        return mock.propose(n, rng)

    model = os.environ.get(MODEL_ENV, DEFAULT_MODEL)
    prompt = build_prompt(history_df, space, n, objective)
    path = _cache_path(prompt, model, n)
    try:
        if path.exists():
            content = json.loads(path.read_text(encoding="utf-8"))["content"]
        else:
            content = _call_openai(prompt, model)
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"model": model, "content": content}), encoding="utf-8")
        return _parse_llm(content, space, n)
    except Exception as exc:  # any failure -> mock, error recorded in reasoning
        err = f"LLM error: {type(exc).__name__}: {exc}"[:300]
        items = mock.propose(n, rng)
        for it in items:
            it["reasoning"] = f"{err} | {it['reasoning']}"
        return items


if __name__ == "__main__":
    os.environ.pop("OPENAI_API_KEY", None)  # self-test uses the mock path only

    class FakeSpace:
        def __init__(self, candidates, features, categorical):
            self.candidates = candidates
            self.features = features
            self.categorical = categorical

    rng0 = np.random.default_rng(0)
    grid = pd.DataFrame(
        [(c, t, p) for c in ["A", "B", "C"] for t in [10.0, 20.0, 30.0, 40.0] for p in ["x", "y"]],
        columns=["catalyst", "temp", "solvent"],
    )
    grid["y"] = rng0.normal(size=len(grid))
    sp = FakeSpace(grid.drop(columns="y"), ["catalyst", "temp", "solvent"], ["catalyst", "solvent"])
    hist = grid.sample(8, random_state=1)
    rng = np.random.default_rng(42)
    props = propose(hist, sp, 20, rng)
    assert len(props) == 20
    assert all({"params", "reasoning", "source"} <= set(p) for p in props)
    assert all(p["source"] == "mock" for p in props)
    print("prompt chars:", len(build_prompt(hist, sp, 5)))
    for p in props[:4]:
        print(p)
    print("invalid:", sum(p["reasoning"] == "mock-invalid" for p in props), "/ 20")
    again = propose(hist, sp, 20, np.random.default_rng(42))
    assert again == props, "mock not deterministic"
    print("self-test OK")
