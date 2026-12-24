"""Keyword-rules baseline: hand-written keyword -> class rules, no training.

Rules were written from Odoo domain knowledge (what each fault category is about), in
English and Roman Urdu, before any test result was seen; they are not tuned. A ticket
scores one point per matching keyword (substring of the lower-cased text); the class with
most points wins. No match -> "too_vague". Scores become probabilities by normalising.
"""
import re

import numpy as np

from .data import LABELS

RULES: dict[str, list[str]] = {
    "scheduled_job": ["scheduled", "cron", "job", "automatic", "automation", "queue", "summary",
                      "daily", "every morning", "har subah", "roz", "stuck", "refresh", "update nahi",
                      "not updated", "outgoing", "pending", "chal"],
    "access_rights": ["access", "permission", "not allowed", "allowed to", "rights", "group", "login",
                      "log in", "locked out", "password", "menu", "app", "ijazat", "user", "archived user",
                      "can't see", "cannot see", "nahi dikh", "khali", "empty", "blank"],
    "payment_reconciliation": ["payment", "paid", "unpaid", "not paid", "reconcil", "outstanding",
                               "balance", "statement", "paise", "ledger", "reminder", "draft"],
    "tax_config": ["tax", "vat", "15%", "1.5", "fiscal", "export", "included", "inclusive", "tx "],
    "product_config": ["product", "item", "catalogue", "catalog", "can be sold", "archiv",
                       "dropdown", "select", "desk", "lamp", "search"],
    "settings": ["lock date", "locked", "due date", "payment term", "terms", "30 days", "immediate",
                 "paper", "page size", "a4", "letter", "pdf", "print", "footer", "accounting date",
                 "month", "date"],
    "email": ["email", "e-mail", "mail", "smtp", "envelope", "send", "bhej", "address", "server"],
    # added 2026-11-03 for the two new classes; written before the benchmark was re-run
    "stock_config": ["delivery", "deliver", "warehouse", "stock", "route", "pick", "replenish", "reorder",
                     "reserv", "waiting", "transfer", "serial", "ship"],
    "pricing": ["price", "pricelist", "price list", "discount", "cheap", "list price", "contract", "vip"],
    "no_fault": ["confirm", "verify", "check", "did the", "is it correct", "sahi hai", "chala ya",
                 "chali", "ran today", "just want", "explanation", "more than", "zyada", "higher than",
                 "filter", "this month", "last month", "pichle mahine"],
}
_PATTERNS = {label: [re.compile(re.escape(k)) for k in kws] for label, kws in RULES.items()}


class KeywordClassifier:
    name = "keyword_rules"

    def fit(self, texts, labels=None):  # nothing to learn
        self.classes_ = np.array(LABELS)
        return self

    def scores(self, text: str) -> np.ndarray:
        t = " " + text.lower() + " "
        return np.array([sum(bool(p.search(t)) for p in _PATTERNS.get(label, [])) for label in LABELS], float)

    def predict_proba(self, texts) -> np.ndarray:
        out = np.zeros((len(texts), len(LABELS)))
        vague = LABELS.index("too_vague")
        for i, text in enumerate(texts):
            s = self.scores(text)
            if s.sum() == 0:
                out[i, vague] = 1.0
            else:
                out[i] = s / s.sum()
        return out

    def predict(self, texts) -> list[str]:
        return [LABELS[i] for i in self.predict_proba(texts).argmax(1)]
