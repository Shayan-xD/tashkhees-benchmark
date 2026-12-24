"""Evaluate the agent on the DEV set (data/faults.yaml) or the HELD-OUT set
(data/heldout.yaml). One set per invocation, so their numbers never mix.

    python eval/run_eval.py --set dev --models openai/gpt-oss-120b openai/gpt-oss-20b --runs 3
    python eval/run_eval.py --set heldout --models openai/gpt-oss-120b openai/gpt-oss-20b --runs 1
    python eval/run_eval.py --set dev ... --estimate-only     # token estimate, no run
    python eval/run_eval.py --set dev --models gpt-5.6-luna,claude-haiku-5-5   # names from data/models.yaml

--models takes registry short names (data/models.yaml) or model ids, separated by spaces or
commas; a model whose key variable is not set in .env is skipped with a message. Results are
stored under the model id, so earlier runs are reused. For a budgeted multi-model comparison
use python -m eval.compare (docs/MODELS.md).

Resumable: every finished ticket is appended to eval/results/<set>/<model>.jsonl
and skipped next time (--fresh starts over). Infrastructure errors (rate limits,
API/MCP failures) are recorded, excluded from all metrics, and re-run on resume.
A daily / quota-exhausted error stops the run at once (exit code 3).

Outputs:
    eval/results/<set>/<model>.jsonl     one row per finished (run, ticket)
    eval/results/<set>/<model>.json      latest rows + aggregate
    eval/results/<set>/summary.md        per-ticket aggregates per model
    eval/transcripts/<set>/<model>/run<k>_<id>.md   readable transcript per ticket
    eval/results/<set>/<model>.full.jsonl.gz   full record per run: untruncated tool results, flags (fullsave.py)
Admin credentials are used only for fault injection (scripts/); the agent itself
uses the read-only MCP tools.
"""
import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import anyio
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from agent import llm, models as model_registry  # noqa: E402
from agent.loop import Ticket, diagnose  # noqa: E402
from eval.scoring import score  # noqa: E402

EVAL_DIR = ROOT / "eval"
os.environ["EVAL_RUN"] = "1"  # D26 held-out guard: diagnose() refuses site notes in an evaluation run
SETS = {"dev": "faults.yaml", "heldout": "heldout.yaml", "heldout2": "heldout2.yaml",  # held-out sets: never for tuning
        "modules": "heldout_modules.yaml"}
DEFAULT_TOKENS_PER_TICKET = 12000
DEFAULT_DAILY_LIMIT = 200000


def slug(model: str) -> str:
    return model.replace("/", "_").replace(":", "_")


def load_cases(set_name: str) -> list[dict]:
    """Agent evaluation cases. Entries marked `agent_eval: false` (the scenario catalogue in
    faults.yaml, used for classifier data) are not part of the agent's evaluation; the
    "catalogue" set (eval.compare only) is exactly those entries."""
    if set_name == "catalogue":
        cases = yaml.safe_load((ROOT / "data" / SETS["dev"]).read_text(encoding="utf-8"))
        return [c for c in cases if not c.get("agent_eval", True)]
    cases = yaml.safe_load((ROOT / "data" / SETS[set_name]).read_text(encoding="utf-8"))
    return [c for c in cases if c.get("agent_eval", True)]


# ------------------------------------------------------------------ result store (resumable)

def append_row(path: Path, row: dict) -> None:
    """The slim row to <model>.jsonl; with the full trace, the full record also to <model>.full.jsonl.gz
    (eval/fullsave.py). A row without a trace (e.g. a daily-limit stop) is saved slim only."""
    from eval import fullsave
    path.parent.mkdir(parents=True, exist_ok=True)
    if "trace_full" in row:
        row = dict(row)
        fullsave.save(path, {k: v for k, v in row.items() if k != "trace_full"}, row.pop("trace_full"))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_rows(path: Path) -> list[dict]:
    """Latest row per (run, ticket id); a later successful rerun replaces an infra error."""
    latest: dict = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                latest[(r["run"], str(r["id"]))] = r
    return list(latest.values())


def pending(cases: list[dict], runs: int, rows: list[dict]) -> list[tuple[int, dict]]:
    done = {(r["run"], str(r["id"])) for r in rows if r.get("status", "ok") == "ok"}
    return [(k, c) for k in range(1, runs + 1) for c in cases if (k, str(c["id"])) not in done]


def history() -> list[dict]:
    """All successful rows ever recorded (any set), for token estimates."""
    rows = []
    for p in (EVAL_DIR / "results").glob("*/*.jsonl"):
        rows += [r for r in load_rows(p) if r.get("status", "ok") == "ok"]
    for p in (EVAL_DIR / "archive").glob("*/*.json"):
        data = json.loads(p.read_text(encoding="utf-8"))
        rows += [{"model": data.get("model"), **c} for c in data.get("cases", [])]
    return [r for r in rows if r.get("tokens")]


def estimate_tokens(model: str, case_ids: list, hist: list[dict]) -> int:
    """Sum of expected tokens: per-ticket average for this model, else for any model,
    else this model's average, else the global average, else a default."""
    def avg(rs):
        return sum(r["tokens"]["total"] for r in rs) / len(rs) if rs else None

    model_avg, global_avg = avg([r for r in hist if r["model"] == model]), avg(hist)
    total = 0.0
    for cid in case_ids:
        same = [r for r in hist if str(r["id"]) == str(cid)]
        total += (avg([r for r in same if r["model"] == model]) or avg(same) or model_avg
                  or global_avg or DEFAULT_TOKENS_PER_TICKET)
    return round(total)


# ------------------------------------------------------------------ reports

def aggregate(rows: list[dict]) -> dict:
    ok = [r for r in rows if r.get("status", "ok") == "ok"]
    n = len(ok)
    return {
        "runs": n,
        "infra_errors": len(rows) - n,
        "correct": sum(r["score"]["correct"] for r in ok),
        "confident_wrong": sum(r["score"]["confident_wrong"] for r in ok),
        "not_sure": sum(r["score"]["abstained"] for r in ok),
        "right_evidence": sum(r["score"]["right_evidence"] for r in ok),
        "avg_tokens": round(sum(r["tokens"]["total"] for r in ok) / n) if n else 0,
        "avg_seconds": round(sum(r["seconds"] for r in ok) / n, 1) if n else 0,
        "avg_seconds_excl_waits": round(sum(r["seconds_excluding_waits"] for r in ok) / n, 1) if n else 0,
        "avg_tool_calls": round(sum(len(r["tool_calls"]) for r in ok) / n, 1) if n else 0,
        "verdicts": sorted({r["verdict"] for r in ok}),
    }


def write_summary(set_name: str, rows_by_model: dict[str, list[dict]], meta: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"# Evaluation: {set_name.upper()} set", "",
             f"Updated: {meta['run_at']} | base URL: {meta['base_url']} | planned runs per ticket: {meta['runs']}",
             "",
             "- **Correct** (primary, strict): verdict matches ground truth and the cause has the expected keywords.",
             "- **Right evidence** (secondary): the verified cited quotes contain the key fact, whatever the verdict.",
             "- **Confident-wrong**: not correct, verdict is not 'not sure', confidence high.",
             "- **Infra errors** (rate limits, API/MCP failures) are NOT model verdicts: excluded from every "
             "count above and re-run on resume. Counts are out of valid runs.", ""]
    for model, rows in rows_by_model.items():
        tot = aggregate(rows)
        lines += [f"## `{model}`", "",
                  f"Valid runs: {tot['runs']} | correct {tot['correct']}/{tot['runs']} | right evidence "
                  f"{tot['right_evidence']}/{tot['runs']} | confident-wrong {tot['confident_wrong']} | not sure "
                  f"{tot['not_sure']} | infra errors {tot['infra_errors']} | avg tokens {tot['avg_tokens']} "
                  f"| avg seconds {tot['avg_seconds']}", "",
                  "| Ticket | Expected | Valid runs | Correct | Right evidence | Confident-wrong | Not sure "
                  "| Infra errors | Verdicts seen | Avg tokens | Avg sec | Avg sec excl. 429 waits | Avg tool calls |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for cid in dict.fromkeys(str(r["id"]) for r in sorted(rows, key=lambda r: str(r["id"]))):
            rs = [r for r in rows if str(r["id"]) == cid]
            a = aggregate(rs)
            lines.append(f"| {cid}. {rs[0]['title']} | {rs[0]['expected_verdict']} | {a['runs']} "
                         f"| {a['correct']}/{a['runs']} | {a['right_evidence']}/{a['runs']} | {a['confident_wrong']} "
                         f"| {a['not_sure']} | {a['infra_errors']} | {', '.join(a['verdicts']) or '-'} "
                         f"| {a['avg_tokens']} | {a['avg_seconds']} | {a['avg_seconds_excl_waits']} "
                         f"| {a['avg_tool_calls']} |")
        lines.append("")
    path = out_dir / "summary.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_transcript(path: Path, set_name: str, case: dict, row: dict) -> None:
    t, s = case["ticket"], row["score"]
    L = [f"# {set_name} / `{row['model']}` / run {row['run']} / ticket {case['id']}", "",
         f"**Ticket:** {t['title']}  ", f"**Reporter:** {t.get('reporter')} | **Language:** {t.get('language')}", "",
         "> " + t["body"].strip().replace("\n", "\n> "), "",
         f"**Expected:** {case['expected_verdict']} - {case['expected_cause'].strip()}", ""]
    if row.get("status") == "infra_error":
        L += [f"## INFRASTRUCTURE ERROR (not a model verdict; excluded from metrics)", "",
              f"- {row.get('infra_error')}", ""]
    else:
        L += [f"## Result: {row['verdict']} ({row['confidence'] or 'no confidence'})", "",
              f"- Correct: **{'yes' if s['correct'] else 'NO'}** ({s['reason']})",
              f"- Right evidence found: {'yes' if s['right_evidence'] else 'no'}",
              f"- Confident-wrong: {'yes' if s['confident_wrong'] else 'no'}"]
    L += [f"- Cause: {row.get('cause') or '-'}", f"- Suggested fix: {row.get('suggested_fix') or '-'}",
          f"- Tokens: {row['tokens']['total']} | LLM calls: {row.get('llm_calls')} | seconds: {row['seconds']} "
          f"(excl. 429 waits {row['seconds_excluding_waits']})", "",
          "## Cited evidence (verified)", ""]
    L += [f"- [{e['ref']}] `{e['tool']}`: `{e['quote']}` - {e.get('why', '')}" for e in row["evidence"]] or ["- none"]
    if row["rejected_evidence"]:
        L += ["", "## Rejected evidence (failed verification)", ""]
        L += [f"- {e.get('ref', '?')}: `{e.get('quote', e.get('item', ''))}` - {e['reason']}"
              for e in row["rejected_evidence"]]
    L += ["", "## Tool calls", ""]
    for c in row["trace_full"]:
        L += [f"### {c['ref']} `{c['tool']}` {'' if c['ok'] else '(ERROR)'}", "",
              f"Args: `{json.dumps(c['args'], ensure_ascii=False)}` | {c['secs']}s", "",
              "```json", c["result"], "```", ""]
    if not row["trace_full"]:
        L += ["(no tool calls)", ""]
    L += ["## Model's final answer (before verification)", "", "```json",
          json.dumps(row.get("raw_answer"), indent=2, ensure_ascii=False), "```", ""]
    if row["notes"]:
        L += ["## Notes", ""] + [f"- {n}" for n in row["notes"]] + [""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def write_outputs(set_name: str, models: list[str], meta: dict) -> Path:
    out_dir = EVAL_DIR / "results" / set_name
    rows_by_model = {}
    for model in models:
        rows = sorted(load_rows(out_dir / f"{slug(model)}.jsonl"), key=lambda r: (r["run"], str(r["id"])))
        rows_by_model[model] = rows
        (out_dir / f"{slug(model)}.json").write_text(json.dumps(
            {**meta, "model": model, "summary": aggregate(rows), "cases": rows}, indent=2, ensure_ascii=False),
            encoding="utf-8")
    return write_summary(set_name, rows_by_model, meta, out_dir)


# ------------------------------------------------------------------ running

def archive_log() -> str | None:
    """Start with an empty Odoo log so earlier runs can't contradict the injected scenario.
    The old log is kept in odoo/logs/archive/."""
    from mcp_server.logs import log_path

    path = Path(log_path())
    if not path.exists() or path.stat().st_size == 0:
        return None
    archive = path.parent / "archive" / f"odoo-{datetime.now():%Y%m%d-%H%M%S}.log"
    archive.parent.mkdir(exist_ok=True)
    shutil.copy2(path, archive)
    with open(path, "r+b") as f:  # Odoo appends, so truncating in place is safe
        f.truncate(0)
    return str(archive.relative_to(ROOT))


def print_estimate(set_name: str, todo: dict[str, list], daily_limit: int) -> None:
    hist = history()
    print(f"Token estimate for pending {set_name} runs (daily limit per model: {daily_limit:,}; "
          "tokens already used today are not known here):")
    for model, items in todo.items():
        est = estimate_tokens(model, [c["id"] for _, c in items], hist)
        flag = "fits" if est <= daily_limit else f"EXCEEDS by {est - daily_limit:,}"
        print(f"  {model}: {len(items)} pending runs, ~{est:,} tokens ({flag})")


def fault_registry(F, set_name: str) -> dict:
    return {"dev": F.FAULTS, "heldout": F.HELDOUT, "heldout2": getattr(F, "HELDOUT2", {}),
            "modules": getattr(F, "HELDOUT_MODULES", {}),
            "catalogue": getattr(F, "CATALOGUE", {})}[set_name]


async def run_pending(set_name: str, todo: dict[str, list], pause: float) -> str | None:
    """Run all pending (run, case) pairs. Returns a stop reason if a daily limit was hit."""
    import inject_faults as F
    from odoo_admin import Admin

    from agent.toolbox import MCPToolBox

    registry = fault_registry(F, set_name)
    admin = Admin()
    try:
        async with MCPToolBox() as toolbox:
            for model, items in todo.items():
                store = EVAL_DIR / "results" / set_name / f"{slug(model)}.jsonl"
                for k, case in items:
                    F.reset_all(admin)
                    registry[case["id"]].inject(admin)
                    t = case["ticket"]
                    base = {"set": set_name, "run": k, "id": case["id"], "fault_id": case["fault_id"],
                            "title": t["title"], "language": t.get("language", "en"),
                            "expected_verdict": case["expected_verdict"], "model": model}
                    print(f"[{set_name} {model} run {k}] {case['id']}: {t['title']} ...", flush=True)
                    try:
                        out = await diagnose(Ticket(t["title"], t["body"], t.get("reporter")), toolbox, model=model)
                    except llm.DailyLimitReached as e:
                        append_row(store, {**base, "status": "infra_error", "infra_error": f"daily limit: {e}",
                                           "score": None, "tokens": {"total": 0}})
                        return f"{model}: daily limit reached ({str(e)[:160]})"
                    finally:
                        registry[case["id"]].reset(admin)
                    row = {**base, **out, "status": "infra_error" if out["infra_error"] else "ok"}
                    row["score"] = score(case, out) if row["status"] == "ok" else None
                    write_transcript(EVAL_DIR / "transcripts" / set_name / slug(model) / f"run{k}_{case['id']}.md",
                                     set_name, case, row)
                    append_row(store, row)  # also writes the full record (eval/fullsave.py)
                    if row["status"] == "ok":
                        s = row["score"]
                        print(f"    -> {out['verdict']} ({out['confidence'] or 'no confidence'}) correct={s['correct']} "
                              f"evidence={s['right_evidence']} tools={len(out['tool_calls'])} "
                              f"tokens={out['tokens']['total']} {out['seconds']}s", flush=True)
                    else:
                        print(f"    -> INFRA ERROR (excluded): {out['infra_error'][:160]}", flush=True)
                    time.sleep(pause)  # spread load for free-tier token-per-minute limits
    finally:
        F.reset_all(admin)
    return None


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--set", choices=sorted(SETS), required=True)
    p.add_argument("--models", nargs="+", default=None,
                   help="registry names (data/models.yaml) or model ids, spaces or commas; default: GROQ_MODEL")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--cases", nargs="*", help="subset of case ids")
    p.add_argument("--pause", type=float, default=10.0, help="seconds between tickets")
    p.add_argument("--fresh", action="store_true", help="discard stored rows for these models and start over")
    p.add_argument("--estimate-only", action="store_true", help="print the token estimate and exit")
    p.add_argument("--keep-log", action="store_true", help="do not archive/clear odoo.log first")
    a = p.parse_args()

    cases = load_cases(a.set)
    if a.cases:
        cases = [c for c in cases if str(c["id"]) in a.cases]
    names = model_registry.split_names(a.models) or [llm.model_name()]
    specs = model_registry.available(names)  # entries without a key are skipped with a message
    if not specs:
        print("no model to run: every requested model is missing its API key in .env")
        return 2
    models = list(dict.fromkeys(s.model for s in specs))
    out_dir = EVAL_DIR / "results" / a.set
    if a.fresh and not a.estimate_only:
        for m in models:
            (out_dir / f"{slug(m)}.jsonl").unlink(missing_ok=True)
    todo = {m: pending(cases, a.runs, load_rows(out_dir / f"{slug(m)}.jsonl")) for m in models}
    print_estimate(a.set, todo, int(os.getenv("LLM_DAILY_TOKEN_LIMIT", DEFAULT_DAILY_LIMIT)))
    if a.estimate_only or not any(todo.values()):
        print("nothing to run" if not any(todo.values()) else "(estimate only)")
        return 0

    if not a.keep_log and (archived := archive_log()):
        print(f"previous Odoo log archived to {archived}")
    stop = anyio.run(run_pending, a.set, todo, a.pause)
    meta = {"set": a.set, "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "base_url": ", ".join(dict.fromkeys(s.base_url for s in specs)), "runs": a.runs}
    summary = write_outputs(a.set, models, meta)
    if stop:
        print(f"\nSTOPPED: {stop}\nResume later with the same command; finished runs are skipped.")
    print(f"\n{summary.relative_to(ROOT)}")
    return 3 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
