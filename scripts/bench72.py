"""Benchmark on H2 20 + F1 12 + F2-A 20 (F2-B dropped by scope decision): one run per model per set, resumable per ticket.

    python scripts/bench72.py --dry-run                                   # what is left; no Odoo, no model call
    python scripts/bench72.py --resume                                    # every model in PLAN, in order
    python scripts/bench72.py --resume --models rq-nemotron-3-ultra --sets h2 --ids H2-01
    python scripts/bench72.py --state-only                                # rebuild STATE.json and RESUME.md

Same agent, prompt, tools, flags (every experimental flag off) and scorer as scripts/hard_set_run.py; only the
bookkeeping is new. Per ticket: inject, diagnose once, reset, write eval/results/bench72/<model>/<set>/<id>.json at
once (full trace in <id>.full.json.gz). A ticket with a scored file is never run again. An infrastructure failure
(quota, 429, timeout, request too large, parse failure, MCP error, refused key) goes to <id>.infra.json, is never
scored, and is retried on the next --resume. An infrastructure failure is retried at most twice
(after a pause); a daily limit or a refused key (401/403) is not retried. A daily limit, a refused key, 3
infrastructure failures in a row, or a first 3 tickets that all end with zero tool calls or all as infrastructure
failures stop that model (stop.json) and the run moves on to the next model. One key per provider: the first key
only, never rotated.

Refuses to start, and stops, unless H2, F1 and F2 match eval/bench72.sha256 (checked before and after every
model x set run).
"""
from __future__ import annotations

import argparse
import dataclasses
import gzip
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

OUT = ROOT / "eval" / "results" / "bench72"
HASHES = ROOT / "eval" / "bench72.sha256"
IN_PROGRESS = OUT / "in_progress.json"
SETS = ("h2", "f1", "f2a", "f2b")
# Run order (the owner's list). gpt-oss-120b on Groq: F2 only (H2 and F1 exist in eval/results/hard and fresh).
# Scope (owner, 2026-12-23): F2 batch B is dropped; the target is H2, F1 and F2-A (52 tickets). F2-B stays sealed
# in data/f2_set.yaml and selectable with --sets f2b, but is not in the plan.
TARGET = ("h2", "f1", "f2a")
DROPPED = ("f2b",)
PLAN = [("rq-nemotron-3-ultra", TARGET), ("gemini-3.8-flash", TARGET), ("gpt-oss-120b", ("f2a",)),
        ("or-glm-5.3-free", TARGET), ("or-intellect-4-free", TARGET), ("rq-gemma-4-31b", TARGET),
        # local (Ollama, CPU), last and sequential: H2 then F1 first; F2-A only if time allows (--sets)
        ("ollama-qwen3-4b-16k", TARGET), ("ollama-llama3.2-3b-16k", TARGET),
        ("ollama-qwen3-4b-instruct-16k", TARGET),
        # cloud round 2 (owner, 2026-12-24): Groq and paid OpenRouter models; their earlier scored H2/F1 rows
        # (PRIOR) count as done, so only never-scored tickets run here
        ("gpt-oss-20b", TARGET), ("qwen3.8-27b", TARGET),
        ("or-gpt-oss-120b", TARGET), ("or-llama-3.3-70b", TARGET), ("or-qwen3.8-27b", TARGET)]
# Earlier sealed runs (scripts/hard_set_run.py, same agent, prompt, tools, flags and scorer): their run-1 baseline
# rows with status ok are this bench's scored tickets for that model and set; a ticket that failed there for
# infrastructure reasons was never scored and runs here.
PRIOR = {("gpt-oss-120b", "h2"): "eval/results/hard/openai_gpt-oss-120b.jsonl",
         ("gpt-oss-120b", "f1"): "eval/results/fresh/openai_gpt-oss-120b.jsonl",
         ("gpt-oss-20b", "h2"): "eval/results/hard/openai_gpt-oss-20b.jsonl",
         ("qwen3.8-27b", "h2"): "eval/results/hard/qwen_qwen3.8-27b.jsonl",
         ("or-llama-3.3-70b", "h2"): "eval/results/hard/openrouter__meta-llama_llama-3.3-70b-instruct.jsonl",
         ("or-gpt-oss-120b", "h2"): "eval/results/hard/openrouter__openai_gpt-oss-120b.jsonl"}
RETRIES = 2            # an infrastructure failure is retried at most twice in a run, after RETRY_PAUSE seconds
RETRY_PAUSE = (30.0, 90.0)
EARLY = 3              # the first EARLY tickets of a model in a run: all zero tool calls, or all infra -> stop
PAUSE = {"groq": 60.0, "ollama": 0.0}  # seconds between tickets (Groq per-minute token limit); others 5 s
# Local runs only: a CPU model needs far longer per request than the cloud default (LLM_TIMEOUT_SECONDS 120). The
# dummy key is not a secret (Ollama ignores it) and is set in this process only.
LOCAL_TIMEOUT_SECONDS = "900"
LOCAL_DUMMY_KEY = "ollama"
# Owner decision 2026-12-24: qwen3:4b here is the thinking-only 2507 build. Its thinking cannot be switched off
# (Ollama's think=false only moves the thinking into the answer), and no call finished in 900 s on this CPU. It
# stays in the plan as incomplete; the non-thinking sibling qwen3:4b-instruct-2507 runs as a separate,
# clearly labelled substitute.
SUBSTITUTES = {"ollama-qwen3-4b-instruct-16k": "substitute for qwen3:4b (thinking-only, not feasible on this CPU): "
                                               "the non-thinking sibling qwen3:4b-instruct-2507, a different model"}
# Why a model with no stop.json is incomplete (shown in SUMMARY.md).
INCOMPLETE_WHY = {
    "ollama-qwen3-4b-16k": "not feasible on this CPU: thinking-only qwen3:4b, no call finished within 900 s (H2-01 "
                           "infrastructure failure); thinking cannot be switched off. Substitute: "
                           "ollama-qwen3-4b-instruct-16k.",
    "ollama-llama3.2-3b-16k": "F2-A not run: local runs were H2 then F1, F2-A only if time allowed.",
    "ollama-qwen3-4b-instruct-16k": "F2-A not run: local runs were H2 then F1, F2-A only if time allowed.",
}
MAX_INFRA_IN_A_ROW = 3


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hashes_ok() -> str | None:
    """None when H2, F1 and F2 match eval/bench72.sha256, else the reason."""
    for line in HASHES.read_text(encoding="utf-8").splitlines():
        want, name = line.split()
        got = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if got != want:
            return f"{name} changed: {got} != sealed {want}"
    return None


def tickets(set_name: str) -> list[dict]:
    import yaml
    if set_name in ("h2", "f1"):
        f = "hard_set.yaml" if set_name == "h2" else "fresh_set.yaml"
        return yaml.safe_load((ROOT / "data" / f).read_text(encoding="utf-8"))["tickets"]
    d = yaml.safe_load((ROOT / "data" / "f2_set.yaml").read_text(encoding="utf-8"))
    ids = d["batches"]["A" if set_name == "f2a" else "B"]
    return [t for t in d["tickets"] if t["id"] in ids]


def injectors(set_name: str) -> dict:
    import hard_set_run as H
    if set_name == "h2":
        H.use_set("hard")
        return H.load_injectors()
    if set_name == "f1":
        H.use_set("fresh")
        return H.load_fresh_injectors()
    import f2_inject
    return {t["id"]: f2_inject.injector(t["scenario"]) for t in tickets(set_name)}


def folder(model: str, set_name: str) -> Path:
    return OUT / model / set_name


def prior_rows(model: str, set_name: str) -> dict:
    """{id: row} of the earlier sealed run of this model on this set (run 1, baseline, status ok), else {}."""
    f = PRIOR.get((model, set_name))
    if not f:
        return {}
    ok = {}
    for line in (ROOT / f).read_text(encoding="utf-8").splitlines():
        r = json.loads(line) if line.strip() else {}
        if r.get("run") == 1 and r.get("status") == "ok" and r.get("variant") in (None, "baseline"):
            ok[r["id"]] = r
    return ok


def scored_ids(model: str, set_name: str) -> set[str]:
    d = folder(model, set_name)
    here = {p.stem for p in d.glob("*.json") if not p.name.endswith(".infra.json")} if d.exists() else set()
    return here | set(prior_rows(model, set_name))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, path)  # atomic: a crash leaves the old file or the new one, never half of one


def stop_info(model: str) -> dict | None:
    p = OUT / model / "stop.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def next_reset(provider: str) -> str:
    """When a daily free quota resets: 00:00 UTC for Groq, OpenRouter and Requesty; midnight Pacific for Gemini."""
    t = datetime.now(timezone.utc)
    if provider == "gemini":
        pt = t - timedelta(hours=8)
        r = (pt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=8)
    else:
        r = (t + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return r.isoformat(timespec="seconds")


def is_daily(msg: str) -> bool:
    m = msg.lower()
    return any(s in m for s in ("daily", "per day", "free-models-per-day", "quota", "tokens per day", "tpd",
                                "requests per day", "rpd", "insufficient credits", "exhausted"))


def is_auth(msg: str) -> bool:
    """The key or account is refused (401 / 403): no later ticket can pass, so the model stops at once."""
    m = msg.lower()
    return any(s in m for s in ("permissiondenied", "authenticationerror", "error code: 401", "error code: 403",
                                "invalid authorization", "invalid api key"))


# ------------------------------------------------------------------ state files

def state(plan=PLAN) -> dict:
    s = {"updated_at": now(), "hashes": HASHES.read_text(encoding="utf-8").splitlines(), "models": {}}
    for model, sets in plan:
        m = {"stop": stop_info(model), "sets": {}}
        for set_name in sets:
            ids = [t["id"] for t in tickets(set_name)]
            done = scored_ids(model, set_name)
            failed = {}
            for i in ids:
                p = folder(model, set_name) / f"{i}.infra.json"
                if i not in done and p.exists():
                    r = json.loads(p.read_text(encoding="utf-8"))
                    failed[i] = {"reason": r.get("infra_error"), "time": r.get("finished_at")}
            m["sets"][set_name] = {"total": len(ids), "done": sorted(done & set(ids)), "failed_infra": failed,
                                   "not_run": [i for i in ids if i not in done and i not in failed]}
        s["models"][model] = m
    return s


NOTES = OUT / "notes.json"  # free-text notes for RESUME.md (e.g. a model skipped and why)
FIRST: dict[str, list[str]] = {}  # model -> outcomes of its first EARLY tickets in this run


def note(text: str) -> None:
    """Append one dated line to notes.json (stops, retries, restarts)."""
    notes = json.loads(NOTES.read_text(encoding="utf-8")) if NOTES.exists() else []
    notes.append(f"{now()} {text}")
    write_json(NOTES, notes)


def write_state(plan=PLAN) -> dict:
    s = state(plan)
    notes = json.loads(NOTES.read_text(encoding="utf-8")) if NOTES.exists() else []
    s["notes"] = notes
    write_json(OUT / "STATE.json", s)
    lines = ["# bench72: where the run stands", "", f"Updated {s['updated_at']} (UTC).", ""]
    left_any = False
    for model, m in s["models"].items():
        lines.append(f"## {model}")
        st = m["stop"]
        if st:
            lines.append(f"- STOPPED {st['time']} at {st['set']} {st['ticket']}: {st['reason']}")
            lines.append(f"- limit resets about {st.get('resets_at') or 'unknown'} (UTC); resume after that"
                         + (" (a refused key does not reset by itself: fix the key or account first)."
                            if is_auth(st["reason"]) else "."))
        for set_name, x in m["sets"].items():
            left = len(x["failed_infra"]) + len(x["not_run"])
            left_any |= left > 0
            lines.append(f"- {set_name}: {len(x['done'])}/{x['total']} scored, {len(x['failed_infra'])} infra-failed"
                         f" (retried on resume), {len(x['not_run'])} not run")
        lines.append("")
    lines += ["## Resume", "", "Scored tickets are never run again; only failed and not-run ones are tried.",
              "A model's stop.json is cleared by --resume once its reset time has passed.", "",
              "    docker compose up -d", "    venv/Scripts/python.exe scripts/bench72.py --resume", "",
              "One model or set only: add `--models <name>` and/or `--sets h2 f1 f2a f2b`."]
    if notes:
        lines += ["", "## Notes", "", *[f"- {n}" for n in notes]]
    if not left_any:
        lines += ["", "Everything in the plan is scored."]
    (OUT / "RESUME.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return s


# ------------------------------------------------------------------ run

async def run_model_set(model_name: str, set_name: str, a, toolbox, admin) -> str:
    """_run_model_set with LLM_TIMEOUT_SECONDS = LOCAL_TIMEOUT_SECONDS for a local (Ollama) model, restored after."""
    from agent import models
    local = models.resolve(model_name).provider == "ollama"
    prev = os.environ.get("LLM_TIMEOUT_SECONDS")
    if local:
        os.environ["LLM_TIMEOUT_SECONDS"] = LOCAL_TIMEOUT_SECONDS
    try:
        return await _run_model_set(model_name, set_name, a, toolbox, admin)
    finally:
        if local:
            if prev is None:
                os.environ.pop("LLM_TIMEOUT_SECONDS", None)
            else:
                os.environ["LLM_TIMEOUT_SECONDS"] = prev


async def _run_model_set(model_name: str, set_name: str, a, toolbox, admin) -> str:
    """Run what is left of one model on one set. Returns "done", "stopped: ..." or "refused: ...". """
    from agent import keys as keyring, llm, models
    from agent.loop import Ticket, diagnose
    from eval.scoring import score
    import hard_set_run as H

    spec = models.resolve(model_name)
    local = spec.provider == "ollama"
    if local:
        os.environ[spec.api_key_env] = LOCAL_DUMMY_KEY
    one_key = dataclasses.replace(spec, free=True)  # first key only, for every provider (no rotation)
    inj = injectors(set_name)
    ts = [t for t in tickets(set_name) if not a.ids or t["id"] in a.ids]
    done = scored_ids(model_name, set_name)
    pending = [t for t in ts if t["id"] not in done]
    print(f"[{model_name} / {set_name}] {len(pending)} to do of {len(ts)}", flush=True)
    if not pending:
        return "done"
    missing = [t["id"] for t in pending if t["id"] not in inj]
    if missing:
        return f"refused: no injector for {missing}"
    write_json(OUT / model_name / "settings.json", {
        "model": spec.model, "name": spec.name, "provider": spec.provider, "base_url": spec.base_url,
        "temperature": spec.temperature, "max_output_tokens": spec.max_output_tokens,
        "max_tokens_param": spec.max_tokens_param, "free": spec.free,
        "keys": "first key of " + spec.api_key_env + " only",
        "flags": H.variant_flags("baseline"), "llm_timeout_seconds": LOCAL_TIMEOUT_SECONDS if local else os.environ.get("LLM_TIMEOUT_SECONDS", "120"),
        "pause_seconds": PAUSE.get(spec.provider, 5.0), "runs": 1, "seed": None,
        **({"num_ctx": 16384, "ollama_model": f"{spec.model} (copy with num_ctx 16384: scripts/ollama/"
                                              f"{spec.model}.Modelfile)",
            "api_key": "dummy value set in this process only (Ollama needs no key)"}
           if spec.provider == "ollama" else {}),
        **({"substitute": SUBSTITUTES[model_name]} if model_name in SUBSTITUTES else {}),
        "note": "settings are the registry's (data/models.yaml): the runner default is temperature 0 and 2048 "
                "output tokens; reasoning models are registered with the provider default temperature and 8192"})
    # The OpenAI client is built lazily at the first call (agent/keys.py), so the local timeout must stay set for
    # the whole local run; run_model_set() puts the earlier value back when it returns.
    client = llm.make_client(one_key, keyring.KeyState(ROOT / "data" / f"key_state_{spec.provider}.json"))
    price = H.price_of(spec.provider, spec.model)
    in_a_row = 0
    first = FIRST.setdefault(model_name, [])  # outcomes of this model's first tickets in this run
    for t in pending:
        if H.free_gb() < H.MIN_FREE_GB:
            return f"stopped: free memory {H.free_gb():.2f} GB before {t['id']} (not a model limit; resume)"
        if a.until and now() >= a.until:
            return f"stopped: deadline {a.until} before {t['id']} (resume later)"
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        base = {"bench": "bench72", "set": set_name, "id": t["id"], "title": t["ticket"]["title"],
                "expected_verdict": t["expected_verdict"], "type": t.get("type"), "shape": t.get("shape"),
                "model": spec.model, "model_name": spec.name, "provider": spec.provider, "run": 1, "today": today}
        d = folder(model_name, set_name)
        d.mkdir(parents=True, exist_ok=True)
        for attempt in range(RETRIES + 1):
            write_json(IN_PROGRESS, {"model": model_name, "set": set_name, "id": t["id"]})
            out, daily = None, None
            try:
                inj[t["id"]].inject(admin)
                tk = t["ticket"]
                out = await diagnose(Ticket(tk["title"], tk["body"], tk.get("reporter")), toolbox, client=client,
                                     model=spec)
            except llm.DailyLimitReached as e:
                daily = f"daily limit: {str(e)[:200]}"
            except Exception as e:  # noqa: BLE001  (anything else is infrastructure, never a verdict)
                out = {"infra_error": f"{type(e).__name__}: {str(e)[:200]}"}
            finally:
                inj[t["id"]].reset(admin)
                IN_PROGRESS.unlink(missing_ok=True)
            err = daily or (out or {}).get("infra_error")
            if not err:
                break
            write_json(d / f"{t['id']}.infra.json", {**base, "status": "infra_error", "infra_error": err,
                                                     "attempts": attempt + 1,
                                                     "tokens": (out or {}).get("tokens"),
                                                     "seconds": (out or {}).get("seconds"), "finished_at": now()})
            print(f"  {t['id']}: INFRA (attempt {attempt + 1}) {err[:150]}", flush=True)
            if daily or is_daily(err) or is_auth(err):
                break  # a quota or a refused key: no retry, the model stops below
            if attempt < RETRIES:
                if a.until and now() >= a.until:
                    break
                note(f"{model_name} {set_name} {t['id']}: infrastructure failure ({err[:120]}); retry "
                     f"{attempt + 1} of {RETRIES} after {RETRY_PAUSE[attempt]:.0f} s")
                time.sleep(RETRY_PAUSE[attempt])
        if err:
            in_a_row += 1
            if len(first) < EARLY:
                first.append("infra")
            why = None
            if daily or is_daily(err) or is_auth(err):
                why = daily or err
            elif len(first) == EARLY and first.count("infra") == EARLY and in_a_row >= EARLY:
                why = f"early stop: the first {EARLY} tickets all ended as infrastructure failures; last: {err}"
            elif in_a_row >= MAX_INFRA_IN_A_ROW:
                why = f"{in_a_row} infrastructure failures in a row (each retried up to {RETRIES} times); last: {err}"
            if why:
                write_json(OUT / model_name / "stop.json", {"time": now(), "set": set_name, "ticket": t["id"],
                                                            "reason": why[:300],
                                                            "resets_at": next_reset(spec.provider)})
                write_state()
                return f"stopped: {why[:200]}"
        else:
            in_a_row = 0
            full = out.pop("trace_full", None)
            row = {**base, **out, "status": "ok", "finished_at": now(), "attempts": attempt + 1}
            row["score"] = score(t, out)
            row["cost_usd"] = H.cost_usd(out.get("tokens") or {}, price)
            if full is not None:
                with gzip.open(d / f"{t['id']}.full.json.gz", "wt", encoding="utf-8") as f:
                    json.dump(full, f, default=str)
            write_json(d / f"{t['id']}.json", row)
            (d / f"{t['id']}.infra.json").unlink(missing_ok=True)
            print(f"  {t['id']}: {out.get('verdict')} correct={row['score'].get('correct')} "
                  f"tools={len(out.get('tool_calls') or [])} tokens={(out.get('tokens') or {}).get('total')} "
                  f"{out.get('seconds')}s", flush=True)
            if len(first) < EARLY:
                first.append("zero" if not out.get("tool_calls") else "tools")
                if len(first) == EARLY and first.count("zero") == EARLY:
                    why = f"early stop: the first {EARLY} tickets all ended with zero tool calls"
                    note(f"{model_name}: {why} (stopped at {set_name} {t['id']}).")
                    write_json(OUT / model_name / "stop.json", {"time": now(), "set": set_name, "ticket": t["id"],
                                                                "reason": why, "resets_at": None})
                    write_state()
                    return f"stopped: {why}"
        write_state()
        time.sleep(PAUSE.get(spec.provider, 5.0))
    return "done"


async def run(a) -> int:
    from agent.toolbox import MCPToolBox
    from odoo_admin import Admin
    import hard_set_run as H

    os.environ.update(H.variant_flags("baseline"))  # before the MCP subprocess starts: it inherits them
    os.environ["EVAL_RUN"] = "1"
    admin = Admin()
    if IN_PROGRESS.exists():  # a killed run left a fault in place
        left = json.loads(IN_PROGRESS.read_text(encoding="utf-8"))
        injectors(left["set"])[left["id"]].reset(admin)
        IN_PROGRESS.unlink()
        print(f"reset {left}, left injected by an earlier run")
    plan = [(m, s) for m, s in PLAN if not a.models or m in a.models]
    async with MCPToolBox() as toolbox:
        for model, sets in plan:
            st = stop_info(model)
            if st:
                if a.resume and not is_auth(st["reason"]) and st.get("resets_at") and now() >= st["resets_at"]:
                    (OUT / model / "stop.json").unlink()
                elif a.resume and a.retry_refused and is_auth(st["reason"]):
                    (OUT / model / "stop.json").unlink()
                else:
                    print(f"[{model}] skipped: stopped {st['time']} ({st['reason'][:120]}); resets {st['resets_at']}")
                    continue
            for set_name in sets:
                if a.sets and set_name not in a.sets:
                    continue
                why = hashes_ok()
                if why:
                    print(f"REFUSED before {model}/{set_name}: {why}")
                    return 2
                res = await run_model_set(model, set_name, a, toolbox, admin)
                why = hashes_ok()
                print(f"[{model} / {set_name}] {res}; hashes after: {'OK' if not why else why}", flush=True)
                write_state()
                if why:
                    return 2
                if res.startswith(("stopped: free memory", "stopped: deadline", "refused")):
                    return 1
                if res.startswith("stopped"):
                    note(f"{model}: {res[:250]}")
                    break  # this model is done for now; next model
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--resume", action="store_true",
                   help="continue: skip scored tickets, retry failed and not-run ones, clear a stop past its reset")
    p.add_argument("--retry-refused", action="store_true",
                   help="with --resume: also clear a stop caused by a refused key (after the key was fixed)")
    p.add_argument("--models", nargs="*", help="only these registry names (default: the whole PLAN, in order)")
    p.add_argument("--sets", nargs="*", choices=SETS)
    p.add_argument("--ids", nargs="*", help="only these ticket ids")
    p.add_argument("--until", help="ISO time (UTC, e.g. 2026-12-25T06:00:00+00:00): start no ticket or retry after it")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--state-only", action="store_true")
    a = p.parse_args()
    why = hashes_ok()
    print("hashes:", "OK (H2, F1, F2 match eval/bench72.sha256)" if not why else why)
    if why:
        return 2
    if a.state_only or a.dry_run:
        s = write_state()
        for m, x in s["models"].items():
            print(m, {k: f"{len(v['done'])}/{v['total']}" for k, v in x["sets"].items()}, "STOP" if x["stop"] else "")
        return 0
    import anyio
    try:
        return anyio.run(run, a)
    except KeyboardInterrupt:
        print("stopped (Ctrl+C); the current fault was reset")
        write_state()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
