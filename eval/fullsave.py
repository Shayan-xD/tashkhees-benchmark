"""Full per-run records, compressed (Step 5): every tool call with its FULL result, the final answer, the raw answer,
model calls, tokens, time, notes and the flags that were on.

    <results>/<set>/<model>.jsonl            slim row, as before (tool results cut at 400 characters)
    <results>/<set>/<model>.full.jsonl.gz    the same row with "tool_calls" untruncated, plus "flags"

The gzip file is appended one member per row (gzip.open reads them all). The whole record goes through
agent.keys.redact, and flags are recorded as names with on/off or numbers only, never other environment values.
"""
from __future__ import annotations

import gzip
import json
import os
from datetime import datetime, timezone
from pathlib import Path

# Settings that change the agent's behaviour; recorded with every run. Any other *_ENABLED variable is added too.
FLAG_NAMES = ("ACTIONS_ENABLED", "LENS_TOOL_ENABLED", "LENS_FACTS_ENABLED", "PENDING_CHECK_ENABLED",
              "AGENT_MAX_TOOL_CALLS", "LENS_FACTS_PACE_SECONDS", "LENS_FACTS_MAX_REQUEST_TOKENS", "ERP_CLIENT")
_NUMERIC = {"AGENT_MAX_TOOL_CALLS", "LENS_FACTS_PACE_SECONDS", "LENS_FACTS_MAX_REQUEST_TOKENS"}


def flags(env=None) -> dict:
    env = os.environ if env is None else env
    names = set(FLAG_NAMES) | {k for k in env if k.endswith("_ENABLED")}
    out = {}
    for k in sorted(names):
        v = (env.get(k) or "").strip()
        if k in _NUMERIC:
            out[k] = v if v.replace(".", "", 1).isdigit() else (None if not v else "set")
        elif k == "ERP_CLIENT":
            out[k] = v or None  # a client id from data/clients.yaml, not a secret
        else:
            out[k] = v.lower() in ("1", "true", "yes", "on") if v else None
    return out


def full_path(slim_path: Path) -> Path:
    return slim_path.with_name(slim_path.name.removesuffix(".jsonl") + ".full.jsonl.gz")


def save(slim_path: Path, row: dict, trace_full: list | None) -> Path:
    from agent.keys import redact
    rec = {**row, "tool_calls": trace_full if trace_full is not None else row.get("tool_calls"),
           "tool_results_full": trace_full is not None, "flags": flags(),
           "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    text = redact(json.dumps(rec, ensure_ascii=False, default=str))
    path = full_path(slim_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write(text + "\n")
    return path


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
