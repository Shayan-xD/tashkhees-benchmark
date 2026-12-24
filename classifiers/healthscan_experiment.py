"""Experiment: do read-only health-scan features or fewer classes help the ticket classifier?

    python -m classifiers.healthscan_experiment          # new run_id; appends to experiments.csv

Features (data/healthscan/scan.csv, built by scripts/build_healthscan.py):
- text:         TF-IDF word 1-2 + char_wb 2-5 (as in the benchmark)
- health:       the ticket's scenario scan minus the healthy scan, sign*log1p, standardised
                (too-vague tickets get the healthy scan, i.e. all zeros)
- text+health:  both, side by side
Labels: the 9 classes, and 5 merged classes (MERGE below).
Classifiers: logistic regression, and linear SVM with sigmoid calibration.

Choices (train.csv only, fixed before test.csv is read; written to choices.json):
- C by GroupKFold(5) on train.csv grouped by scenario, max out-of-fold macro F1;
- the abstain threshold by the round-2 rule (lowest threshold with out-of-fold
  wrong/answered <= 5 %, else the highest-precision threshold).
Evaluation:
- A "benchmark split": fit on train.csv, predict test.csv once; overall, seen and unseen.
- B "scenario-level split": GroupKFold(5) by scenario over all 490 tickets, settings from the
  train.csv choices (nothing chosen here); every prediction is for a scenario not in training.
"""
import csv
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from . import metrics as M
from .data import LABELS, NO_SCENARIO, ROOT, TICKETS, load_split, unseen_scenarios
from .models import SEED, tfidf_word_char
from .run_benchmark import EXPERIMENT_COLUMNS, OUT as CLS_OUT, append_experiments, git_state, sha256, versions

SCANS = ROOT / "data" / "healthscan" / "scan.csv"
OUT = CLS_OUT / "healthscan"
MERGE = {"access_rights": "access", "tax_config": "configuration", "product_config": "configuration",
         "settings": "configuration", "email": "configuration", "scheduled_job": "scheduled_work",
         "payment_reconciliation": "data", "no_fault": "no_fault_or_unclear", "too_vague": "no_fault_or_unclear",
         "stock_config": "configuration", "pricing": "configuration"}
MERGED_LABELS = ["access", "configuration", "data", "no_fault_or_unclear", "scheduled_work"]
FEATURE_SETS = ["text", "health", "text+health"]
CLASSIFIERS = ["logreg", "svm_calibrated"]
GRID = {"logreg": [0.03, 0.1, 0.3, 1, 3, 10], "svm_calibrated": [0.01, 0.03, 0.1, 0.3, 1, 3]}
N_FOLDS = 5


def load_scans(path: Path = SCANS) -> dict[str, dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return {r["scenario_id"]: {k: float(v) for k, v in r.items() if k not in ("scenario_id", "since_utc")}
            for r in rows}


FEATURES = list(next(iter(load_scans().values()))) if SCANS.exists() else []


def health_matrix(scenarios: list[str], scans: dict) -> np.ndarray:
    base = np.array([scans["healthy"][k] for k in FEATURES])
    rows = []
    for s in scenarios:
        v = np.array([scans.get(s if s != NO_SCENARIO else "healthy", scans["healthy"])[k] for k in FEATURES])
        d = v - base
        rows.append(np.sign(d) * np.log1p(np.abs(d)))
    return np.vstack(rows)


def frame(texts, scenarios, scans) -> dict:
    """Model input: texts plus the health matrix, as a dict of columns (no pandas needed)."""
    h = health_matrix(list(scenarios), scans)
    return {"text": list(texts), **{f"h_{k}": h[:, i] for i, k in enumerate(FEATURES)}}


def _to_array(d: dict) -> np.ndarray:
    """The dict of columns as the 2-D object array ColumnTransformer expects (column 0 = text)."""
    cols = ["text", *[f"h_{k}" for k in FEATURES]]
    out = np.empty((len(d["text"]), len(cols)), dtype=object)
    for j, c in enumerate(cols):
        out[:, j] = d[c]
    return out


class Model:
    def __init__(self, clf: str, features: str, params: dict):
        self.clf, self.features, self.params = clf, features, params

    def _pipe(self):
        hcols = list(range(1, 1 + len(FEATURES)))
        parts = []
        if "text" in self.features:
            parts.append(("text", tfidf_word_char(), 0))
        if "health" in self.features:
            parts.append(("health", StandardScaler(), hcols))
        ct = ColumnTransformer(parts)
        if self.clf == "logreg":
            est = LogisticRegression(C=self.params["C"], class_weight="balanced", max_iter=5000, random_state=SEED)
        else:
            est = CalibratedClassifierCV(LinearSVC(C=self.params["C"], random_state=SEED, max_iter=20000),
                                         method="sigmoid", cv=3)
        return make_pipeline(ct, est)

    def fit(self, X: dict, y):
        self.est = self._pipe().fit(_to_array(X), list(y))
        return self

    def predict_proba(self, X: dict) -> np.ndarray:
        return self.est.predict_proba(_to_array(X))

    @property
    def classes_(self):
        return list(self.est.classes_)


def make_model(clf: str, features: str, params: dict) -> Model:
    return Model(clf, features, params)


def scenario_folds(groups, n: int = N_FOLDS):
    """Folds that never put one scenario in both training and validation."""
    return GroupKFold(n_splits=n).split(np.zeros(len(groups)), groups=groups)


def _aligned(model: Model, proba: np.ndarray, labels: list[str]) -> np.ndarray:
    out = np.zeros((proba.shape[0], len(labels)))
    for j, c in enumerate(model.classes_):
        out[:, labels.index(c)] = proba[:, j]
    return out


def oof(clf, features, params, X, y, groups, labels) -> np.ndarray:
    proba = np.zeros((len(y), len(labels)))
    for tr, va in scenario_folds(groups):
        m = make_model(clf, features, params).fit(_take(X, tr), [y[i] for i in tr])
        proba[va] = _aligned(m, m.predict_proba(_take(X, va)), labels)
    return proba


def _take(X: dict, idx) -> dict:
    return {k: ([v[i] for i in idx] if isinstance(v, list) else v[idx]) for k, v in X.items()}


def _metrics(y, proba, labels, threshold) -> dict:
    pred = [labels[j] for j in proba.argmax(1)]
    m = M.classification_metrics(y, pred, labels)
    a = M.abstain_metrics(y, M.apply_threshold(proba, labels, threshold))
    return {"n": len(y), "accuracy": m["accuracy"], "macro_precision": m["macro_precision"],
            "macro_recall": m["macro_recall"], "macro_f1": m["macro_f1"], "coverage": a["coverage"],
            "accuracy_answered": a["accuracy_answered"], "wrong_rate_answered": a["wrong_rate_answered"],
            "confidently_wrong_rate": a["confidently_wrong_rate"], "abstain_rate": a["abstain_rate"]}


def _subset(y, proba, mask):
    return [a for a, k in zip(y, mask) if k], proba[np.array(mask)]


def run() -> str:
    scans = load_scans()
    train = load_split("train")
    commit, dirty = git_state()
    now = datetime.now(timezone.utc)
    run_id = f"{now:%Y%m%d-%H%M%S}-{commit[:7]}"
    out = OUT / run_id
    out.mkdir(parents=True, exist_ok=False)
    Xtr = frame(train.texts, train.scenarios, scans)
    gtr = train.groups()

    # ---------------- choices on train.csv only
    choices, t0 = {}, time.perf_counter()
    for label_set in ("9 classes", "5 merged"):
        ytr = train.labels if label_set == "9 classes" else [MERGE[l] for l in train.labels]
        labels = LABELS if label_set == "9 classes" else MERGED_LABELS
        for clf in CLASSIFIERS:
            for feats in FEATURE_SETS:
                best = None
                for C in GRID[clf]:
                    p = oof(clf, feats, {"C": C}, Xtr, ytr, gtr, labels)
                    f1 = M.classification_metrics(ytr, [labels[j] for j in p.argmax(1)], labels)["macro_f1"]
                    if best is None or f1 > best[0] + 1e-12:
                        best = (f1, C, p)
                f1, C, p = best
                pol = M.choose_threshold_max_wrong(ytr, p, labels)
                key = f"{label_set}|{clf}|{feats}"
                choices[key] = {"label_set": label_set, "classifier": clf, "features": feats, "C": C,
                                "cv_macro_f1": f1, "threshold": pol["threshold"], "threshold_reached": pol["reached"],
                                "threshold_reason": pol["reason"]}
                print(f"[choose] {key}: C={C} cv_macro_f1={f1:.3f} threshold={pol['threshold']}", flush=True)
    (out / "choices.json").write_text(json.dumps({"run_id": run_id, "fixed_at_utc": datetime.now(timezone.utc)
                                                  .isoformat(timespec="seconds"), "note": "train.csv CV only; "
                                                  "written before test.csv is read", "choices": choices,
                                                  "merge": MERGE, "features": FEATURES}, indent=2), encoding="utf-8")
    cv_seconds = time.perf_counter() - t0

    # ---------------- A: benchmark split (test.csv once) and B: scenario-level split over all tickets
    test = load_split("test")
    Xte = frame(test.texts, test.scenarios, scans)
    unseen = unseen_scenarios(train, test)
    is_unseen = [s in unseen for s in test.scenarios]
    every_texts, every_scen = train.texts + test.texts, train.scenarios + test.scenarios
    every_labels9 = train.labels + test.labels
    every_groups = [f"{s}:{i}" if s == NO_SCENARIO else s for s, i in
                    zip(every_scen, train.ids + test.ids)]
    Xall = frame(every_texts, every_scen, scans)
    results = []
    for key, ch in choices.items():
        labels = LABELS if ch["label_set"] == "9 classes" else MERGED_LABELS
        conv = (lambda ys: list(ys)) if ch["label_set"] == "9 classes" else (lambda ys: [MERGE[l] for l in ys])
        ytr, yte, yall = conv(train.labels), conv(test.labels), conv(every_labels9)
        m = make_model(ch["classifier"], ch["features"], {"C": ch["C"]}).fit(Xtr, ytr)
        p = _aligned(m, m.predict_proba(Xte), labels)
        a_all = _metrics(yte, p, labels, ch["threshold"])
        a_seen = _metrics(*_subset(yte, p, [not u for u in is_unseen]), labels, ch["threshold"])
        a_unseen = _metrics(*_subset(yte, p, is_unseen), labels, ch["threshold"])
        pb = oof(ch["classifier"], ch["features"], {"C": ch["C"]}, Xall, yall, every_groups, labels)
        b_all = _metrics(yall, pb, labels, ch["threshold"])
        results.append({"key": key, **ch, "A_all": a_all, "A_seen": a_seen, "A_unseen": a_unseen, "B_all": b_all})
        print(f"[result] {key}: A macroF1={a_all['macro_f1']:.3f} (seen {a_seen['macro_f1']:.3f}, unseen "
              f"{a_unseen['macro_f1']:.3f}) | B macroF1={b_all['macro_f1']:.3f} | A cov@5%={a_all['coverage']:.2f} "
              f"wrong/ans={_f(a_all['wrong_rate_answered'])}", flush=True)

    (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    flat = []
    for r in results:
        for part in ("A_all", "A_seen", "A_unseen", "B_all"):
            flat.append({"label_set": r["label_set"], "classifier": r["classifier"], "features": r["features"],
                         "C": r["C"], "threshold": r["threshold"], "cv_macro_f1": r["cv_macro_f1"], "part": part,
                         **r[part]})
    with open(out / "summary.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(flat[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(flat)

    base = {"run_id": run_id, "timestamp_utc": now.isoformat(timespec="seconds"), "git_commit": commit,
            "git_dirty": dirty, "cv_folds": N_FOLDS, "cv_grouping": "GroupKFold by scenario_id; each too_vague "
            "ticket its own group", "cv_selection": "max out-of-fold macro F1 on train.csv", "seed": SEED,
            **versions(), "embedding_model": "", "embedding_model_revision": "",
            "train_file": "data/tickets/train.csv", "train_sha256": sha256(TICKETS / "train.csv"),
            "test_file": "data/tickets/test.csv", "test_sha256": sha256(TICKETS / "test.csv"),
            "n_train": len(train), "n_test": len(test)}
    rows = []
    for r in results:
        for proto, part in (("A benchmark split (test.csv)", "A_all"), ("B scenario-level split (all tickets)", "B_all")):
            x = r[part]
            notes = [f"protocol={proto}", f"features={r['features']}", f"labels={r['label_set']}",
                     f"healthscan=data/healthscan/scan.csv sha256={sha256(SCANS)[:12]}",
                     f"coverage={_f(x['coverage'])}", f"wrong_rate_answered={_f(x['wrong_rate_answered'])}"]
            if part == "A_all":
                notes += [f"unseen_coverage={_f(r['A_unseen']['coverage'])}",
                          f"unseen_wrong_rate_answered={_f(r['A_unseen']['wrong_rate_answered'])}"]
            rows.append({**base, "classifier": f"healthscan_exp:{r['classifier']}:{r['features']}:"
                         f"{'9cls' if r['label_set'] == '9 classes' else '5cls'}",
                         "hyperparameters": json.dumps({"C": r["C"]}), "n_test": x["n"],
                         "threshold": r["threshold"], "threshold_rule": "lowest threshold with OOF wrong/answered "
                         "<= 5%, else highest OOF precision", "cv_macro_f1": r["cv_macro_f1"], "cv_macro_f1_std": "",
                         "cv_accuracy": "", "test_accuracy": x["accuracy"], "test_macro_precision": x["macro_precision"],
                         "test_macro_recall": x["macro_recall"], "test_macro_f1": x["macro_f1"],
                         "test_abstain_rate": x["abstain_rate"], "test_accuracy_answered": x["accuracy_answered"],
                         "test_confidently_wrong_rate": x["confidently_wrong_rate"],
                         "unseen_accuracy": r["A_unseen"]["accuracy"] if part == "A_all" else x["accuracy"],
                         "unseen_macro_f1": r["A_unseen"]["macro_f1"] if part == "A_all" else x["macro_f1"],
                         "seen_accuracy": r["A_seen"]["accuracy"] if part == "A_all" else "",
                         "seen_macro_f1": r["A_seen"]["macro_f1"] if part == "A_all" else "",
                         "train_seconds_per_ticket": "", "predict_seconds_per_ticket": "",
                         "cv_seconds_total": cv_seconds, "model_size_bytes": "", "encoder_parameters": 0,
                         "notes": "; ".join(notes)})
    assert all(set(r) == set(EXPERIMENT_COLUMNS) for r in rows)
    append_experiments(rows)
    (OUT / "LATEST.txt").write_text(run_id + "\n", encoding="utf-8")
    print(f"run {run_id}: {out}")
    return run_id


def _f(x):
    return "-" if x is None else f"{x:.3f}"


if __name__ == "__main__":
    run()
    sys.exit(0)
