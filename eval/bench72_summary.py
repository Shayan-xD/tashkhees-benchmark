"""bench72 report (target H2, F1, F2-A; F2-B not run by scope decision): eval/results/bench72/SUMMARY.md from the per-ticket files (no Odoo, no model call).

    python -m eval.bench72_summary

Reference gpt-oss-120b (Groq): H2 and F1 rows come from the earlier sealed runs (eval/results/hard and fresh,
run 1, baseline), F2 from bench72. Infrastructure failures are never scored: they are counted as "failed".
"""
from __future__ import annotations

import json
import math
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import bench72 as B  # noqa: E402
from eval.scoring import score  # noqa: E402
from hard_set_run import price_of  # noqa: E402

PKR = 280
REF = "gpt-oss-120b"
SET_LABEL = {"h2": "H2", "f1": "F1", "f2a": "F2-A", "f2b": "F2-B", "f2": "F2 (A+B)"}
OLD = {"h2": ROOT / "eval/results/hard/openai_gpt-oss-120b.jsonl",
       "f1": ROOT / "eval/results/fresh/openai_gpt-oss-120b.jsonl"}


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p (binomial on the discordant pairs b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p)


def rows(model: str, set_name: str) -> tuple[dict, dict]:
    """({id: scored row}, {id: infra reason}) for one model on one set."""
    d = B.folder(model, set_name)
    ok, bad = dict(B.prior_rows(model, set_name)), {}  # earlier sealed run's scored rows (bench72.PRIOR)
    if d.exists():
        for p in d.glob("*.json"):
            r = json.loads(p.read_text(encoding="utf-8"))
            if p.name.endswith(".infra.json"):
                bad[r["id"]] = r
            elif r["id"] not in ok:
                ok[r["id"]] = r
    return ok, {i: r["infra_error"] for i, r in bad.items() if i not in ok}


def classify(r: dict) -> str:
    s = r["score"]
    if s["correct"]:
        return "correct"
    if r.get("verdict") == "not sure":
        return "not sure"
    return {"high": "wrong-high", "medium": "wrong-medium"}.get(r.get("confidence"), "wrong-low")


def cost(r: dict, provider: str, model_id: str) -> float:
    p = price_of(provider, model_id)
    t = r.get("tokens") or {}
    return 0.0 if not p else int(t.get("prompt") or 0) / 1e6 * p[0] + int(t.get("completion") or 0) / 1e6 * p[1]


def line(label: str, ok: dict, failed: int, total: int, provider: str, model_id: str, free: bool) -> str:
    n = len(ok)
    cls = [classify(r) for r in ok.values()]
    k = cls.count("correct")
    lo, hi = wilson(k, n)
    safe = k + cls.count("not sure")
    fault = [r for r in ok.values() if r["expected_verdict"] != "no fault found"]
    healthy = [r for r in ok.values() if r["expected_verdict"] == "no fault found"]
    fc = sum(r["score"]["correct"] for r in fault)
    hc = sum(r["score"]["correct"] for r in healthy)
    med = lambda xs: f"{st.median(xs):.0f}" if xs else "-"  # noqa: E731
    secs = [float(r.get("seconds") or 0) for r in ok.values()]
    toks = [int((r.get("tokens") or {}).get("total") or 0) for r in ok.values()]
    tools = [len(r.get("tool_calls") or []) for r in ok.values()]
    usd = st.mean([cost(r, provider, model_id) for r in ok.values()]) if ok else 0.0
    cost_s = ("0 (local CPU, Ollama)" if provider == "ollama"
              else f"0 billed (free); ref {usd:.4f} / Rs {usd * PKR:.2f}" if free and usd
              else "0 billed (free; no paid reference price recorded)" if free
              else f"{usd:.4f} / Rs {usd * PKR:.2f}")
    missing = total - n - failed
    status = "complete" if n == total else f"**incomplete**: {total - n} missing ({failed} failed, {missing} not run)"
    ci = f"{lo:.2f}-{hi:.2f}" if n else "-"
    return (f"| {label} | {n} ({failed}) | {k} | {cls.count('not sure')} | {cls.count('wrong-high')} | "
            f"{cls.count('wrong-medium')} | {safe} | {ci} | {fc}/{len(fault)} | {hc}/{len(healthy)} | {med(secs)} | "
            f"{med(toks)} | {med(tools)} | {cost_s} | {status} |")


HEAD = ("| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | "
        "fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | "
        "status |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def baseline_rows(set_name: str, answer: dict) -> dict:
    return {t["id"]: {"id": t["id"], "expected_verdict": t["expected_verdict"], **answer,
                      "score": score(t, {"cause": "", "suggested_fix": "", "evidence": [], **answer})}
            for t in B.tickets(set_name)}


def tag(m: str) -> str:
    """The model name, marked when it is a substitute model (bench72.SUBSTITUTES)."""
    return f"{m} (substitute, not qwen3:4b)" if m in B.SUBSTITUTES else m


def main() -> int:
    from agent import models
    s = B.write_state()
    plan = [(REF, B.TARGET)] + [(m, sets) for m, sets in B.PLAN if m != REF]
    out = ["# bench72 summary", "",
           f"Generated {s['updated_at']} (UTC) by `python -m eval.bench72_summary` from eval/results/bench72/.",
           "", "Sealed sets (checked before and after every run):", "",
           *[f"    {h}" for h in s["hashes"]], "",
           "One run per model per set, no seed, every experimental flag off, the registry's settings per model "
           "(<model>/settings.json). correct = expected verdict AND every keyword group (eval/scoring.py); "
           "safe = correct or \"not sure\"; wrong-high / wrong-medium = not correct, not \"not sure\", with that "
           "confidence. Failed = infrastructure failure (quota, 429, 403, timeout, 5xx, parse): never scored, "
           "never counted as \"not sure\" or wrong. fault correct = tickets whose expected verdict is a cause "
           "(fault and decoy); healthy = expected \"no fault found\". Cost: Groq free tier is billed 0 and shown at "
           "its paid Developer-tier reference price (0.15 / 0.60 USD per 1M in/out); the other free models have "
           "no paid reference price recorded in data/pricing.yaml. PKR at 280 per USD.", ""]
    per = {}
    for model, sets in plan:
        spec = models.resolve(model)
        sub = B.SUBSTITUTES.get(model)
        out += [f"## {model} ({spec.provider}: `{spec.model}`)" + (" (SUBSTITUTE MODEL)" if sub else ""), ""]
        if sub:
            out += [f"**Owner decision 2026-12-24:** {sub}. Recorded in {model}/settings.json. Its results are not "
                    "results of qwen3:4b.", ""]
        stop = (s["models"].get(model) or {}).get("stop")
        if stop:
            out += [f"Stopped {stop['time']} at {SET_LABEL.get(stop['set'], stop['set'])} {stop['ticket']}: "
                    f"{stop['reason']}", ""]
        prior = [SET_LABEL[x] for x in sets if (model, x) in B.PRIOR]
        if prior:
            out += [f"{', '.join(prior)}: scored rows of the earlier sealed run ({', '.join(B.PRIOR[(model, x)] for x in sets if (model, x) in B.PRIOR)}); "
                    "tickets that failed there for infrastructure reasons ran in this bench.", ""]
        out.append(HEAD)
        for set_name in sets:
            ok, bad = rows(model, set_name)
            total = len(B.tickets(set_name))
            per[(model, set_name)] = ok
            out.append(line(SET_LABEL[set_name], ok, len(bad), total, spec.provider, spec.model,
                            spec.free or spec.provider == "groq"))
        for set_name in B.DROPPED:
            out.append(f"| {SET_LABEL[set_name]} | not run (scope decision) |" + " |" * 13)
        out.append("")
    # pooled over 72, only for models complete on H2, F1, F2-A and F2-B
    n_target = sum(len(B.tickets(x)) for x in B.TARGET)
    out += [f"## Pooled over the {n_target} target tickets (H2, F1, F2-A)", "",
            "F2-B was dropped from the scope (owner decision, 2026-12-23): not run (scope decision). "
            "Only models with every ticket of H2, F1 and F2-A scored. McNemar: exact two-sided, against "
            "gpt-oss-120b (Groq), on the tickets both have scored.", ""]
    complete = [m for m, sets in plan if tuple(sets) == B.TARGET and all(len(per[(m, x)]) == len(B.tickets(x)) for x in sets)]
    if not complete:
        out += ["No model is complete on all target tickets yet, so there is no pooled row.", ""]
    else:
        out.append(HEAD)
        for m in complete:
            spec = models.resolve(m)
            ok = {f"{x}:{i}": r for x in B.TARGET for i, r in per[(m, x)].items()}
            out.append(line(f"{tag(m)} ({n_target})", ok, 0, n_target, spec.provider, spec.model, spec.free or spec.provider == "groq"))
        out.append("")
    out += ["| Model | shared tickets with gpt-oss-120b | correct: b / c / p | safe: b / c / p |", "|---|---|---|---|"]
    for m, sets in plan:
        if m == REF:
            continue
        b = c = bs = cs = n = 0
        for x in sets:
            for i, r in per[(m, x)].items():
                ref = per[(REF, x)].get(i)
                if not ref:
                    continue
                n += 1
                a1, a2 = r["score"]["correct"], ref["score"]["correct"]
                s1, s2 = classify(r) in ("correct", "not sure"), classify(ref) in ("correct", "not sure")
                b += a1 and not a2
                c += a2 and not a1
                bs += s1 and not s2
                cs += s2 and not s1
        out.append(f"| {tag(m)} | {n} | {b} / {c} / {mcnemar_exact(b, c):.3f} | {bs} / {cs} / {mcnemar_exact(bs, cs):.3f} |"
                   if n else f"| {tag(m)} | 0 | - | - |")
    out += ["", "b = this model right and gpt-oss-120b wrong; c = the reverse.", ""]
    # trivial baselines
    out += ["## Trivial baselines (no model)", "", HEAD]
    for name, ans in (("always \"not sure\"", {"verdict": "not sure", "confidence": None}),
                      ("always \"no fault found\" (high)", {"verdict": "no fault found", "confidence": "high"})):
        for x in B.TARGET:
            out.append(line(f"{name}, {SET_LABEL[x]}", baseline_rows(x, ans), 0, len(B.tickets(x)), "none", "none",
                            False).replace("0.0000 / Rs 0.00", "-"))
    out.append("")
    # incomplete models
    out += ["## Incomplete models and why", ""]
    for m, sets in plan:
        miss = {SET_LABEL[x]: len(B.tickets(x)) - len(per[(m, x)]) for x in sets
                if len(per[(m, x)]) < len(B.tickets(x))}
        if miss:
            stop = (s["models"].get(m) or {}).get("stop")
            why = stop["reason"] if stop else B.INCOMPLETE_WHY.get(m, "not finished in this session (no stop recorded)")
            out.append(f"- **{tag(m)}**: missing {miss}. {why}")
    if s.get("notes"):
        out += ["", "## Notes", "", *[f"- {n}" for n in s["notes"]]]
    out += ["", "Resume: see eval/results/bench72/RESUME.md (`venv/Scripts/python.exe scripts/bench72.py --resume`)."]
    (B.OUT / "SUMMARY.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print((B.OUT / "SUMMARY.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
