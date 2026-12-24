"""Ticket-classifier benchmark. Offline; no LLM API calls.

    python -m classifiers.run_benchmark                  # every classifier + the vote, new run_id
    python -m classifiers.run_benchmark --only naive_bayes logreg_tfidf
    python -m classifiers.run_benchmark --no-embeddings  # skip the sentence-transformers models
    python -m classifiers.run_benchmark --cv-only        # phase 1 only: train CV, no test, writes nothing

Phase 1 (train.csv only; every choice is fixed here):
1. Hyperparameters: grid search with GroupKFold on train.csv (groups = scenario_id; each
   too-vague ticket is its own group). Score = out-of-fold macro F1; ties -> first in grid.
2. Abstain thresholds from the out-of-fold probabilities at the chosen hyperparameters:
   - "cw5" (round 2, primary): lowest threshold with OOF wrong/answered <= 5 %, else the
     highest-precision threshold (metrics.choose_threshold_max_wrong);
   - "utility" (round 1, kept for comparison): max OOF utility +1 / 0 / -2.
3. Agreement vote: members = logreg_tfidf, linear_svm_calibrated and the embedding
   classifier with the best OOF macro F1. Answers when >= 2 of 3 agree. Nothing tuned.
All choices are written to runs/<run_id>/choices.json BEFORE test.csv is read.

Phase 2: fit each classifier on all of train.csv, predict test.csv once, evaluate.

Every run gets a new run_id and never overwrites earlier runs:
    eval/results/classifiers/runs/<run_id>/       choices.json, summary.csv, <classifier>.json,
                                                  cv_grid.csv, cv_folds.csv, thresholds.json, run.json
    eval/results/classifiers/predictions/<run_id>_<classifier>.csv   raw test predictions
    eval/results/classifiers/experiments.csv      appended rows: one per classifier per abstain rule
Paper tables and figures: python -m classifiers.paper (rebuilt from the stored predictions).
"""
import argparse
import csv
import hashlib
import io
import json
import pickle
import platform
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.model_selection import GroupKFold

from . import metrics as M
from .data import ABSTAIN, LABELS, ROOT, TICKETS, load_split, unseen_scenarios
from .models import EMBEDDING_MODELS, EMBEDDING_SPECS, SEED, Encoder, Spec, specs
from .vote import VOTE_THRESHOLD, agreement_vote

OUT = ROOT / "eval" / "results" / "classifiers"
N_FOLDS = 5
CV_GROUPING = "GroupKFold by scenario_id; each too_vague ticket its own group"
PRIMARY = "cw5"
POLICY_RULES = {
    "cw5": f"lowest threshold with OOF wrong/answered <= {M.MAX_WRONG_ANSWERED:.0%}, else highest OOF precision",
    "utility": f"max OOF utility, wrong cost {M.WRONG_COST:g}",
}
VOTE = "agreement_vote"
VOTE_FIXED = ["logreg_tfidf", "linear_svm_calibrated"]
VOTE_RULE = "answer only when >= 2 of 3 members agree (fixed, not tuned)"
EXPERIMENT_COLUMNS = [
    "run_id", "timestamp_utc", "git_commit", "git_dirty", "classifier", "hyperparameters", "cv_folds",
    "cv_grouping", "cv_selection", "seed", "python", "scikit_learn", "sentence_transformers", "torch", "numpy",
    "embedding_model", "embedding_model_revision", "train_file", "train_sha256", "test_file", "test_sha256",
    "n_train", "n_test", "threshold", "threshold_rule",
    "cv_macro_f1", "cv_macro_f1_std", "cv_accuracy",
    "test_accuracy", "test_macro_precision", "test_macro_recall", "test_macro_f1",
    "test_abstain_rate", "test_accuracy_answered", "test_confidently_wrong_rate",
    "unseen_accuracy", "unseen_macro_f1", "seen_accuracy", "seen_macro_f1",
    "train_seconds_per_ticket", "predict_seconds_per_ticket", "cv_seconds_total",
    "model_size_bytes", "encoder_parameters", "notes",
]


def set_seeds(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch
        torch.manual_seed(seed)
    except ImportError:
        pass


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_state() -> tuple[str, bool]:
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "classifiers", "data/tickets"],
                                    cwd=ROOT, capture_output=True, text=True).stdout.strip())
        return commit or "unknown", dirty
    except OSError:
        return "unknown", True


def versions() -> dict:
    v = {"python": platform.python_version()}
    for mod, key in (("sklearn", "scikit_learn"), ("sentence_transformers", "sentence_transformers"),
                     ("torch", "torch"), ("numpy", "numpy")):
        try:
            v[key] = __import__(mod).__version__
        except ImportError:
            v[key] = ""
    return v


def embedding_revision(name: str) -> str:
    """The cached Hugging Face snapshot (commit hash) the encoder was loaded from."""
    try:
        from huggingface_hub import try_to_load_from_cache
        p = try_to_load_from_cache(name, "config.json")
        if isinstance(p, str) and "snapshots" in Path(p).parts:
            parts = Path(p).parts
            return parts[parts.index("snapshots") + 1]
    except Exception:
        pass
    return "unknown"


# ------------------------------------------------------------------ phase 1: CV (train only)

def oof(spec: Spec, params: dict, texts, labels, groups) -> tuple[np.ndarray, list[dict]]:
    """Out-of-fold probabilities and per-fold scores for one parameter setting."""
    proba = np.zeros((len(texts), len(LABELS)))
    folds = []
    for k, (tr, va) in enumerate(GroupKFold(n_splits=N_FOLDS).split(texts, labels, groups)):
        model = spec.make(params)
        model.fit([texts[i] for i in tr], [labels[i] for i in tr], [groups[i] for i in tr])
        proba[va] = model.predict_proba([texts[i] for i in va])
        y, pred = [labels[i] for i in va], [LABELS[j] for j in proba[va].argmax(1)]
        m = M.classification_metrics(y, pred, LABELS)
        folds.append({"fold": k, "n_val": len(va), "val_scenarios": len({groups[i] for i in va}),
                      "train_classes": len({labels[i] for i in tr}), "accuracy": m["accuracy"],
                      "macro_f1": m["macro_f1"]})
    return proba, folds


def thresholds_for(labels: list[str], proba: np.ndarray) -> dict:
    """Both abstain rules from out-of-fold probabilities."""
    out = {}
    pol = M.choose_threshold_max_wrong(labels, proba, LABELS)
    out["cw5"] = {"threshold": pol["threshold"], "rule": POLICY_RULES["cw5"], "reached": pol["reached"],
                  "reason": pol["reason"],
                  "oof": M.abstain_metrics(labels, M.apply_threshold(proba, LABELS, pol["threshold"]))}
    t = M.choose_threshold(labels, proba, LABELS)
    at = M.abstain_metrics(labels, M.apply_threshold(proba, LABELS, t))
    at0 = M.abstain_metrics(labels, M.apply_threshold(proba, LABELS, 0.0))
    out["utility"] = {
        "threshold": t, "rule": POLICY_RULES["utility"],
        "reason": (f"maximises out-of-fold utility (+1 correct, 0 abstain, -{M.WRONG_COST:g} wrong) over thresholds "
                   f"{M.THRESHOLD_GRID[0]}..{M.THRESHOLD_GRID[-1]} step 0.05 (ties -> lower): utility "
                   f"{at['utility']:.3f} at {t} vs {at0['utility']:.3f} with no abstention; "
                   f"OOF abstain rate {at['abstain_rate']:.2f}, OOF accuracy on answered "
                   f"{(at['accuracy_answered'] or 0):.3f}"),
        "oof": at}
    return out


def select(spec: Spec, train) -> dict:
    texts, labels, groups = train.texts, train.labels, train.groups()
    grid_rows, best = [], None
    t0 = time.perf_counter()
    for params in spec.grid:
        proba, folds = oof(spec, params, texts, labels, groups)
        pred = [LABELS[j] for j in proba.argmax(1)]
        m = M.classification_metrics(labels, pred, LABELS)
        f1s = [f["macro_f1"] for f in folds]
        row = {"params": params, "oof_macro_f1": m["macro_f1"], "oof_accuracy": m["accuracy"],
               "fold_macro_f1_mean": float(np.mean(f1s)), "fold_macro_f1_std": float(np.std(f1s)), "folds": folds}
        grid_rows.append(row)
        if best is None or row["oof_macro_f1"] > best[0]["oof_macro_f1"] + 1e-12:
            best = (row, proba)
    row, proba = best
    return {"grid": grid_rows, "best": row, "oof_proba": proba, "policies": thresholds_for(labels, proba),
            "cv_seconds": time.perf_counter() - t0}


def choose_vote_members(sels: dict) -> tuple[list[str], str] | None:
    """LogReg + calibrated SVM + the embedding classifier with the best OOF macro F1 (train CV)."""
    emb = [n for n in EMBEDDING_SPECS if n in sels]
    if not emb or not all(n in sels for n in VOTE_FIXED):
        return None
    best = max(emb, key=lambda n: (sels[n]["best"]["oof_macro_f1"], -emb.index(n)))
    reason = ("best embedding classifier by out-of-fold macro F1 on train: " +
              ", ".join(f"{n} {sels[n]['best']['oof_macro_f1']:.3f}" for n in emb) + f" -> {best}")
    return [*VOTE_FIXED, best], reason


def vote_cv(sels: dict, members: list[str], labels: list[str]) -> dict:
    v = agreement_vote([sels[m]["oof_proba"] for m in members], LABELS)
    m = M.classification_metrics(labels, v["forced"], LABELS)
    return {"oof_macro_f1": m["macro_f1"], "oof_accuracy": m["accuracy"],
            "oof": M.abstain_metrics(labels, v["final"])}


def cv_summary_lines(sels: dict, vote: dict | None) -> list[str]:
    lines = []
    for n, s in sels.items():
        c, u = s["policies"]["cw5"], s["policies"]["utility"]
        lines.append(f"[{n}] {s['best']['params']} cv_macro_f1={s['best']['oof_macro_f1']:.3f} | cw5 t={c['threshold']} "
                     f"reached={c['reached']} oof_coverage={c['oof']['coverage']:.2f} "
                     f"oof_wrong/answered={_f(c['oof']['wrong_rate_answered'])} | utility t={u['threshold']} "
                     f"oof_coverage={u['oof']['coverage']:.2f}")
    if vote:
        o = vote["cv"]["oof"]
        lines.append(f"[{VOTE}] members={vote['members']} cv_macro_f1={vote['cv']['oof_macro_f1']:.3f} "
                     f"oof_coverage={o['coverage']:.2f} oof_wrong/answered={_f(o['wrong_rate_answered'])}")
    return lines


def _f(x):
    return "-" if x is None else f"{x:.3f}"


# ------------------------------------------------------------------ phase 2: final fit + evaluation

def model_size(model) -> tuple[int, int]:
    """(bytes of the pickled fitted model, encoder parameters or 0). For embedding models the
    frozen encoder's float32 weights are included."""
    enc = getattr(model, "encoder", None)
    if enc is not None:
        params = sum(p.numel() for p in enc.model.parameters())
        return len(pickle.dumps(model.head)) + params * 4, params
    fitted = getattr(model, "est", None) or getattr(model, "kw", None)  # not the wrapper (holds a lambda)
    return len(pickle.dumps(fitted)), 0


def evaluate(train, test, pred: list[str], finals: dict[str, list[str]], thresholds: dict[str, float],
             proba: np.ndarray | None = None) -> dict:
    """pred: label without abstention; finals: {policy: final labels incl. "not sure"}."""
    y = test.labels
    unseen = unseen_scenarios(train, test)
    is_unseen = [s in unseen for s in test.scenarios]

    def subset(labels_, mask):
        return [a for a, k in zip(labels_, mask) if k]

    def part(mask, final):
        t, p, a = subset(y, mask), subset(pred, mask), subset(final, mask)
        m = M.classification_metrics(t, p, [lab for lab in LABELS if lab in t])
        return {"n": len(t), "accuracy": m["accuracy"], "macro_f1": m["macro_f1"],
                **{k: v for k, v in M.abstain_metrics(t, a).items() if k != "n"}}

    seen_mask = [not u for u in is_unseen]
    policies = {}
    for name, final in finals.items():
        policies[name] = {"threshold": thresholds[name], **M.abstain_metrics(y, final),
                          "unseen": part(is_unseen, final), "seen": part(seen_mask, final),
                          "by_language": M.by_group(test.languages, y, pred, final, LABELS),
                          "by_style": M.by_group(test.styles, y, pred, final, LABELS)}
    primary = finals[PRIMARY]
    cm = M.confusion(y, pred, LABELS)
    return {
        "overall": M.classification_metrics(y, pred, LABELS),
        "primary_policy": PRIMARY,
        "policies": policies,
        "abstain": {"threshold": thresholds[PRIMARY], **M.abstain_metrics(y, primary)},
        "coverage_table": M.coverage_table(y, proba, LABELS) if proba is not None else None,
        "by_language": M.by_group(test.languages, y, pred, primary, LABELS),
        "by_style": M.by_group(test.styles, y, pred, primary, LABELS),
        "unseen_vs_seen": {"unseen_scenarios": sorted(unseen),
                           "unseen": part(is_unseen, primary), "seen": part(seen_mask, primary),
                           "note": "too_vague tickets have no scenario and are counted as 'seen'; "
                                   f"abstain metrics use the {PRIMARY} policy"},
        "confusion_matrix": {"labels": LABELS, "matrix": cm.tolist()},
        "hardest_pairs": M.hardest_pairs(cm, LABELS),
    }


def write_predictions(path: Path, test, proba: np.ndarray, pred: list[str], finals: dict[str, list[str]]) -> None:
    """final_label / abstained follow the primary (cw5) rule; final_label_utility the round-1 rule."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "true_label", "predicted_label", "top_probability", "abstained", "final_label",
                    "final_label_utility", "language", "style", "scenario_id", *[f"p_{lab}" for lab in LABELS]])
        for i in range(len(test)):
            w.writerow([test.ids[i], test.labels[i], pred[i], f"{proba[i].max():.6f}",
                        "yes" if finals[PRIMARY][i] == ABSTAIN else "no", finals[PRIMARY][i], finals["utility"][i],
                        test.languages[i], test.styles[i], test.scenarios[i], *[f"{x:.6f}" for x in proba[i]]])


def append_experiments(rows: list[dict]) -> None:
    path = OUT / "experiments.csv"
    exists = path.exists()
    if exists:
        with open(path, encoding="utf-8", newline="") as f:
            header = next(csv.reader(f), [])
        if header != EXPERIMENT_COLUMNS:
            raise RuntimeError(f"{path} has different columns; refusing to append (old rows are never rewritten)")
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=EXPERIMENT_COLUMNS, lineterminator="\n")
        if not exists:
            w.writeheader()
        w.writerows(rows)


def experiment_rows(base: dict, name: str, params, res: dict, cv: dict, timing: dict, emb_model: str,
                    emb_rev: str, dirty: bool, rules: dict[str, str], extra_note: str = "") -> list[dict]:
    """One row per abstain rule. test_confidently_wrong_rate keeps its round-1 meaning (wrong / ALL
    tickets); wrong / answered = 1 - test_accuracy_answered and is also written to notes."""
    o, rows = res["overall"], []
    for pol, rule in rules.items():
        a = res["policies"][pol]
        note = [f"abstain_policy={pol}", f"coverage={_f(a['coverage'])}",
                f"wrong_rate_answered={_f(a['wrong_rate_answered'])}",
                f"unseen_coverage={_f(a['unseen']['coverage'])}",
                f"unseen_wrong_rate_answered={_f(a['unseen']['wrong_rate_answered'])}",
                f"seen_coverage={_f(a['seen']['coverage'])}",
                f"seen_wrong_rate_answered={_f(a['seen']['wrong_rate_answered'])}"]
        if extra_note:
            note.append(extra_note)
        if dirty:
            note.append("git tree dirty")
        rows.append({**base, "classifier": name, "hyperparameters": json.dumps(params, sort_keys=True),
                     "embedding_model": emb_model, "embedding_model_revision": emb_rev,
                     "threshold": a["threshold"], "threshold_rule": rule,
                     "cv_macro_f1": cv.get("oof_macro_f1"), "cv_macro_f1_std": cv.get("fold_macro_f1_std", ""),
                     "cv_accuracy": cv.get("oof_accuracy"),
                     "test_accuracy": o["accuracy"], "test_macro_precision": o["macro_precision"],
                     "test_macro_recall": o["macro_recall"], "test_macro_f1": o["macro_f1"],
                     "test_abstain_rate": a["abstain_rate"], "test_accuracy_answered": a["accuracy_answered"],
                     "test_confidently_wrong_rate": a["confidently_wrong_rate"],
                     "unseen_accuracy": a["unseen"]["accuracy"], "unseen_macro_f1": a["unseen"]["macro_f1"],
                     "seen_accuracy": a["seen"]["accuracy"], "seen_macro_f1": a["seen"]["macro_f1"],
                     "train_seconds_per_ticket": timing["train_seconds_per_ticket"],
                     "predict_seconds_per_ticket": timing["predict_seconds_per_ticket"],
                     "cv_seconds_total": timing["cv_seconds_total"], "model_size_bytes": timing["model_size_bytes"],
                     "encoder_parameters": timing["encoder_parameters"], "notes": "; ".join(note)})
    return rows


def load_encoders(only: list[str] | None, embeddings: bool) -> dict:
    if not embeddings:
        return {}
    want = {"e5_small": ["embeddings_logreg", "knn_e5_small"], "e5_base": ["embeddings_base_logreg", "knn_e5_base"]}
    encs = {}
    for key, names in want.items():
        if only and not set(names) & set(only) and VOTE not in only:
            continue
        try:
            encs[key] = Encoder(EMBEDDING_MODELS[key])  # downloads the model on first use
        except Exception as e:
            raise SystemExit(f"STOP: embedding model {EMBEDDING_MODELS[key]} could not be loaded "
                             f"({type(e).__name__}: {str(e)[:300]}). Not substituting another model.")
    return encs


def run(only: list[str] | None = None, embeddings: bool = True, cv_only: bool = False,
        cv_out: Path | None = None) -> str | None:
    set_seeds()
    train = load_split("train")
    commit, dirty = git_state()
    now = datetime.now(timezone.utc)
    run_id = f"{now:%Y%m%d-%H%M%S}-{commit[:7]}"
    vers = versions()
    encs = load_encoders(only, embeddings)
    revs = {key: embedding_revision(EMBEDDING_MODELS[key]) for key in encs}
    all_specs = [s for s in specs(encoders={k: (lambda e=e: e) for k, e in encs.items()})
                 if not only or s.name in only or (VOTE in only and (s.name in VOTE_FIXED or s.name in EMBEDDING_SPECS))]

    # ---------------- phase 1: every choice, on train CV only
    sels = {}
    for spec in all_specs:
        print(f"[{spec.name}] CV over {len(spec.grid)} setting(s) ...", flush=True)
        set_seeds()
        sels[spec.name] = select(spec, train)
    vote = None
    if not only or VOTE in only:
        chosen = choose_vote_members(sels)
        if chosen:
            members, reason = chosen
            vote = {"members": members, "member_reason": reason, "rule": VOTE_RULE,
                    "cv": vote_cv(sels, members, train.labels)}
    choices = {
        "run_id": run_id, "fixed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "written after train cross-validation and before test.csv was read",
        "classifiers": {n: {"hyperparameters": s["best"]["params"], "cv_macro_f1": s["best"]["oof_macro_f1"],
                            "thresholds": {p: {k: v for k, v in d.items()} for p, d in s["policies"].items()}}
                        for n, s in sels.items()},
        "agreement_vote": vote,
        "embedding_models": {EMBEDDING_MODELS[k]: revs[k] for k in encs},
    }
    for line in cv_summary_lines(sels, vote):
        print(line, flush=True)
    if cv_only:
        if cv_out:
            Path(cv_out).write_text(json.dumps(choices, indent=2), encoding="utf-8")
            print(f"CV-only: choices written to {cv_out}; test.csv was not read")
        else:
            print("CV-only: test.csv was not read; nothing written")
        return None

    run_dir = OUT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier run
    (OUT / "predictions").mkdir(parents=True, exist_ok=True)
    (run_dir / "choices.json").write_text(json.dumps(choices, indent=2), encoding="utf-8")

    # ---------------- phase 2: test, once per finished configuration
    test = load_split("test")
    base = {"run_id": run_id, "timestamp_utc": now.isoformat(timespec="seconds"), "git_commit": commit,
            "git_dirty": dirty, "cv_folds": N_FOLDS, "cv_grouping": CV_GROUPING,
            "cv_selection": "max out-of-fold macro F1; ties -> first grid entry", "seed": SEED, **vers,
            "train_file": "data/tickets/train.csv", "train_sha256": sha256(TICKETS / "train.csv"),
            "test_file": "data/tickets/test.csv", "test_sha256": sha256(TICKETS / "test.csv"),
            "n_train": len(train), "n_test": len(test)}
    summary, exp_rows, grid_csv, fold_csv, thresholds = [], [], [], [], {}
    test_proba, timings = {}, {}
    for spec in all_specs:
        sel = sels[spec.name]
        params = sel["best"]["params"]
        set_seeds()
        model = spec.make(params)
        if hasattr(model, "use_cache"):
            model.use_cache = False  # time real encoding, not the CV cache
        t0 = time.perf_counter()
        model.fit(train.texts, train.labels, train.groups())
        t_fit = time.perf_counter() - t0
        t0 = time.perf_counter()
        proba = model.predict_proba(test.texts)
        t_pred = time.perf_counter() - t0
        size, enc_params = model_size(model)
        test_proba[spec.name] = proba

        pred = [LABELS[j] for j in proba.argmax(1)]
        thr = {p: d["threshold"] for p, d in sel["policies"].items()}
        finals = {p: M.apply_threshold(proba, LABELS, t) for p, t in thr.items()}
        res = evaluate(train, test, pred, finals, thr, proba)
        write_predictions(OUT / "predictions" / f"{run_id}_{spec.name}.csv", test, proba, pred, finals)
        thresholds[spec.name] = sel["policies"]
        for g in sel["grid"]:
            grid_csv.append({"classifier": spec.name, "params": json.dumps(g["params"]), "oof_macro_f1": g["oof_macro_f1"],
                             "oof_accuracy": g["oof_accuracy"], "fold_macro_f1_mean": g["fold_macro_f1_mean"],
                             "fold_macro_f1_std": g["fold_macro_f1_std"], "chosen": g is sel["best"]})
        for f in sel["best"]["folds"]:
            fold_csv.append({"classifier": spec.name, "params": json.dumps(params), **f})

        timing = {"train_seconds_total": t_fit, "predict_seconds_total": t_pred,
                  "train_seconds_per_ticket": t_fit / len(train), "predict_seconds_per_ticket": t_pred / len(test),
                  "cv_seconds_total": sel["cv_seconds"], "model_size_bytes": size, "encoder_parameters": enc_params,
                  "note": ("embedding model: times include encoding the texts on CPU" if enc_params else "")}
        timings[spec.name] = timing
        emb_model = EMBEDDING_MODELS[spec.encoder_key] if spec.encoder_key else None
        emb_rev = revs.get(spec.encoder_key) if spec.encoder_key else None
        detail = {"run_id": run_id, "classifier": spec.name, "title": spec.title, "hyperparameters": params,
                  "learns": spec.learns, "embedding_model": emb_model, "embedding_model_revision": emb_rev,
                  "cv": {"folds": N_FOLDS, "grouping": CV_GROUPING, "chosen": sel["best"],
                         "grid": [{k: v for k, v in g.items() if k != "folds"} for g in sel["grid"]]},
                  "thresholds": sel["policies"], "threshold": sel["policies"][PRIMARY],
                  "test": res, "timing": timing, "provenance": base}
        (run_dir / f"{spec.name}.json").write_text(json.dumps(detail, indent=2), encoding="utf-8")
        summary.append(summary_row(spec.name, res, sel["best"]["oof_macro_f1"], timing))
        exp_rows += experiment_rows(base, spec.name, params, res, sel["best"], timing, emb_model or "", emb_rev or "",
                                    dirty, {p: d["rule"] for p, d in sel["policies"].items()},
                                    extra_note=f"cw5_target_reached={'yes' if sel['policies']['cw5']['reached'] else 'no'}")
        print_result(spec.name, params, sel["best"]["oof_macro_f1"], res)

    if vote:
        members = vote["members"]
        v = agreement_vote([test_proba[m] for m in members], LABELS)
        finals = {PRIMARY: v["final"], "utility": v["final"]}
        thr = {PRIMARY: VOTE_THRESHOLD, "utility": VOTE_THRESHOLD}
        res = evaluate(train, test, v["forced"], finals, thr, v["share"])
        write_predictions(OUT / "predictions" / f"{run_id}_{VOTE}.csv", test, v["share"], v["forced"], finals)
        encs_used = {next(s.encoder_key for s in all_specs if s.name == m) for m in members} - {None}
        timing = {k: sum(timings[m][k] for m in members) for k in
                  ("train_seconds_total", "predict_seconds_total", "train_seconds_per_ticket",
                   "predict_seconds_per_ticket", "cv_seconds_total", "model_size_bytes")}
        timing["encoder_parameters"] = max(timings[m]["encoder_parameters"] for m in members)
        timing["note"] = "sum over the three members (each fitted and timed separately)"
        detail = {"run_id": run_id, "classifier": VOTE, "title": "Agreement vote (2 of 3)", "members": members,
                  "member_reason": vote["member_reason"], "rule": VOTE_RULE, "hyperparameters": {"members": members},
                  "learns": True, "embedding_model": ", ".join(EMBEDDING_MODELS[k] for k in sorted(encs_used)),
                  "cv": {"oof_macro_f1": vote["cv"]["oof_macro_f1"], "oof_accuracy": vote["cv"]["oof_accuracy"],
                         "oof_at_rule": vote["cv"]["oof"]},
                  "thresholds": {PRIMARY: {"threshold": VOTE_THRESHOLD, "rule": VOTE_RULE},
                                 "utility": {"threshold": VOTE_THRESHOLD, "rule": VOTE_RULE}},
                  "threshold": {"threshold": VOTE_THRESHOLD, "rule": VOTE_RULE},
                  "agreement_counts": {str(k): v["agree"].count(k) for k in (1, 2, 3)},
                  "test": res, "timing": timing, "provenance": base,
                  "note": ("stored 'probabilities' are vote shares (votes / 3); predicted_label without abstention "
                           "is the majority label, or the members' mean-probability argmax when all disagree")}
        (run_dir / f"{VOTE}.json").write_text(json.dumps(detail, indent=2), encoding="utf-8")
        thresholds[VOTE] = detail["thresholds"]
        summary.append(summary_row(VOTE, res, vote["cv"]["oof_macro_f1"], timing))
        exp_rows += experiment_rows(base, VOTE, {"members": members}, res,
                                    {"oof_macro_f1": vote["cv"]["oof_macro_f1"], "oof_accuracy": vote["cv"]["oof_accuracy"]},
                                    timing, detail["embedding_model"],
                                    ", ".join(revs[k] for k in sorted(encs_used)), dirty, {PRIMARY: VOTE_RULE})
        print_result(VOTE, {"members": members}, vote["cv"]["oof_macro_f1"], res)

    def write_csv(name, rows):
        if rows:
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
            (run_dir / name).write_text(buf.getvalue(), encoding="utf-8")

    write_csv("summary.csv", summary)
    write_csv("cv_grid.csv", grid_csv)
    write_csv("cv_folds.csv", fold_csv)
    (run_dir / "thresholds.json").write_text(json.dumps(thresholds, indent=2), encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps({
        **base, "classifiers": [s["classifier"] for s in summary], "primary_abstain_policy": PRIMARY,
        "abstain_policies": POLICY_RULES, "embedding_models": {EMBEDDING_MODELS[k]: revs[k] for k in encs},
        "command": " ".join(["python -m classifiers.run_benchmark", *sys.argv[1:]])}, indent=2), encoding="utf-8")
    append_experiments(exp_rows)
    (OUT / "LATEST.txt").write_text(run_id + "\n", encoding="utf-8")
    print(f"run {run_id}: {run_dir}")
    return run_id


def summary_row(name: str, res: dict, cv_f1: float, timing: dict) -> dict:
    o, c, u = res["overall"], res["policies"][PRIMARY], res["policies"]["utility"]
    return {"classifier": name, "accuracy": o["accuracy"], "macro_precision": o["macro_precision"],
            "macro_recall": o["macro_recall"], "macro_f1": o["macro_f1"], "cv_macro_f1": cv_f1,
            "cw5_threshold": c["threshold"], "cw5_coverage": c["coverage"], "cw5_accuracy_answered": c["accuracy_answered"],
            "cw5_wrong_rate_answered": c["wrong_rate_answered"],
            "cw5_unseen_coverage": c["unseen"]["coverage"], "cw5_unseen_wrong_rate_answered": c["unseen"]["wrong_rate_answered"],
            "cw5_seen_coverage": c["seen"]["coverage"], "cw5_seen_wrong_rate_answered": c["seen"]["wrong_rate_answered"],
            "utility_threshold": u["threshold"], "utility_coverage": u["coverage"],
            "utility_accuracy_answered": u["accuracy_answered"], "utility_wrong_rate_answered": u["wrong_rate_answered"],
            "unseen_macro_f1": c["unseen"]["macro_f1"], "seen_macro_f1": c["seen"]["macro_f1"],
            "train_ms_per_ticket": 1000 * timing["train_seconds_per_ticket"],
            "predict_ms_per_ticket": 1000 * timing["predict_seconds_per_ticket"],
            "model_size_bytes": timing["model_size_bytes"]}


def print_result(name, params, cv_f1, res) -> None:
    o, c = res["overall"], res["policies"][PRIMARY]
    print(f"[{name}] {params} cv_macro_f1={cv_f1:.3f} test_macro_f1={o['macro_f1']:.3f} | cw5 t={c['threshold']:.3f} "
          f"coverage={c['coverage']:.2f} acc_answered={_f(c['accuracy_answered'])} "
          f"wrong/answered={_f(c['wrong_rate_answered'])}", flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Ticket-classifier benchmark (offline).")
    p.add_argument("--only", nargs="+", help=f"classifier names to run ({VOTE} pulls in its candidate members)")
    p.add_argument("--no-embeddings", action="store_true")
    p.add_argument("--cv-only", action="store_true", help="train CV and choices only; test.csv is not read")
    p.add_argument("--cv-out", type=Path, help="with --cv-only: write the choices JSON here")
    a = p.parse_args(argv)
    run(a.only, not a.no_embeddings, a.cv_only, a.cv_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
