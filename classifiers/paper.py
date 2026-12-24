"""Paper-ready tables and figures, rebuilt from a stored benchmark run (no retraining).

    python -m classifiers.paper                 # run in FINAL.txt, else LATEST.txt
    python -m classifiers.paper --run <run_id>

Metrics are recomputed from eval/results/classifiers/predictions/<run_id>_<clf>.csv and
checked against the run's JSON; thresholds, timing and model size come from the JSON.
Round-2 runs have two abstain rules ("cw5", primary, and "utility", round 1); round-1 runs
only "utility". Output: eval/results/classifiers/paper/<run_id>/ (CSV, Markdown, LaTeX,
PNG at 300 dpi).

Confidently-wrong rates: "CW/answered" = answered and wrong / answered tickets (round-2
definition); "CW/all" = answered and wrong / all tickets (round-1 definition).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

from . import metrics as M
from .data import LABELS as CURRENT_LABELS

# Classes of the run being built: read from its prediction files (p_<class> columns), so a run
# made before stock_config / pricing were added (9 classes) still builds. Set by build().
LABELS = list(CURRENT_LABELS)
from .run_benchmark import OUT

ORDER = ["majority", "keyword_rules", "naive_bayes", "logreg_tfidf", "linear_svm_calibrated", "logreg_char",
         "embeddings_logreg", "embeddings_base_logreg", "knn_e5_small", "knn_e5_base", "agreement_vote"]
NAMES = {"majority": "Majority class", "keyword_rules": "Keyword rules (author-informed)",
         "naive_bayes": "Naive Bayes", "logreg_tfidf": "LogReg (TF-IDF word+char)",
         "linear_svm_calibrated": "Linear SVM (cal.)", "logreg_char": "LogReg (TF-IDF char only)",
         "embeddings_logreg": "e5-small + LogReg", "embeddings_base_logreg": "e5-base + LogReg",
         "knn_e5_small": "e5-small + kNN", "knn_e5_base": "e5-base + kNN", "agreement_vote": "Agreement vote (2 of 3)"}
NOT_LEARNED = {"majority", "keyword_rules"}
POLICY_NAMES = {"cw5": "CW/answered <= 5% (round 2)", "utility": "max utility +1/0/-2 (round 1)"}
CLASS_NAMES = {"access_rights": "access rights", "email": "email", "no_fault": "no fault",
               "payment_reconciliation": "payment reconc.", "product_config": "product config",
               "scheduled_job": "scheduled job", "settings": "settings", "tax_config": "tax config",
               "too_vague": "too vague", "stock_config": "stock config", "pricing": "pricing"}
LANG_NAMES = {"en": "English", "roman_urdu": "Roman Urdu", "mixed": "mixed"}


def run_id_default() -> str:
    for name in ("FINAL.txt", "LATEST.txt"):
        p = OUT / name
        if p.exists() and p.read_text(encoding="utf-8").strip():
            return p.read_text(encoding="utf-8").strip().splitlines()[0]
    raise SystemExit("no run found: run python -m classifiers.run_benchmark first")


def load_predictions(run_id: str, clf: str) -> dict:
    with open(OUT / "predictions" / f"{run_id}_{clf}.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    proba = np.array([[float(r[f"p_{lab}"]) for lab in LABELS] for r in rows])
    if "final_label_utility" in rows[0]:  # round 2: final_label is the cw5 rule
        finals = {"cw5": [r["final_label"] for r in rows], "utility": [r["final_label_utility"] for r in rows]}
    else:                                 # round 1: final_label is the utility rule
        finals = {"utility": [r["final_label"] for r in rows]}
    return {"rows": rows, "y": [r["true_label"] for r in rows], "pred": [r["predicted_label"] for r in rows],
            "finals": finals, "final": finals.get("cw5", finals["utility"]), "proba": proba,
            "language": [r["language"] for r in rows], "style": [r["style"] for r in rows],
            "scenario": [r["scenario_id"] for r in rows]}


def fmt(x, digits=3):
    if x is None:
        return "-"
    return f"{x:.{digits}f}" if isinstance(x, float) else str(x)


def write_table(base: Path, header: list[str], rows: list[list], caption: str, label: str) -> None:
    """Same table as CSV, Markdown and LaTeX (booktabs)."""
    with open(base.with_suffix(".csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    md = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    md += ["| " + " | ".join(fmt(c) for c in r) + " |" for r in rows]
    base.with_suffix(".md").write_text(f"**{caption}**\n\n" + "\n".join(md) + "\n", encoding="utf-8")
    esc = lambda s: (str(s).replace("\\", "\\textbackslash{}").replace("_", "\\_").replace("%", "\\%")  # noqa: E731
                     .replace("&", "\\&").replace("<=", "$\\le$"))
    tex = ["\\begin{table}[t]", "\\centering", "\\small", f"\\caption{{{esc(caption)}}}", f"\\label{{{label}}}",
           "\\begin{tabular}{l" + "r" * (len(header) - 1) + "}", "\\toprule",
           " & ".join(esc(h) for h in header) + " \\\\", "\\midrule"]
    tex += [" & ".join(esc(fmt(c)) for c in r) + " \\\\" for r in rows]
    tex += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    base.with_suffix(".tex").write_text("\n".join(tex) + "\n", encoding="utf-8")


def subset_metrics(p: dict, mask: list[bool], final: list[str]) -> dict:
    t = [a for a, k in zip(p["y"], mask) if k]
    pr = [a for a, k in zip(p["pred"], mask) if k]
    fi = [a for a, k in zip(final, mask) if k]
    cm = M.classification_metrics(t, pr, [lab for lab in LABELS if lab in t])
    return {"n": len(t), "accuracy": cm["accuracy"], "macro_f1": cm["macro_f1"], **M.abstain_metrics(t, fi)}


def plot_confusion(plt, cm, title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    im = ax.imshow(cm, cmap="Blues")
    ticks = [CLASS_NAMES[lab] for lab in LABELS]
    ax.set_xticks(range(len(LABELS)), ticks, rotation=45, ha="right", fontsize=7)
    ax.set_yticks(range(len(LABELS)), ticks, fontsize=7)
    ax.set_xlabel("Predicted class")
    ax.set_ylabel("True class")
    ax.set_title(title, fontsize=8)
    for i in range(len(LABELS)):
        for j in range(len(LABELS)):
            if cm[i, j]:
                ax.text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=7,
                        color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.colorbar(im, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(path, dpi=300)
    plt.close(fig)


def run_labels(run_id: str, clf: str) -> list[str]:
    with open(OUT / "predictions" / f"{run_id}_{clf}.csv", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    present = {c[2:] for c in header if c.startswith("p_")}
    return [lab for lab in CURRENT_LABELS if lab in present]


def build(run_id: str) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    run_dir = OUT / "runs" / run_id
    out = OUT / "paper" / run_id
    out.mkdir(parents=True, exist_ok=True)
    clfs = [c for c in ORDER if (run_dir / f"{c}.json").exists()]
    LABELS[:] = run_labels(run_id, clfs[0])  # the classes this run was made with
    info = {c: json.loads((run_dir / f"{c}.json").read_text(encoding="utf-8")) for c in clfs}
    preds = {c: load_predictions(run_id, c) for c in clfs}
    policies = list(preds[clfs[0]]["finals"])
    primary = policies[0]
    unseen = set(info[clfs[0]]["test"]["unseen_vs_seen"]["unseen_scenarios"])
    n_test = len(preds[clfs[0]]["y"])
    is_unseen = [s in unseen for s in preds[clfs[0]]["scenario"]]
    is_seen = [not u for u in is_unseen]
    everyone = [True] * n_test

    def thresholds(c):
        js = info[c]
        return js.get("thresholds") or {"utility": js["threshold"]}

    def cv_f1(c):
        cv = info[c]["cv"]
        return cv["chosen"]["oof_macro_f1"] if "chosen" in cv else cv.get("oof_macro_f1")

    # ---------------- main table (primary abstain rule)
    main_rows, recomputed, pol = [], {}, {}
    for c in clfs:
        p, js = preds[c], info[c]
        o = M.classification_metrics(p["y"], p["pred"], LABELS)
        if abs(o["macro_f1"] - js["test"]["overall"]["macro_f1"]) > 1e-9:
            raise SystemExit(f"{c}: macro F1 from predictions differs from the run JSON")
        recomputed[c] = o
        pol[c] = {k: {"all": subset_metrics(p, everyone, f), "unseen": subset_metrics(p, is_unseen, f),
                      "seen": subset_metrics(p, is_seen, f)} for k, f in p["finals"].items()}
        a, tm = pol[c][primary]["all"], js["timing"]
        main_rows.append([NAMES[c], o["accuracy"], o["macro_precision"], o["macro_recall"], o["macro_f1"], cv_f1(c),
                          round(thresholds(c)[primary]["threshold"], 3), a["coverage"], a["accuracy_answered"],
                          a["wrong_rate_answered"], pol[c][primary]["unseen"]["macro_f1"],
                          pol[c][primary]["seen"]["macro_f1"],
                          round(1000 * tm["train_seconds_per_ticket"], 3), round(1000 * tm["predict_seconds_per_ticket"], 3),
                          round(tm["model_size_bytes"] / 1e6, 3)])
    write_table(out / "main_results",
                ["Classifier", "Acc", "Macro-P", "Macro-R", "Macro-F1", "CV Macro-F1", "Threshold", "Coverage",
                 "Acc (answered)", "CW/answered", "F1 unseen", "F1 seen", "Train ms/ticket", "Predict ms/ticket",
                 "Size MB"],
                main_rows, f"Ticket classification on the synthetic test set (n={n_test}, 9 classes). Accuracy and "
                "P/R/F1 without abstention; coverage, accuracy on answered and CW/answered (answered and wrong / "
                f"answered) at the CV-chosen abstain rule '{POLICY_NAMES[primary]}'. Keyword rules are "
                "author-informed (same author as the tickets).", "tab:classifier-main")

    # ---------------- abstain rules side by side, overall and seen / unseen
    rows = []
    for c in clfs:
        for k in policies:
            th = thresholds(c)[k]
            a = pol[c][k]["all"]
            reached = th.get("reached")
            rows.append([NAMES[c], POLICY_NAMES[k], round(th["threshold"], 3),
                         "-" if reached is None else ("yes" if reached else "no"), a["coverage"],
                         a["accuracy_answered"], a["wrong_rate_answered"], a["confidently_wrong_rate"]])
    write_table(out / "abstain_rules", ["Classifier", "Abstain rule", "Threshold", "5% reached on CV", "Coverage",
                                        "Acc (answered)", "CW/answered", "CW/all"], rows,
                "Test results under both abstain rules; thresholds chosen on out-of-fold train predictions only. "
                "'5% reached on CV': whether any threshold met CW/answered <= 5% out-of-fold (else the "
                "highest-precision threshold is used). The agreement vote has one fixed rule (2 of 3 agree).",
                "tab:abstain-rules")
    for k in policies:
        rows = []
        for c in clfs:
            u, s = pol[c][k]["unseen"], pol[c][k]["seen"]
            rows.append([NAMES[c], u["coverage"], u["accuracy_answered"], u["wrong_rate_answered"],
                         s["coverage"], s["accuracy_answered"], s["wrong_rate_answered"]])
        write_table(out / f"seen_unseen_{k}", ["Classifier", "Coverage unseen", "Acc ans. unseen", "CW/ans. unseen",
                                               "Coverage seen", "Acc ans. seen", "CW/ans. seen"], rows,
                    f"Abstain rule '{POLICY_NAMES[k]}' on test tickets from scenarios never seen in training "
                    f"(n={sum(is_unseen)}) vs scenarios also in training (n={sum(is_seen)}, incl. too-vague).",
                    f"tab:seen-unseen-{k}")

    # ---------------- per class
    write_table(out / "per_class_f1", ["Class", "Support", *[NAMES[c] for c in clfs]],
                [[CLASS_NAMES[lab], recomputed[clfs[0]]["per_class"][lab]["support"],
                  *[recomputed[c]["per_class"][lab]["f1"] for c in clfs]] for lab in LABELS],
                "Per-class F1 on the test set (no abstention).", "tab:classifier-per-class-f1")
    for c in clfs:
        pc = recomputed[c]["per_class"]
        write_table(out / f"per_class_{c}", ["Class", "Precision", "Recall", "F1", "Support"],
                    [[CLASS_NAMES[lab], pc[lab]["precision"], pc[lab]["recall"], pc[lab]["f1"], pc[lab]["support"]]
                     for lab in LABELS], f"Per-class results: {NAMES[c]}.", f"tab:per-class-{c.replace('_', '-')}")

    # ---------------- coverage vs accuracy
    cov_rows, plt_data = [], {}
    for c in clfs:
        tab = M.coverage_table(preds[c]["y"], preds[c]["proba"], LABELS)
        plt_data[c] = tab
        cov_rows += [[NAMES[c], r["threshold"], r["coverage"], r["accuracy_answered"], r["wrong_rate_answered"],
                      r["confidently_wrong_rate"]] for r in tab]
    write_table(out / "coverage_accuracy", ["Classifier", "Threshold", "Coverage", "Acc (answered)", "CW/answered",
                                            "CW/all"], cov_rows,
                "Coverage vs accuracy on answered tickets across abstain thresholds (test). For the agreement "
                "vote the 'probability' is the vote share (1/3, 2/3, 1).", "tab:coverage-accuracy")
    fig, ax = plt.subplots(figsize=(4.2, 3.4))
    cmap = plt.get_cmap("tab20")
    for i, c in enumerate(clfs):
        if c == "majority":
            continue
        xs = [r["coverage"] for r in plt_data[c] if r["accuracy_answered"] is not None]
        ys = [r["accuracy_answered"] for r in plt_data[c] if r["accuracy_answered"] is not None]
        ax.plot(xs, ys, marker="o", markersize=2.5, linewidth=1.1, label=NAMES[c], color=cmap(i % 20),
                linestyle="--" if c == "keyword_rules" else "-")
    ax.axhline(0.95, color="grey", linewidth=0.8, linestyle=":")
    ax.set_xlabel("Coverage (share of tickets answered)")
    ax.set_ylabel("Accuracy on answered tickets")
    ax.set_xlim(0, 1.02)
    ax.set_ylim(0, 1.02)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=5, loc="lower left")
    fig.tight_layout()
    fig.savefig(out / "coverage_accuracy.png", dpi=300)
    plt.close(fig)

    # operating points of the primary rule: coverage vs CW/answered, seen and unseen
    fig, ax = plt.subplots(figsize=(4.2, 3.4))
    for i, c in enumerate(clfs):
        if c == "majority":
            continue
        for part, marker in (("seen", "o"), ("unseen", "x")):
            a = pol[c][primary][part]
            if a["wrong_rate_answered"] is not None:
                ax.scatter(a["coverage"], a["wrong_rate_answered"], marker=marker, s=18, color=cmap(i % 20),
                           label=NAMES[c] if part == "seen" else None)
    ax.axhline(0.05, color="grey", linewidth=0.8, linestyle=":")
    ax.set_xlabel("Coverage (share answered)")
    ax.set_ylabel("Confidently wrong / answered")
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_title(f"Rule '{POLICY_NAMES[primary]}': o seen, x unseen scenarios", fontsize=7)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=5, loc="upper right")
    fig.tight_layout()
    fig.savefig(out / f"operating_points_{primary}.png", dpi=300)
    plt.close(fig)

    # ---------------- by language / style
    values = sorted(set(preds[clfs[0]]["language"]))
    rows = []
    for c in clfs:
        g = M.by_group(preds[c]["language"], preds[c]["y"], preds[c]["pred"], preds[c]["final"], LABELS)
        rows.append([NAMES[c], *[g[v]["accuracy"] for v in values], *[g[v]["macro_f1"] for v in values],
                     *[g[v]["coverage"] for v in values], *[g[v]["wrong_rate_answered"] for v in values]])
    ln = lambda v: LANG_NAMES.get(v, v)  # noqa: E731
    write_table(out / "by_language", ["Classifier", *[f"Acc {ln(v)}" for v in values], *[f"F1 {ln(v)}" for v in values],
                                      *[f"Cov. {ln(v)}" for v in values], *[f"CW/ans. {ln(v)}" for v in values]], rows,
                "Accuracy and macro F1 (no abstention; macro over the classes present in each group), coverage and "
                f"CW/answered (rule '{POLICY_NAMES[primary]}') by language. n per group: "
                + ", ".join(f"{ln(v)}={preds[clfs[0]]['language'].count(v)}" for v in values) + ".", "tab:by-language")
    values = sorted(set(preds[clfs[0]]["style"]))
    rows = []
    for c in clfs:
        g = M.by_group(preds[c]["style"], preds[c]["y"], preds[c]["pred"], preds[c]["final"], LABELS)
        rows.append([NAMES[c], *[g[v]["accuracy"] for v in values], *[g[v]["wrong_rate_answered"] for v in values]])
    write_table(out / "by_style", ["Classifier", *[f"Acc {v}" for v in values], *[f"CW/ans. {v}" for v in values]],
                rows, f"Accuracy (no abstention) and CW/answered (rule '{POLICY_NAMES[primary]}') by writing style. "
                "n per group: " + ", ".join(f"{v}={preds[clfs[0]]['style'].count(v)}" for v in values) + ".",
                "tab:by-style")
    rows = [[NAMES[c], pol[c][primary]["unseen"]["accuracy"], pol[c][primary]["unseen"]["macro_f1"],
             pol[c][primary]["seen"]["accuracy"], pol[c][primary]["seen"]["macro_f1"],
             pol[c][primary]["seen"]["macro_f1"] - pol[c][primary]["unseen"]["macro_f1"]] for c in clfs]
    write_table(out / "unseen_vs_seen", ["Classifier", "Acc unseen", "F1 unseen", "Acc seen", "F1 seen", "F1 gap"], rows,
                f"No abstention: test tickets from scenarios never seen in training (n={sum(is_unseen)}) vs scenarios "
                f"also in training (n={sum(is_seen)}, incl. too-vague tickets).", "tab:unseen-vs-seen")

    # ---------------- confusion matrices (reporting only, not selection)
    best = max(clfs, key=lambda c: recomputed[c]["macro_f1"])
    learned = [c for c in clfs if c not in NOT_LEARNED]
    best_learned = max(learned, key=lambda c: recomputed[c]["macro_f1"]) if learned else best
    for c in dict.fromkeys([best, best_learned]):
        cm = M.confusion(preds[c]["y"], preds[c]["pred"], LABELS)
        with open(out / f"confusion_{c}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["true \\ predicted", *LABELS])
            w.writerows([[LABELS[i], *cm[i].tolist()] for i in range(len(LABELS))])
        plot_confusion(plt, cm, f"Confusion matrix: {NAMES[c]} (test, no abstention)", out / f"confusion_{c}.png")
    (out / "README.txt").write_text(
        f"Generated by: python -m classifiers.paper --run {run_id}\nFrom: eval/results/classifiers/predictions/"
        f"{run_id}_*.csv and runs/{run_id}/*.json\nAbstain rules: {', '.join(policies)} (primary: {primary})\n"
        f"Best classifier by test macro F1 (confusion matrix): {best}\n"
        f"Best learned classifier by test macro F1 (confusion matrix): {best_learned}\n"
        "Keyword rules are author-informed: the same author wrote the rules and the tickets.\n", encoding="utf-8")
    print(f"paper outputs: {out} (best by test macro F1: {best}; best learned: {best_learned})")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Build paper tables/figures from a stored run.")
    p.add_argument("--run", help="run_id (default: FINAL.txt, else LATEST.txt)")
    a = p.parse_args(argv)
    build(a.run or run_id_default())
    return 0


if __name__ == "__main__":
    sys.exit(main())
