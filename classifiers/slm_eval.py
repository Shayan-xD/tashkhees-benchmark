"""Offline evaluation of the SLM tweak (docs/SLM_TWEAK.md) against the saved round-4 baselines. No training.

    python -m classifiers.slm_eval                       # reads eval/results/slm/preds_{A,B}.jsonl (+ A2, B2)
    python -m classifiers.slm_eval --preds-dir <folder> --out <folder>

For each system on test A (228 tickets of the round-4 split): accuracy, macro precision / recall / F1, F1 per class
and the confusion matrix (top-1, no threshold), seen and unseen scenarios separately; then abstention: the
threshold tau (for the two arms chosen on VALIDATION only: the lowest tau with wrong / answered <= 5%, else the
lowest wrong rate), coverage and wrong / answered at tau, the risk-coverage table and AURC (mean wrong rate over
every coverage level when answering the most confident first; lower is better).
Baselines: the saved round-4 predictions (run 20261103-145824-bea901f; trained on all 370 training tickets, their
thresholds from cross-validation). Test B (120 module tickets): the arms, keyword rules and majority class only.
Verdict against the pre-registered criteria P1-P3. Round 2 (docs/SLM_TWEAK.md, "Round 2": early stopping, lambda
chosen on validation) is read from preds_{A2,B2}.jsonl when present, scored the same way, shown next to round 1,
and judged with the same criteria (arm B2 vs arm A2) in a separate, labelled verdict.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "slm"
PREDS = ROOT / "eval" / "results" / "slm"
ROUND4 = "20261103-145824-bea901f"
BASELINES = {"keyword rules": "keyword_rules", "majority class": "majority", "e5-small + LogReg": "embeddings_logreg",
             "e5-base + LogReg": "embeddings_base_logreg", "retrieval kNN e5-small": "knn_e5_small",
             "retrieval kNN e5-base": "knn_e5_base"}
TARGET = 0.05
ROUND2_ARMS = ("A2", "B2")
ROUND2_LABEL = "round 2 (iteration after round 1's results, not pre-registered before round 1)"
TAUS = [i / 100 for i in range(100)]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def metrics(rows: list[dict], labels: list[str]) -> dict:
    """Top-1 metrics; rows have label, pred."""
    if not rows:
        return {"n": 0}
    yt, yp = [r["label"] for r in rows], [r["pred"] for r in rows]
    present = sorted(set(yt))
    mp, mr, mf, _ = precision_recall_fscore_support(yt, yp, labels=present, average="macro", zero_division=0)
    p, rc, f, sup = precision_recall_fscore_support(yt, yp, labels=labels, zero_division=0)
    return {"n": len(rows), "accuracy": accuracy_score(yt, yp), "macro_precision": mp, "macro_recall": mr,
            "macro_f1": mf, "per_class": {lab: {"precision": p[i], "recall": rc[i], "f1": f[i], "support": int(sup[i])}
                                          for i, lab in enumerate(labels)},
            "confusion_labels": labels, "confusion": confusion_matrix(yt, yp, labels=labels).tolist()}


def at_tau(rows: list[dict], tau: float) -> dict:
    ans = [r for r in rows if r["conf"] >= tau]
    wrong = sum(r["pred"] != r["label"] for r in ans)
    return {"tau": tau, "n": len(rows), "answered": len(ans), "coverage": len(ans) / len(rows) if rows else 0.0,
            "wrong": wrong, "wrong_per_answered": wrong / len(ans) if ans else None,
            "wrong_per_all": wrong / len(rows) if rows else None}


def choose_tau(val: list[dict]) -> dict:
    """Lowest tau whose validation wrong / answered <= TARGET; else the lowest wrong rate (ties -> more coverage)."""
    pts = [at_tau(val, t) for t in TAUS]
    ok = [p for p in pts if p["answered"] and p["wrong_per_answered"] <= TARGET]
    if ok:
        return {**min(ok, key=lambda p: p["tau"]), "target_reached": True}
    best = min((p for p in pts if p["answered"]), key=lambda p: (p["wrong_per_answered"], -p["coverage"]))
    return {**best, "target_reached": False}


def risk_coverage(rows: list[dict]) -> dict:
    """Answer the most confident first; wrong / answered at each coverage; AURC = its mean."""
    order = sorted(rows, key=lambda r: -r["conf"])
    risks, wrong = [], 0
    for k, r in enumerate(order, 1):
        wrong += r["pred"] != r["label"]
        risks.append(wrong / k)
    table = {f"{c:.1f}": risks[max(0, round(c * len(order)) - 1)] for c in (0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0)} \
        if order else {}
    return {"aurc": sum(risks) / len(risks) if risks else None, "risk_at_coverage": table}


def baseline_rows(name: str, test_a: dict[str, dict]) -> list[dict]:
    f = ROOT / "eval" / "results" / "classifiers" / "predictions" / f"{ROUND4}_{name}.csv"
    with open(f, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        t = test_a.get(r["id"])
        if t is None:
            continue
        out.append({"id": r["id"], "label": r["true_label"], "pred": r["predicted_label"],
                    "conf": float(r["top_probability"]), "abstained": r["abstained"] == "yes",
                    "seen_scenario": t["seen_scenario"], "scenario_id": t["scenario_id"]})
    return out


def offline_b_baselines(test_b: list[dict], train: list[dict]) -> dict[str, list[dict]]:
    from classifiers.keywords import KeywordClassifier
    kc = KeywordClassifier().fit([])
    proba = kc.predict_proba([r["text"] for r in test_b])
    labels = list(kc.classes_)
    major = Counter(r["label"] for r in train).most_common(1)[0][0]
    kw = [{**r, "pred": labels[int(p.argmax())], "conf": float(p.max())} for r, p in zip(test_b, proba)]
    mj = [{**r, "pred": major, "conf": 1.0} for r in test_b]
    return {"keyword rules": kw, "majority class": mj}


def evaluate(preds_dir: Path = PREDS, data: Path = DATA) -> dict:
    labels = json.loads((data / "labels.json").read_text(encoding="utf-8"))
    test_a = {r["id"]: r for r in read_jsonl(data / "test_a.jsonl")}
    test_b = read_jsonl(data / "test_b.jsonl")
    train_full = read_jsonl(data / "train.jsonl") + read_jsonl(data / "val.jsonl")
    report = {"systems": {}, "test_b": {}, "notes": []}
    arms = {}
    for arm in ("A", "B"):
        f = preds_dir / f"preds_{arm}.jsonl"
        if f.exists():
            arms[arm] = read_jsonl(f)
        else:
            report["notes"].append(f"{f.name} not found: arm {arm} not evaluated")
    round2 = [a for a in ROUND2_ARMS if (preds_dir / f"preds_{a}.jsonl").exists()]
    for arm in ROUND2_ARMS if round2 else ():  # round 2 is silent until one of its files exists
        f = preds_dir / f"preds_{arm}.jsonl"
        if f.exists():
            arms[arm] = read_jsonl(f)
        else:
            report["notes"].append(f"{f.name} not found: arm {arm} (round 2) not evaluated")

    def block(rows_a: list[dict], tau: dict | None) -> dict:
        b = {"top1": {k: v for k, v in metrics(rows_a, labels).items()},
             "top1_seen": {k: v for k, v in metrics([r for r in rows_a if r["seen_scenario"]], labels).items()
                           if k not in ("per_class", "confusion", "confusion_labels")},
             "top1_unseen": {k: v for k, v in metrics([r for r in rows_a if not r["seen_scenario"]
                                                       and r["scenario_id"] != "vague"], labels).items()
                             if k not in ("per_class", "confusion", "confusion_labels")},
             "risk_coverage": risk_coverage(rows_a),
             "risk_coverage_unseen": risk_coverage([r for r in rows_a if not r["seen_scenario"]
                                                    and r["scenario_id"] != "vague"])}
        if tau is not None:
            b["threshold"] = tau
            b["at_tau"] = at_tau(rows_a, tau["tau"])
            b["at_tau_unseen"] = at_tau([r for r in rows_a if not r["seen_scenario"] and r["scenario_id"] != "vague"],
                                        tau["tau"])
        return b

    for arm, rows in arms.items():
        val = [r for r in rows if r["part"] == "val"]
        tau = choose_tau(val)
        ra = [{**r, "seen_scenario": test_a[r["id"]]["seen_scenario"]} for r in rows if r["part"] == "test_a"]
        report["systems"][f"SLM arm {arm}"] = block(ra, tau)
        rb = [r for r in rows if r["part"] == "test_b"]
        report["test_b"][f"SLM arm {arm}"] = {
            "at_tau_all": at_tau(rb, tau["tau"]),
            "at_tau_unknown_class": at_tau([r for r in rb if not r["in_label_set"]], tau["tau"]),
            "top1_in_label_set": {k: v for k, v in metrics([r for r in rb if r["in_label_set"]], labels).items()
                                  if k not in ("per_class", "confusion", "confusion_labels")}}
    for name, key in BASELINES.items():
        rows = baseline_rows(key, test_a)
        b = block(rows, None)
        answered = [r for r in rows if not r["abstained"]]
        b["at_saved_threshold"] = {"coverage": len(answered) / len(rows), "wrong_per_answered":
                                   (sum(r["pred"] != r["label"] for r in answered) / len(answered)) if answered else None}
        report["systems"][name] = b
    for name, rb in offline_b_baselines(test_b, train_full).items():
        report["test_b"][name] = {
            "top1_all_answered": at_tau(rb, 0.0),
            "top1_in_label_set": {k: v for k, v in metrics([r for r in rb if r["in_label_set"]], labels).items()
                                  if k not in ("per_class", "confusion", "confusion_labels")}}
    report["verdict"] = verdict(report)
    if round2:
        report["verdict_round2"] = {"label": ROUND2_LABEL, **verdict(report, "SLM arm A2", "SLM arm B2")}
        run_b2 = preds_dir / "run_B2.json"
        if run_b2.exists():
            rb = json.loads(run_b2.read_text(encoding="utf-8"))
            report["round2_lambda"] = {"chosen": rb.get("lambda_chosen"), "validation_aurc": {
                str(c.get("lambda")): c.get("val_aurc") for c in rb.get("candidates", [])}}
    return report


def verdict(report: dict, arm_a: str = "SLM arm A", arm_b: str = "SLM arm B") -> dict:
    """P1-P3 and the verdict rule of docs/SLM_TWEAK.md for arm_b against arm_a (round 1: B vs A; round 2: B2 vs A2;
    the key names keep round 1's wording)."""
    s = report["systems"]
    if arm_a not in s or arm_b not in s:
        return {"status": "not evaluated (both prediction files are needed)"}
    a, b = s[arm_a], s[arm_b]
    w = b["at_tau"]["wrong_per_answered"]
    p1 = w is not None and w <= TARGET
    p2 = (b["risk_coverage"]["aurc"] < a["risk_coverage"]["aurc"]
          and b["risk_coverage_unseen"]["aurc"] < a["risk_coverage_unseen"]["aurc"])
    p3 = b["top1"]["macro_f1"] >= a["top1"]["macro_f1"] - 0.05
    status = "control shown" if p1 and p2 else ("partly" if p1 or p2 else "not shown")
    return {"P1_armB_wrong_per_answered_le_5pct": p1, "P2_armB_lower_aurc_all_and_unseen": p2,
            "P3_armB_macro_f1_within_0.05": p3, "status": status}


def fmt(x, nd=3):
    return "–" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def markdown(r: dict) -> str:
    L = ["# SLM tweak: evaluation (generated by `python -m classifiers.slm_eval`)", ""]
    L += [f"- {n}" for n in r["notes"]]
    L += ["", "## Test A (228 tickets): top-1, no threshold", "",
          "| System | Acc | Macro P | Macro R | Macro F1 | Seen F1 (n) | Unseen F1 (n) | AURC | AURC unseen |",
          "|---|---|---|---|---|---|---|---|---|"]
    for name, b in r["systems"].items():
        t, se, un = b["top1"], b["top1_seen"], b["top1_unseen"]
        L.append(f"| {name} | {fmt(t['accuracy'])} | {fmt(t['macro_precision'])} | {fmt(t['macro_recall'])} | "
                 f"{fmt(t['macro_f1'])} | {fmt(se.get('macro_f1'))} ({se['n']}) | {fmt(un.get('macro_f1'))} "
                 f"({un['n']}) | {fmt(b['risk_coverage']['aurc'])} | {fmt(b['risk_coverage_unseen']['aurc'])} |")
    L += ["", "## Test A: abstention", "",
          "| System | Threshold (how chosen) | Coverage | Wrong / answered | Unseen coverage | Unseen wrong / answered |",
          "|---|---|---|---|---|---|"]
    for name, b in r["systems"].items():
        if "at_tau" in b:
            t = b["threshold"]
            L.append(f"| {name} | {t['tau']:.2f} (validation; target {'met' if t['target_reached'] else 'NOT met'}) | "
                     f"{fmt(b['at_tau']['coverage'])} | {fmt(b['at_tau']['wrong_per_answered'])} | "
                     f"{fmt(b['at_tau_unseen']['coverage'])} | {fmt(b['at_tau_unseen']['wrong_per_answered'])} |")
        else:
            s = b["at_saved_threshold"]
            L.append(f"| {name} | saved (cross-validation) | {fmt(s['coverage'])} | {fmt(s['wrong_per_answered'])} | | |")
    L += ["", "## Risk-coverage (wrong / answered when answering the most confident first)", "",
          "| System | " + " | ".join(f"cov {c}" for c in ("0.1", "0.2", "0.3", "0.5", "0.7", "0.9", "1.0")) + " |",
          "|---" * 8 + "|"]
    for name, b in r["systems"].items():
        rc = b["risk_coverage"]["risk_at_coverage"]
        L.append(f"| {name} | " + " | ".join(fmt(rc.get(c)) for c in ("0.1", "0.2", "0.3", "0.5", "0.7", "0.9", "1.0"))
                 + " |")
    L += ["", "## Test B (120 module tickets; 60 in classes the model does not know)", ""]
    for name, b in r["test_b"].items():
        L.append(f"- **{name}**: " + "; ".join(
            f"{k}: " + (f"coverage {fmt(v.get('coverage'))}, wrong / answered {fmt(v.get('wrong_per_answered'))}"
                        if "coverage" in v else f"acc {fmt(v.get('accuracy'))}, macro F1 {fmt(v.get('macro_f1'))} (n {v['n']})")
            for k, v in b.items()))
    first = next(iter(r["systems"].values()), None)
    if first:
        labels = first["top1"]["confusion_labels"]
        L += ["", "## F1 per class (test A, top-1)", "", "| System | " + " | ".join(labels) + " |",
              "|---" * (len(labels) + 1) + "|"]
        for name, b in r["systems"].items():
            L.append(f"| {name} | " + " | ".join(fmt(b["top1"]["per_class"][lab]["f1"], 2) for lab in labels) + " |")
    L += ["", "## Verdict (pre-registered criteria, docs/SLM_TWEAK.md)", "", "```", json.dumps(r["verdict"], indent=1),
          "```"]
    if "verdict_round2" in r:
        L += ["", "## Verdict round 2: arm B2 vs arm A2 (same criteria; " + ROUND2_LABEL + ")", ""]
        if "round2_lambda" in r:
            lam = r["round2_lambda"]
            L.append(f"- lambda chosen on validation AURC: {lam['chosen']} (validation AURC by lambda: "
                     + ", ".join(f"{k}: {fmt(v, 4)}" for k, v in lam["validation_aurc"].items()) + ")")
            L.append("")
        L += ["```", json.dumps(r["verdict_round2"], indent=1), "```"]
    return "\n".join(L) + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--preds-dir", type=Path, default=PREDS)
    p.add_argument("--out", type=Path, default=PREDS)
    a = p.parse_args()
    r = evaluate(a.preds_dir)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(r, indent=1, default=float), encoding="utf-8")
    (a.out / "report.md").write_text(markdown(r), encoding="utf-8")
    print(markdown(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
