# LLM proposer prompt

Used by `nextexp/proposer.py::build_prompt` (model from `NEXTEXP_LLM_MODEL`, default `gpt-4o-mini`; `temperature=0.7`; `response_format={"type":"json_object"}`; 30 s timeout).

## Template

```
You are an experienced experimental scientist planning a sequential optimisation campaign. The goal is to find settings that maximise the objective '{objective}' (higher is better). Use only the allowed values below; do not invent new feature names or values.

Allowed feature values:
{allowed}          <- JSON: categorical -> unique values (max 40 shown); numeric -> min/max

Observations so far (sample):
Top observed:      <- top 10 rows by objective, features + objective
Bottom observed:   <- bottom 5 rows (omitted if fewer than 11 observations)

Propose n={n} new experiments. Balance exploitation (near the best observations) with exploration (untested regions). Do not repeat observed settings.
Respond with a JSON object of the form:
{"proposals": [{"params": {<feature>: <value>, ...}, "reasoning": "<one sentence>"}]}
```

## Handling

- Responses are parsed defensively: a top-level list or any list-valued key is accepted; items without a dict `params` are skipped; unknown feature keys are dropped.
- Values are not validated here; `space.validate()` rejects unknown values, out-of-range numbers and already-measured settings.
- Responses are cached in `.cache/llm/<sha256>.json`, keyed by model, n and prompt, so reruns do not re-spend credits.
- Any error (missing package, API error, timeout, bad JSON, no usable proposals) falls back to the mock proposer; the error is prefixed to each item's `reasoning` and items carry `source: "mock"`.
