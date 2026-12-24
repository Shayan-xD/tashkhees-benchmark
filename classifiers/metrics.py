"""Metrics for the ticket-classifier benchmark, including the abstain ("not sure") rule.

Abstain rule: answer the top class only if its probability >= threshold, else "not sure".
- coverage               = answered / all tickets (= 1 - abstain_rate)
- accuracy_answered      = correct / answered (None if nothing answered)
- wrong_rate_answered    = (answered AND wrong) / ANSWERED tickets (= 1 - accuracy_answered);
                           the round-2 "confidently-wrong rate"
- confidently_wrong_rate = (answered AND wrong) / ALL tickets (round-1 definition, kept)

Two threshold rules, both chosen on out-of-fold train predictions only:
- "cw5" (round 2, primary): the LOWEST threshold on POLICY_GRID whose out-of-fold
  wrong_rate_answered <= MAX_WRONG_ANSWERED (5 %). If none reaches it, the threshold with
  the highest out-of-fold precision (accuracy on answered); ties -> lower threshold.
- "utility" (round 1, kept for comparison): maximise the mean utility +1 correct answer,
  0 abstain, -WRONG_COST wrong answer. Ties go to the lower threshold (more coverage).
"""
from collections import defaultdict

import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from .data import ABSTAIN

WRONG_COST = 2.0
THRESHOLD_GRID = [round(x, 2) for x in np.arange(0.0, 0.96, 0.05)]
MAX_WRONG_ANSWERED = 0.05
POLICY_GRID = [round(x / 100, 2) for x in range(100)]  # 0.00 .. 0.99, step 0.01
COVERAGE_THRESHOLDS = [0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


def top(proba: np.ndarray, labels: list[str]) -> tuple[list[str], np.ndarray]:
    idx = proba.argmax(1)
    return [labels[i] for i in idx], proba[np.arange(len(proba)), idx]


def apply_threshold(proba: np.ndarray, labels: list[str], threshold: float) -> list[str]:
    pred, conf = top(proba, labels)
    return [p if c >= threshold else ABSTAIN for p, c in zip(pred, conf)]


def classification_metrics(y_true: list[str], y_pred: list[str], labels: list[str]) -> dict:
    """Accuracy and macro/per-class P/R/F1 over the fixed label list (no abstention)."""
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    return {
        "n": len(y_true),
        "accuracy": float(np.mean([a == b for a, b in zip(y_true, y_pred)])) if y_true else None,
        "macro_precision": float(p.mean()), "macro_recall": float(r.mean()), "macro_f1": float(f.mean()),
        "per_class": {lab: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])}
                      for i, lab in enumerate(labels)},
    }


def abstain_metrics(y_true: list[str], y_pred: list[str]) -> dict:
    n = len(y_true)
    answered = [(t, p) for t, p in zip(y_true, y_pred) if p != ABSTAIN]
    correct = sum(t == p for t, p in answered)
    wrong = len(answered) - correct
    return {
        "n": n, "answered": len(answered), "abstained": n - len(answered),
        "abstain_rate": (n - len(answered)) / n if n else None,
        "coverage": len(answered) / n if n else None,
        "accuracy_answered": correct / len(answered) if answered else None,
        "wrong_rate_answered": wrong / len(answered) if answered else None,
        "confidently_wrong_rate": wrong / n if n else None,
        "utility": (correct - WRONG_COST * wrong) / n if n else None,
    }


def choose_threshold(y_true: list[str], proba: np.ndarray, labels: list[str],
                     grid: list[float] = THRESHOLD_GRID, wrong_cost: float = WRONG_COST) -> float:
    pred, conf = top(proba, labels)
    best_t, best_u = grid[0], -np.inf
    for t in grid:
        ans = conf >= t
        ok = np.array([a == b for a, b in zip(y_true, pred)])
        u = (np.sum(ok & ans) - wrong_cost * np.sum(~ok & ans)) / len(y_true)
        if u > best_u + 1e-12:
            best_t, best_u = t, u
    return float(best_t)


def choose_threshold_max_wrong(y_true: list[str], proba: np.ndarray, labels: list[str],
                               grid: list[float] = POLICY_GRID, max_wrong: float = MAX_WRONG_ANSWERED) -> dict:
    """Round-2 policy: the lowest threshold whose wrong_rate_answered <= max_wrong; else the
    highest-precision threshold (ties -> lower). Thresholds that answer nothing are skipped."""
    pred, conf = top(proba, labels)
    ok = np.array([a == b for a, b in zip(y_true, pred)])
    rows = []
    for t in sorted(grid):
        ans = conf >= t
        n_ans = int(ans.sum())
        if n_ans:
            rows.append({"threshold": float(t), "answered": n_ans, "wrong_rate": float(np.sum(~ok & ans) / n_ans)})
    if not rows:
        t = float(max(grid))
        return {"threshold": t, "reached": False, "oof_answered": 0, "oof_coverage": 0.0,
                "oof_wrong_rate_answered": None, "reason": f"no threshold answers any ticket; using {t}"}
    hit = [r for r in rows if r["wrong_rate"] <= max_wrong + 1e-12]
    if hit:
        r = hit[0]
        reason = (f"lowest threshold on {grid_desc(grid)} with out-of-fold wrong/answered <= {max_wrong:.0%}: "
                  f"{r['wrong_rate']:.3f} at {r['threshold']}, answering {r['answered']}/{len(y_true)} train tickets")
    else:
        best = min(r["wrong_rate"] for r in rows)
        r = next(x for x in rows if x["wrong_rate"] <= best + 1e-12)
        reason = (f"target wrong/answered <= {max_wrong:.0%} not reached on {grid_desc(grid)} (best out-of-fold "
                  f"{best:.3f}); using the highest-precision threshold {r['threshold']} (ties -> lower), "
                  f"answering {r['answered']}/{len(y_true)} train tickets")
    return {"threshold": r["threshold"], "reached": bool(hit), "oof_answered": r["answered"],
            "oof_coverage": r["answered"] / len(y_true), "oof_wrong_rate_answered": r["wrong_rate"], "reason": reason}


def grid_desc(grid: list[float]) -> str:
    g = sorted(grid)
    return f"thresholds {g[0]}..{g[-1]} ({len(g)} values)"


def coverage_table(y_true: list[str], proba: np.ndarray, labels: list[str],
                   thresholds: list[float] = COVERAGE_THRESHOLDS) -> list[dict]:
    rows = []
    for t in thresholds:
        m = abstain_metrics(y_true, apply_threshold(proba, labels, t))
        rows.append({"threshold": t, "coverage": m["answered"] / m["n"], "accuracy_answered": m["accuracy_answered"],
                     "wrong_rate_answered": m["wrong_rate_answered"],
                     "confidently_wrong_rate": m["confidently_wrong_rate"]})
    return rows


def by_group(keys: list[str], y_true: list[str], y_pred: list[str], y_abst: list[str], labels: list[str]) -> dict:
    """Accuracy / macro F1 (no abstention) and abstain metrics for each value of `keys`."""
    idx = defaultdict(list)
    for i, k in enumerate(keys):
        idx[k].append(i)
    out = {}
    for k in sorted(idx):
        ii = idx[k]
        t, p, a = [y_true[i] for i in ii], [y_pred[i] for i in ii], [y_abst[i] for i in ii]
        present = [lab for lab in labels if lab in t]  # macro F1 over the classes present in this subgroup
        cm = classification_metrics(t, p, present)
        out[k] = {"n": len(ii), "accuracy": cm["accuracy"], "macro_f1": cm["macro_f1"], **{
            key: v for key, v in abstain_metrics(t, a).items() if key in (
                "abstain_rate", "coverage", "accuracy_answered", "wrong_rate_answered", "confidently_wrong_rate")}}
    return out


def confusion(y_true: list[str], y_pred: list[str], labels: list[str]) -> np.ndarray:
    return confusion_matrix(y_true, y_pred, labels=labels)


def hardest_pairs(cm: np.ndarray, labels: list[str], k: int = 5) -> list[dict]:
    """Most confused class pairs (both directions summed), off-diagonal."""
    pairs = []
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            n = int(cm[i, j] + cm[j, i])
            if n:
                pairs.append({"pair": [labels[i], labels[j]], "errors": n,
                              f"{labels[i]}->{labels[j]}": int(cm[i, j]), f"{labels[j]}->{labels[i]}": int(cm[j, i])})
    return sorted(pairs, key=lambda d: -d["errors"])[:k]
