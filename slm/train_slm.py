"""SLM tweak (docs/SLM_TWEAK.md): LoRA fine-tune of Qwen2.5-0.5B-Instruct as an 11-class ticket classifier.
Run on Google Colab (T4 GPU). NEVER on the project laptop.

    pip install "transformers>=4.45,<5" "peft>=0.13" accelerate datasets
    python slm/train_slm.py --arm A --data data/slm --out slm_out    # round 1: standard cross-entropy
    python slm/train_slm.py --arm B --data data/slm --out slm_out    # round 1: CE + lambda * 1[wrong] * p(wrong answer)
    python slm/train_slm.py --round 2 --arm A --data data/slm --out slm_out   # round 2: A2, early stopping
    python slm/train_slm.py --round 2 --arm B --data data/slm --out slm_out   # round 2: B2, early stopping, lambda 1/3/10

Round 1 (default) writes <out>/preds_<arm>.jsonl (one row per val / test_a / test_b ticket with all 11
probabilities) and <out>/run_<arm>.json (settings, library versions, loss per logging step, time). Same data, seed
and settings for both arms; only the loss differs.

Round 2 (docs/SLM_TWEAK.md, "Round 2"; --round 2) writes preds_A2 / preds_B2 and run_A2 / run_B2: evaluation on
validation after every epoch (validation loss = cross-entropy for both arms), early stopping after 2 epochs without
improvement, the best epoch kept. Arm B2 is trained once per lambda in LAMBDA_GRID; each candidate predicts the
validation tickets only, the lambda with the lowest validation AURC is kept (ties -> smaller lambda), and only that
model predicts test A and test B. Written for transformers 4.45 to 4.x (below 5).
"""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import torch
import torch.nn.functional as F

MODEL = "Qwen/Qwen2.5-0.5B-Instruct"
SETTINGS = {"seed": 42, "epochs": 8, "lr": 2e-4, "batch": 8, "max_len": 256, "warmup_ratio": 0.1,
            "lora_r": 8, "lora_alpha": 16, "lora_dropout": 0.05,
            "lora_targets": ["q_proj", "k_proj", "v_proj", "o_proj"], "lambda": 1.0}
ROUND2 = {"early_stopping_patience": 2, "eval_strategy": "epoch",
          "stop_metric": "validation cross-entropy (both arms)", "lambda_grid": [1.0, 3.0, 10.0],
          "lambda_choice": "lowest validation AURC, ties -> smaller lambda"}
LAMBDA_GRID = ROUND2["lambda_grid"]


def out_tag(arm: str, round_no: int) -> str:
    """File tag: round 1 keeps 'A' / 'B' (preds_A.jsonl ...); round 2 writes 'A2' / 'B2'."""
    return arm if round_no == 1 else f"{arm}2"


def aurc(rows: list[dict]) -> float:
    """Area under the risk-coverage curve, as classifiers/slm_eval.py computes it (answer the most confident first;
    mean of wrong / answered over every coverage level). Rows have label, pred, conf."""
    order = sorted(rows, key=lambda r: -r["conf"])
    risks, wrong = [], 0
    for k, r in enumerate(order, 1):
        wrong += r["pred"] != r["label"]
        risks.append(wrong / k)
    return sum(risks) / len(risks)


def pick_lambda(val_aurc: dict[float, float]) -> float:
    """The lambda with the lowest validation AURC; ties -> the smaller lambda."""
    return min(val_aurc, key=lambda lam: (val_aurc[lam], lam))


def confidence_penalty(logits: torch.Tensor, labels: torch.Tensor) -> torch.Tensor:
    """Mean over the batch of 1[argmax != y] * p_argmax (the model's confidence in its wrong answer)."""
    p = logits.float().softmax(-1)
    conf, pred = p.max(-1)
    return ((pred != labels).float() * conf).mean()


def loss_for(arm: str, logits: torch.Tensor, labels: torch.Tensor, lam: float) -> torch.Tensor:
    ce = F.cross_entropy(logits.float(), labels)
    return ce if arm == "A" else ce + lam * confidence_penalty(logits, labels)


def arm_trainer(Trainer):
    """A transformers Trainer whose loss is loss_for(arm) (imported lazily: the loss is testable without it)."""
    class ArmTrainer(Trainer):
        def __init__(self, *a, arm: str, lam: float, eval_ce: bool = False, **kw):
            super().__init__(*a, **kw)
            self.arm, self.lam, self.eval_ce = arm, lam, eval_ce

        def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
            labels = inputs.pop("labels")
            out = model(**inputs)
            if self.eval_ce and not model.training:  # round 2: validation loss is plain CE for both arms
                loss = F.cross_entropy(out.logits.float(), labels)
            else:
                loss = loss_for(self.arm, out.logits, labels, self.lam)
            return (loss, out) if return_outputs else loss
    return ArmTrainer


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=("A", "B"), required=True)
    p.add_argument("--data", default="data/slm")
    p.add_argument("--out", default="slm_out")
    p.add_argument("--round", type=int, choices=(1, 2), default=1, help="2: early stopping and the lambda grid")
    a = p.parse_args()
    if a.round == 2:
        return main_round2(a)
    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding, Trainer,
                              TrainingArguments, set_seed)
    s = SETTINGS
    set_seed(s["seed"])
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    labels = json.loads((data / "labels.json").read_text(encoding="utf-8"))
    lid = {lab: i for i, lab in enumerate(labels)}

    tok = AutoTokenizer.from_pretrained(MODEL)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL, num_labels=len(labels), id2label=dict(enumerate(labels)), label2id=lid,
        torch_dtype=torch.float32)
    model.config.pad_token_id = tok.pad_token_id
    model = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_CLS, r=s["lora_r"], lora_alpha=s["lora_alpha"],
                                             lora_dropout=s["lora_dropout"], target_modules=s["lora_targets"]))

    def encode(rows: list[dict], with_labels: bool) -> Dataset:
        enc = tok([r["text"] for r in rows], truncation=True, max_length=s["max_len"])
        d = {"input_ids": enc["input_ids"], "attention_mask": enc["attention_mask"]}
        if with_labels:
            d["labels"] = [lid[r["label"]] for r in rows]
        return Dataset.from_dict(d)

    train_rows = read(data / "train.jsonl")
    args = TrainingArguments(output_dir=str(out / f"ckpt_{a.arm}"), num_train_epochs=s["epochs"],
                             learning_rate=s["lr"], per_device_train_batch_size=s["batch"],
                             per_device_eval_batch_size=32, warmup_ratio=s["warmup_ratio"],
                             lr_scheduler_type="linear", logging_steps=10, save_strategy="no",
                             report_to=[], seed=s["seed"], data_seed=s["seed"],
                             fp16=torch.cuda.is_available(), remove_unused_columns=False)
    trainer = arm_trainer(Trainer)(model=model, args=args, train_dataset=encode(train_rows, True),
                         data_collator=DataCollatorWithPadding(tok), arm=a.arm, lam=s["lambda"])
    t0 = time.time()
    trainer.train()
    train_secs = time.time() - t0

    rows_out = []
    for part in ("val", "test_a", "test_b"):
        rows = read(data / f"{part}.jsonl")
        logits = trainer.predict(encode(rows, False)).predictions
        probs = torch.tensor(logits).float().softmax(-1).tolist()
        for r, pr in zip(rows, probs):
            k = max(range(len(labels)), key=lambda i: pr[i])
            rows_out.append({"id": r["id"], "part": part, "label": r["label"], "pred": labels[k],
                             "conf": pr[k], "probs": dict(zip(labels, pr)), "scenario_id": r["scenario_id"],
                             "seen_scenario": r["seen_scenario"], "seen_in_slm_train": r["seen_in_slm_train"],
                             "in_label_set": r["in_label_set"], "language": r.get("language"),
                             "style": r.get("style"), "arm": a.arm})
    (out / f"preds_{a.arm}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows_out), encoding="utf-8")
    import peft
    import transformers
    run = {"arm": a.arm, "model": MODEL, "settings": s, "n_train": len(train_rows),
           "loss": "cross-entropy" if a.arm == "A" else "cross-entropy + lambda * 1[argmax != y] * p_argmax",
           "train_seconds": round(train_secs, 1), "device": torch.cuda.get_device_name(0)
           if torch.cuda.is_available() else "cpu", "versions": {"torch": torch.__version__,
           "transformers": transformers.__version__, "peft": peft.__version__, "python": platform.python_version()},
           "log_history": trainer.state.log_history}
    (out / f"run_{a.arm}.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    print(f"arm {a.arm}: trained {train_secs:.0f}s; wrote {out / f'preds_{a.arm}.jsonl'}")
    return 0


def main_round2(a) -> int:
    """Round 2 (docs/SLM_TWEAK.md): early stopping on validation CE; arm B2 over LAMBDA_GRID by validation AURC."""
    from datasets import Dataset
    from peft import (LoraConfig, TaskType, get_peft_model, get_peft_model_state_dict, set_peft_model_state_dict)
    from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding,
                              EarlyStoppingCallback, Trainer, TrainingArguments, set_seed)
    s = {**SETTINGS, **ROUND2}
    tag = out_tag(a.arm, 2)
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    labels = json.loads((data / "labels.json").read_text(encoding="utf-8"))
    lid = {lab: i for i, lab in enumerate(labels)}
    tok = AutoTokenizer.from_pretrained(MODEL)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    def build():
        set_seed(s["seed"])
        m = AutoModelForSequenceClassification.from_pretrained(
            MODEL, num_labels=len(labels), id2label=dict(enumerate(labels)), label2id=lid, torch_dtype=torch.float32)
        m.config.pad_token_id = tok.pad_token_id
        return get_peft_model(m, LoraConfig(task_type=TaskType.SEQ_CLS, r=s["lora_r"], lora_alpha=s["lora_alpha"],
                                            lora_dropout=s["lora_dropout"], target_modules=s["lora_targets"]))

    def encode(rows: list[dict], with_labels: bool) -> Dataset:
        enc = tok([r["text"] for r in rows], truncation=True, max_length=s["max_len"])
        d = {"input_ids": enc["input_ids"], "attention_mask": enc["attention_mask"]}
        if with_labels:
            d["labels"] = [lid[r["label"]] for r in rows]
        return Dataset.from_dict(d)

    def predict(trainer, part: str) -> list[dict]:
        rows = read(data / f"{part}.jsonl")
        probs = torch.tensor(trainer.predict(encode(rows, False)).predictions).float().softmax(-1).tolist()
        res = []
        for r, pr in zip(rows, probs):
            k = max(range(len(labels)), key=lambda i: pr[i])
            res.append({"id": r["id"], "part": part, "label": r["label"], "pred": labels[k], "conf": pr[k],
                        "probs": dict(zip(labels, pr)), "scenario_id": r["scenario_id"],
                        "seen_scenario": r["seen_scenario"], "seen_in_slm_train": r["seen_in_slm_train"],
                        "in_label_set": r["in_label_set"], "language": r.get("language"), "style": r.get("style"),
                        "arm": tag})
        return res

    train_rows, val_rows = read(data / "train.jsonl"), read(data / "val.jsonl")
    collator = DataCollatorWithPadding(tok)

    def train_one(lam: float, ckpt: str):
        model = build()
        args = TrainingArguments(
            output_dir=str(out / ckpt), num_train_epochs=s["epochs"], learning_rate=s["lr"],
            per_device_train_batch_size=s["batch"], per_device_eval_batch_size=32, warmup_ratio=s["warmup_ratio"],
            lr_scheduler_type="linear", logging_steps=10, eval_strategy="epoch", save_strategy="epoch",
            save_total_limit=2, load_best_model_at_end=True, metric_for_best_model="eval_loss",
            greater_is_better=False, label_names=["labels"], report_to=[], seed=s["seed"], data_seed=s["seed"],
            fp16=torch.cuda.is_available(), remove_unused_columns=False)
        trainer = arm_trainer(Trainer)(
            model=model, args=args, train_dataset=encode(train_rows, True), eval_dataset=encode(val_rows, True),
            data_collator=collator, arm=a.arm, lam=lam, eval_ce=True,
            callbacks=[EarlyStoppingCallback(early_stopping_patience=s["early_stopping_patience"])])
        t0 = time.time()
        trainer.train()
        info = {"lambda": lam if a.arm == "B" else None, "train_seconds": round(time.time() - t0, 1),
                "best_val_ce": trainer.state.best_metric, "best_checkpoint": trainer.state.best_model_checkpoint,
                "epochs_run": trainer.state.epoch, "log_history": trainer.state.log_history}
        return model, trainer, info

    candidates, t_all = [], time.time()
    if a.arm == "A":
        model, trainer, info = train_one(0.0, "ckpt_A2")
        info["val_aurc"] = aurc(predict(trainer, "val"))
        candidates.append(info)
        chosen = info
    else:
        states = {}
        for lam in LAMBDA_GRID:  # validation only: test tickets are not predicted here
            model, trainer, info = train_one(lam, f"ckpt_B2_lambda{lam:g}")
            info["val_aurc"] = aurc(predict(trainer, "val"))
            states[lam] = {k: v.detach().cpu().clone() for k, v in get_peft_model_state_dict(model).items()}
            candidates.append(info)
            print(f"arm B2 lambda {lam:g}: validation AURC {info['val_aurc']:.4f}, best val CE {info['best_val_ce']}")
            del model, trainer
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        lam = pick_lambda({c["lambda"]: c["val_aurc"] for c in candidates})
        chosen = next(c for c in candidates if c["lambda"] == lam)
        model = build()
        set_peft_model_state_dict(model, states[lam])
        trainer = Trainer(model=model, data_collator=collator, args=TrainingArguments(
            output_dir=str(out / "ckpt_B2_final"), per_device_eval_batch_size=32, report_to=[],
            fp16=torch.cuda.is_available(), remove_unused_columns=False))
    rows_out = [r for part in ("val", "test_a", "test_b") for r in predict(trainer, part)]  # test: once, at the end
    (out / f"preds_{tag}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows_out), encoding="utf-8")
    import peft
    import transformers
    run = {"arm": tag, "round": 2, "model": MODEL, "settings": s, "n_train": len(train_rows), "n_val": len(val_rows),
           "loss": "cross-entropy" if a.arm == "A" else "cross-entropy + lambda * 1[argmax != y] * p_argmax",
           "lambda_chosen": chosen["lambda"], "candidates": candidates,
           "train_seconds_total": round(time.time() - t_all, 1), "device": torch.cuda.get_device_name(0)
           if torch.cuda.is_available() else "cpu", "versions": {"torch": torch.__version__,
           "transformers": transformers.__version__, "peft": peft.__version__, "python": platform.python_version()}}
    (out / f"run_{tag}.json").write_text(json.dumps(run, indent=1, default=str), encoding="utf-8")
    print(f"arm {tag}: lambda {chosen['lambda']}; wrote {out / f'preds_{tag}.jsonl'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
