"""Ticket-classifier data: data/tickets/train.csv and test.csv (built by
scripts/build_ticket_splits.py). Classes are fault categories; see docs/DATA.md."""
import csv
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TICKETS = ROOT / "data" / "tickets"
COLUMNS = ["id", "text", "label", "language", "style", "source", "scenario_id", "author"]
# stock_config and pricing added 2026-11-03 with scenarios 18-30 / H4-H6 (11 classes).
LABELS = ["access_rights", "email", "no_fault", "payment_reconciliation", "pricing", "product_config",
          "scheduled_job", "settings", "stock_config", "tax_config", "too_vague"]
ABSTAIN = "not sure"
NO_SCENARIO = "vague"  # too-vague tickets have no scenario


@dataclass(frozen=True)
class Split:
    ids: list[str]
    texts: list[str]
    labels: list[str]
    languages: list[str]
    styles: list[str]
    scenarios: list[str]

    def __len__(self):
        return len(self.texts)

    def groups(self) -> list[str]:
        """CV groups: the scenario, so no scenario is in both a training and a validation fold.
        Too-vague tickets share no scenario, so each is its own group (otherwise the whole
        class would sit in one fold and be missing from that fold's training data)."""
        return [f"{s}:{i}" if s == NO_SCENARIO else s for s, i in zip(self.scenarios, self.ids)]


def load_split(name: str, path: Path | None = None) -> Split:
    p = Path(path or TICKETS / f"{name}.csv")
    with open(p, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or list(rows[0]) != COLUMNS:
        raise ValueError(f"{p}: expected columns {COLUMNS}")
    unknown = {r["label"] for r in rows} - set(LABELS)
    if unknown:
        raise ValueError(f"{p}: unknown labels {sorted(unknown)}")
    return Split(*([r[c] for r in rows] for c in ("id", "text", "label", "language", "style", "scenario_id")))


def unseen_scenarios(train: Split, test: Split) -> set[str]:
    """Test scenarios that never appear in train (too-vague tickets are not a scenario)."""
    return {s for s in test.scenarios if s != NO_SCENARIO} - set(train.scenarios)
