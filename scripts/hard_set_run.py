"""Hard-set baseline (Step 5): the CURRENT agent, every experimental flag off, once per approved ticket.

    python scripts/hard_set_run.py --dry-run                 # what would run; no Odoo, no model call
    python scripts/hard_set_run.py                           # run 1 (baseline), resumable
    python scripts/hard_set_run.py --run 2                   # run 2 on the noise list (8 tickets in the set file)

Per ticket: inject through that ticket's injector (scripts/hard_set_inject.py, written only after the tickets are
approved), run the agent once, reset the fault, append the row. Rows go to eval/results/hard/<model>.jsonl and the
full record (untruncated tool results, flags) to <model>.full.jsonl.gz (eval/fullsave.py).

Refuses to run unless data/hard_set.yaml exists and data/hard_set.sha256 holds its hash and is committed (the
sealed answers are fixed before any run). Stops cleanly, after resetting the fault, when:
- every key of the model has used --stop-per-key tokens today (UTC; a key at the line is set aside until the reset,
  in this harness's own key-state file, so the app's key state is not touched);
- free memory is under --min-free-gb;
- a daily-limit error comes back, or Ctrl+C.
A ticket injected by a run that was killed is reset first on the next start (eval/results/hard/in_progress.json).

--variant v2_1 | v2_1_check turns on DESIGN_V2_ENABLED (and AS_DESIGNED_CHECK_ENABLED); results go to
<model>.<variant>.jsonl so eval.hard_stats can pair them with the baseline's <model>.jsonl. Every row records its
variant and the value of every experimental flag.

--set fresh runs the sealed fresh set instead (data/fresh_set.yaml + data/fresh_set.sha256, same seal check; each
ticket's injector is its scenario in scripts/inject_faults.py; rows go to eval/results/fresh/):

    python scripts/hard_set_run.py --set fresh --dry-run
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

SET_FILE = ROOT / "data" / "hard_set.yaml"
HASH_FILE = ROOT / "data" / "hard_set.sha256"
OUT = ROOT / "eval" / "results" / "hard"
IN_PROGRESS = OUT / "in_progress.json"
EXPERIMENTAL_OFF = ("LENS_TOOL_ENABLED", "LENS_FACTS_ENABLED", "PENDING_CHECK_ENABLED", "DESIGN_V2_ENABLED",
                    "AS_DESIGNED_CHECK_ENABLED")
# --variant: which experimental flags are turned ON for the run; every other flag above is forced off.
VARIANTS = {"baseline": (), "v2_1": ("DESIGN_V2_ENABLED",),
            "v2_1_check": ("DESIGN_V2_ENABLED", "AS_DESIGNED_CHECK_ENABLED")}


# The agent code each variant's flags switch on. On a branch without it (main), a variant run would silently be the
# baseline under another name, so run() refuses it.
VARIANT_CODE = {"baseline": (), "v2_1": ("agent/design_v2.py",),
                "v2_1_check": ("agent/design_v2.py", "agent/as_designed.py")}


def variant_missing(variant: str, root: Path = ROOT) -> list[str]:
    """The agent files the variant needs that are not on this branch (empty: it can run)."""
    return [f for f in VARIANT_CODE[variant] if not (root / f).exists()]


def variant_flags(variant: str) -> dict[str, str]:
    """The value of every experimental flag for a variant ("true" for its own flags, "false" for the rest)."""
    on = VARIANTS[variant]
    return {k: "true" if k in on else "false" for k in EXPERIMENTAL_OFF}


def store_name(model_slug: str, variant: str, provider: str = "groq") -> str:
    """Results file: <model>.jsonl for the Groq baseline (as before), <model>.<variant>.jsonl for a variant; another
    provider is prefixed (openrouter__<model>...), since the same model id can be on two providers."""
    name = f"{model_slug}.jsonl" if variant == "baseline" else f"{model_slug}.{variant}.jsonl"
    return name if provider == "groq" else f"{provider}__{name}"


# Average tokens per ticket of the Groq gpt-oss-120b baseline (20 tickets, 2026-12-14), for the pre-run estimate.
EST_PROMPT_PER_TICKET, EST_COMPLETION_PER_TICKET = 25_000, 1_700
PKR_PER_USD = 280


def price_of(provider: str, model: str) -> tuple[float, float] | None:
    """(USD per 1M input, per 1M output) from data/pricing.yaml: the paid price, else the paid reference price."""
    import yaml
    d = yaml.safe_load((ROOT / "data" / "pricing.yaml").read_text(encoding="utf-8"))["models"]
    e = d.get(f"{provider}:{model}") or (d.get(model) if provider == "groq" else None) or {}
    ref = e.get("developer_tier_reference") or {}
    i = e.get("input_usd_per_million_tokens", ref.get("input_usd_per_million_tokens"))
    o = e.get("output_usd_per_million_tokens", ref.get("output_usd_per_million_tokens"))
    if i is None:
        i = ref.get("input_usd_per_million_tokens")
    if o is None:
        o = ref.get("output_usd_per_million_tokens")
    return (float(i), float(o)) if i is not None and o is not None else None


def cost_usd(tokens: dict, price: tuple[float, float] | None) -> float:
    if not price:
        return 0.0
    return int(tokens.get("prompt") or 0) / 1e6 * price[0] + int(tokens.get("completion") or 0) / 1e6 * price[1]


def resume_command(argv: list[str]) -> str:
    return "python scripts/hard_set_run.py " + " ".join(x for x in argv if x != "--dry-run")


def day_rows(model_slug: str, load_rows) -> list[dict]:
    """Rows of every variant's results file for this model, in BOTH sets (hard and fresh): the keys' daily token
    line counts them all. (Before 2026-12-15 only the current set's folder was read, so a fresh run after a hard run
    the same day went past the line.)"""
    folders = sorted({OUT, *(ROOT / "eval" / "results" / s for s in ("hard", "fresh"))})
    files = [f for d in folders for f in (d / f"{model_slug}.jsonl", *sorted(d.glob(f"{model_slug}.*.jsonl")))]
    return [r for f in files if f.exists() for r in load_rows(f)]
STOP_PER_KEY = 150_000
MIN_FREE_GB = 1.5


def free_gb() -> float:
    if os.name != "nt":
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30

    class _Mem(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                    ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
    m = _Mem()
    m.length = ctypes.sizeof(_Mem)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.avail / 2**30


def sealed_ok(set_file: Path = SET_FILE, hash_file: Path = HASH_FILE) -> str | None:
    """None when the set is sealed (hash matches and the hash file is committed), else the reason."""
    if not set_file.exists():
        return f"{set_file.name} does not exist (the tickets are not approved yet)"
    if not hash_file.exists():
        return f"{hash_file.name} does not exist: seal the set (commit its hash) before any run"
    want = hash_file.read_text(encoding="utf-8").split()[0].strip()
    if hashlib.sha256(set_file.read_bytes()).hexdigest() != want:
        return f"{set_file.name} changed after it was sealed"
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", str(hash_file)], cwd=ROOT,
                             capture_output=True).returncode == 0
    return None if tracked else f"{hash_file.name} is not committed"


def todo(tickets: list[dict], rows: list[dict], run: int, ids: list[str] | None) -> list[dict]:
    done = {str(r["id"]) for r in rows if r.get("run") == run and r.get("status") == "ok"}
    return [t for t in tickets if (not ids or str(t["id"]) in ids) and str(t["id"]) not in done]


def tokens_by_key_today(rows: list[dict], today: str) -> dict[str, int]:
    """Tokens per key label for rows finished today (UTC). A run that switched keys is counted on its last key."""
    out: dict[str, int] = {}
    for r in rows:
        if str(r.get("finished_at", ""))[:10] == today and r.get("key_label"):
            out[r["key_label"]] = out.get(r["key_label"], 0) + int((r.get("tokens") or {}).get("total") or 0)
    return out


def keys_at_line(used: dict[str, int], labels: list[str], line: int) -> list[str]:
    return [k for k in labels if used.get(k, 0) >= line]


def load_injectors() -> dict:
    try:
        import hard_set_inject  # written after the tickets are approved
    except ImportError:
        return {}
    return dict(getattr(hard_set_inject, "INJECTORS", {}))


class ScenarioInjector:
    """A fresh-set ticket's injector: its scenario's fault in scripts/inject_faults.py (inject / reset)."""

    def __init__(self, fault):
        self.fault = fault

    def inject(self, admin):
        self.fault.inject(admin)

    def reset(self, admin):
        self.fault.reset(admin)


def load_fresh_injectors() -> dict:
    """{ticket id: injector} for the fresh set: each ticket names its scenario (`scenario:`)."""
    import yaml

    import inject_faults as F
    every = {**{str(k): v for k, v in F.FAULTS.items()}, **F.VARIANTS, **F.HELDOUT,
             **{str(k): v for k, v in F.CATALOGUE.items()}, **F.HELDOUT2, **F.HELDOUT_MODULES}
    tickets = yaml.safe_load(SET_FILE.read_text(encoding="utf-8"))["tickets"]
    return {str(t["id"]): ScenarioInjector(every[str(t["scenario"])]) for t in tickets
            if str(t.get("scenario")) in every}


SETS = {"hard": ("hard_set.yaml", "hard_set.sha256", "hard", load_injectors),
        "fresh": ("fresh_set.yaml", "fresh_set.sha256", "fresh", load_fresh_injectors)}
LOAD_INJECTORS = load_injectors


def use_set(name: str) -> None:
    """Point the runner at one sealed set: its file, hash file, results folder and injectors."""
    global SET_FILE, HASH_FILE, OUT, IN_PROGRESS, LOAD_INJECTORS
    set_name, hash_name, out_dir, loader = SETS[name]
    SET_FILE, HASH_FILE = ROOT / "data" / set_name, ROOT / "data" / hash_name
    OUT = ROOT / "eval" / "results" / out_dir
    IN_PROGRESS, LOAD_INJECTORS = OUT / "in_progress.json", loader


async def run(a) -> str:
    import yaml

    from agent import keys as keyring, llm, models
    from agent.loop import Ticket, diagnose
    from eval.run_eval import append_row, load_rows, slug
    from eval.scoring import score

    missing_code = variant_missing(a.variant)
    if missing_code:
        return (f"refused: variant {a.variant} needs {missing_code}, which this branch does not have "
                f"(the design code is on eval/point2 and exp/combined only)")
    tickets = yaml.safe_load(SET_FILE.read_text(encoding="utf-8"))["tickets"]
    noise = [str(x) for x in (yaml.safe_load(SET_FILE.read_text(encoding="utf-8")).get("noise_ids") or [])]
    ids = a.ids or (noise if a.run == 2 else None)
    if a.run == 2 and not ids:
        return "run 2 needs the noise list (noise_ids in the set file, or --ids)"
    spec = models.resolve(a.model)
    if spec.provider != a.provider:
        return (f"refused: {a.model or 'the default model'} is a {spec.provider} entry in data/models.yaml; "
                f"use --provider {spec.provider}, or a {a.provider} entry (python -m agent.models)")
    store = OUT / store_name(slug(spec.model), a.variant, spec.provider)
    flags = variant_flags(a.variant)
    injectors = LOAD_INJECTORS()
    pending = todo(tickets, load_rows(store), a.run, ids)
    missing = [t["id"] for t in pending if t["id"] not in injectors]
    print(f"model {spec.model}; run {a.run}; {len(pending)} to do; without an injector: {missing or 'none'}")
    print(f"variant {a.variant}: flags on {list(VARIANTS[a.variant]) or 'none'}; results {store.relative_to(ROOT)}")
    price = price_of(spec.provider, spec.model)
    est = cost_usd({"prompt": EST_PROMPT_PER_TICKET * len(pending),
                    "completion": EST_COMPLETION_PER_TICKET * len(pending)}, price)
    paid = spec.provider != "groq" and not spec.free  # free models (models.yaml free: true) are never charged
    token_line = spec.provider == "groq"  # --stop-per-key is Groq's daily token line; other providers stop on 429
    if spec.free and spec.provider != "groq":
        price, est = (0.0, 0.0), 0.0
    print(f"provider {spec.provider}; price {price or 'not recorded'} USD per 1M in/out; estimated cost for "
          f"{len(pending)} tickets: {est:.3f} USD (about Rs {est * PKR_PER_USD:.0f})"
          + (f"; spend cap {a.max_usd:.2f} USD per run" if paid else
             "; Groq free tier: billed 0 (reference price)" if token_line else
             "; free model: billed 0, one key, stops at the provider's daily limit"))
    if a.dry_run:
        return "dry run: nothing injected, no model call"
    if missing:
        return f"no injector for {missing}: write and approve them first"

    from odoo_admin import Admin

    from agent.toolbox import MCPToolBox
    os.environ.update(flags)  # before the MCP subprocess starts: it inherits them
    os.environ["EVAL_RUN"] = "1"
    admin = Admin()
    if IN_PROGRESS.exists():  # a killed run left a fault in place
        left = json.loads(IN_PROGRESS.read_text(encoding="utf-8"))["id"]
        injectors[left].reset(admin)
        IN_PROGRESS.unlink()
        print(f"reset {left}, left injected by an earlier run")
    # Key state (labels, reset times, OpenRouter request counts; never a key): Groq as before, OpenRouter in a
    # git-ignored file.
    state = keyring.KeyState(OUT / "key_state.json" if spec.provider == "groq"
                             else ROOT / "data" / f"key_state_{spec.provider}.json")
    labels = [k.label for k in keyring.load_keys(spec.api_key_env, override_env=spec.fallback_key_env)]
    client = llm.make_client(spec, state)
    spent = 0.0
    async with MCPToolBox() as toolbox:
        for t in pending:
            if paid and spent >= a.max_usd:
                return (f"STOP: spend cap {a.max_usd:.2f} USD reached ({spent:.3f} USD this run) before {t['id']}. "
                        f"Resume: {resume_command(sys.argv[1:])}")
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            used = tokens_by_key_today(day_rows(slug(spec.model), load_rows), today)
            for k in (keyring.load_keys(spec.api_key_env, override_env=spec.fallback_key_env) if token_line else []):
                if k.label in keys_at_line(used, labels, a.stop_per_key) and state.until(spec.model, k) is None:
                    state.mark(spec.model, k, keyring.next_daily_reset(datetime.now(timezone.utc)),
                               f"hard-set stop line {a.stop_per_key} tokens today")
            if token_line and len(keys_at_line(used, labels, a.stop_per_key)) == len(labels):
                return (f"STOP: every key has used {a.stop_per_key:,} tokens today ({used}). After the daily reset "
                        f"(00:00 UTC = 05:00 PKT) resume: {resume_command(sys.argv[1:])}")
            if free_gb() < a.min_free_gb:
                return (f"STOP: free memory {free_gb():.2f} GB before {t['id']}. Free memory, then resume: "
                        f"{resume_command(sys.argv[1:])}")
            inj = injectors[t["id"]]
            IN_PROGRESS.parent.mkdir(parents=True, exist_ok=True)
            IN_PROGRESS.write_text(json.dumps({"id": t["id"]}), encoding="utf-8")
            base = {"set": a.set, "variant": a.variant, "flags": flags, "provider": spec.provider, "run": a.run,
                    "id": t["id"],
                    "title": t["ticket"]["title"],
                    "ticket": t["ticket"], "today": today, "expected_verdict": t["expected_verdict"],
                    "type": t.get("type"), "model": spec.model}
            try:
                inj.inject(admin)
                tk = t["ticket"]
                out = await diagnose(Ticket(tk["title"], tk["body"], tk.get("reporter")), toolbox, client=client,
                                     model=spec)
            except llm.DailyLimitReached as e:
                append_row(store, {**base, "status": "infra_error", "infra_error": f"daily limit: {str(e)[:160]}",
                                   "score": None, "tokens": {"total": 0},
                                   "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                return (f"STOP: daily limit before finishing {t['id']} ({str(e)[:160]}). Resume after the reset: "
                        f"{resume_command(sys.argv[1:])}")
            finally:
                inj.reset(admin)
                IN_PROGRESS.unlink(missing_ok=True)
            row = {**base, **out, "status": "infra_error" if out["infra_error"] else "ok",
                   "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            row["score"] = score(t, out) if row["status"] == "ok" else None
            append_row(store, row)  # slim row + full record
            spent += cost_usd(out.get("tokens") or {}, price)
            print(f"  {t['id']}: {out['verdict']} correct={(row['score'] or {}).get('correct')} "
                  f"tokens={out['tokens']['total']} key={out.get('key_label')}", flush=True)
            time.sleep(a.pause)
    return "done"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=None, help="registry name or model id (default: the configured model)")
    p.add_argument("--run", type=int, default=1, choices=(1, 2), help="1 = baseline, 2 = noise re-run")
    p.add_argument("--ids", nargs="*", help="only these ticket ids")
    p.add_argument("--stop-per-key", type=int, default=STOP_PER_KEY)
    p.add_argument("--min-free-gb", type=float, default=MIN_FREE_GB)
    p.add_argument("--pause", type=float, default=60.0, help="seconds between tickets (per-minute token limit)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--set", choices=sorted(SETS), default="hard", help="which sealed set (default: hard)")
    p.add_argument("--provider", choices=("groq", "openrouter", "gemini", "requesty"), default="groq",
                   help="groq (default), openrouter, gemini or requesty; --model must be an entry of that provider "
                        "in data/models.yaml")
    p.add_argument("--max-usd", type=float, default=1.0,
                   help="paid providers: stop the run once its estimated spend reaches this (default 1.0 USD)")
    p.add_argument("--variant", choices=list(VARIANTS), default="baseline",
                   help="baseline (every experimental flag off, default), v2_1 (DESIGN_V2_ENABLED), "
                        "v2_1_check (v2.1 + AS_DESIGNED_CHECK_ENABLED)")
    a = p.parse_args()
    use_set(a.set)
    print(f"set {a.set}: {SET_FILE.relative_to(ROOT)}, results in {OUT.relative_to(ROOT)}")
    why = sealed_ok(SET_FILE, HASH_FILE)
    if why:
        print(f"refused: {why}")
        return 2
    import anyio
    try:
        print(anyio.run(run, a))
    except KeyboardInterrupt:
        print("stopped (Ctrl+C); the current fault was reset")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
