"""The fix catalogue (data/actions.yaml): what the executor may do, per fix CLASS.

Pure data and value checks: no Odoo access and no keys. It lives in agent/ so the agent can check its
proposed_actions (agent/schema.py) without importing actions/; actions/catalogue.py re-exports it.

Loaded once and validated strictly: an unknown key, kind, rule, type or role is an error, so a
typo can never widen what the fixer may write. The executor's allow-list (exact model/field
and model/method pairs) is built from this file and nothing else.
"""
import ast
import re
from dataclasses import dataclass, field as dc_field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = ROOT / "data" / "actions.yaml"
KINDS = ("write", "method", "create", "handoff")
RULES = ("fixed", "reviewer", "xmlid", "m2m_add", "m2m_remove")
TYPES = ("bool", "int", "float", "string", "email", "date", "datetime", "selection", "record", "records",
         "domain", "line")
ROLES = ("approver", "admin")
VERIFY_CHECKS = ("field_equals", "template_fields_exist", "invoice_taxes_consistent", "decision", "none")
CLASS_KEYS = {"id", "kind", "targets", "value", "precondition", "company_context", "reversible", "role",
              "side_effect", "handoff", "record_model", "steps", "missing_access",
              "menu", "prepared", "verify", "options",
              # D21 (reliability): data only, nothing here widens what the fixer may write
              "deliberate_state", "companion", "partial", "standard_forms", "map_from"}
TARGET_KEYS = {"model", "field", "method", "type", "choices", "min", "max", "relation", "min_days", "max_days",
               "nullable"}
VALUE_KEYS = {"rule", "value", "type", "choices", "min", "max", "relation", "min_days", "max_days", "nullable",
              "aliases"}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_DOMAIN_FORBIDDEN = ("__", "import", "lambda", "exec", "eval", "open(", "getattr")
FMT = "%Y-%m-%d %H:%M:%S"


class CatalogueError(ValueError):
    """data/actions.yaml is invalid."""


class ValueRefused(ValueError):
    """A proposed value does not fit the class's rule."""


@dataclass(frozen=True)
class Target:
    model: str
    field: str | None = None
    method: str | None = None
    spec: dict = dc_field(default_factory=dict)  # the value spec for this field (class value + overrides)


@dataclass(frozen=True)
class ActionClass:
    id: str
    kind: str
    targets: tuple[Target, ...]
    value: dict
    reversible: bool
    role: str
    side_effect: str = ""
    handoff: str = ""
    precondition: dict = dc_field(default_factory=dict)
    company_context: bool = False
    record_model: str | None = None
    steps: tuple = ()          # hand-off: the exact steps for a person
    missing_access: str = ""   # hand-off: the access the fixer (and the agent) does not have
    menu: str = ""             # hand-off: the Odoo menu path
    prepared: dict = dc_field(default_factory=dict)  # hand-off: the exact value to set and its source
    verify: dict = dc_field(default_factory=dict)    # hand-off: the read-only check for "I did it"
    options: tuple = ()        # decision cases: each option with its effect, no default
    # D21: data for the reviewer and the proposal checks; none of it widens the fixer's writes.
    deliberate_state: bool = False  # the class reverses a state a person may have set on purpose (unarchive ...)
    companion: dict = dc_field(default_factory=dict)  # {class, why}: a second fix the reviewer should consider
    partial: str = ""               # what this class does NOT restore (shown as "partial" on the card)
    standard_forms: tuple = ()      # ({from, to, source}): a non-standard value replaced by the standard one
    map_from: dict = dc_field(default_factory=dict)  # {model, record_field, value_field}: proposal on a line

    @property
    def model(self) -> str:
        """The model of the record an action of this class is about."""
        return self.record_model or self.targets[0].model

    def target(self, model: str, field_name: str | None = None) -> Target:
        for t in self.targets:
            if t.model == model and (field_name is None or t.field == field_name):
                return t
        raise ValueRefused(f"{self.id} does not cover {model}.{field_name}")

    def resolve(self, model: str, field_name: str | None = None) -> Target:
        """The target a proposal means. With one target on the model the class decides the field, so a missing or
        misnamed field (e.g. "domain" for ir.rule domain_force) still means that one; with several it must match."""
        on_model = [t for t in self.targets if t.model == model]
        if len(on_model) == 1 and field_name != on_model[0].field:
            return on_model[0]
        if not field_name:
            raise ValueRefused(f"{self.id} covers several fields of {model}: name the field")
        return self.target(model, field_name)

    def value_kind(self, t: Target) -> str:
        """How the field's value is compared: bool, m2o, m2m or scalar."""
        rule, typ = t.spec.get("rule"), t.spec.get("type")
        if rule in ("m2m_add", "m2m_remove") or typ == "records":
            return "m2m"
        if rule == "xmlid" or typ == "record":
            return "m2o"
        if typ == "bool" or isinstance(t.spec.get("value"), bool):
            return "bool"
        return "scalar"


@dataclass(frozen=True)
class Catalogue:
    classes: dict

    def get(self, class_id: str) -> ActionClass:
        if class_id not in self.classes:
            raise ValueRefused(f"unknown action class {class_id!r}")
        return self.classes[class_id]

    def write_pairs(self) -> frozenset:
        return frozenset((t.model, t.field) for c in self.classes.values() if c.kind == "write"
                         for t in c.targets)

    def create_pairs(self) -> frozenset:
        return frozenset((t.model, t.field) for c in self.classes.values() if c.kind == "create"
                         for t in c.targets)

    def method_pairs(self) -> frozenset:
        return frozenset((t.model, t.method) for c in self.classes.values() if c.kind == "method"
                         for t in c.targets)

    def models(self) -> frozenset:
        """Every model the fixer may read or change (hand-off classes excluded)."""
        out = set()
        for c in self.classes.values():
            if c.kind != "handoff":
                out |= {t.model for t in c.targets} | ({c.record_model} if c.record_model else set())
        return frozenset(out)


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise CatalogueError(msg)


def _parse_class(raw: dict) -> ActionClass:
    _check(isinstance(raw, dict), "each class must be a mapping")
    cid = raw.get("id")
    _check(isinstance(cid, str) and re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", cid or "") is not None, f"bad class id {cid!r}")
    _check(not set(raw) - CLASS_KEYS, f"{cid}: unknown key(s) {sorted(set(raw) - CLASS_KEYS)}")
    kind = raw.get("kind")
    _check(kind in KINDS, f"{cid}: kind must be one of {KINDS}")
    value = dict(raw.get("value") or {})
    _check(not set(value) - VALUE_KEYS, f"{cid}: unknown value key(s)")
    targets = []
    for t in raw.get("targets") or []:
        _check(isinstance(t, dict) and not set(t) - TARGET_KEYS and t.get("model"), f"{cid}: bad target {t!r}")
        _check(bool(t.get("field")) != bool(t.get("method")), f"{cid}: a target names a field or a method")
        _check(t.get("method") != "unlink", f"{cid}: unlink is never allowed")
        spec = {**value, **{k: v for k, v in t.items() if k not in ("model", "field", "method")}}
        targets.append(Target(t["model"], t.get("field"), t.get("method"), spec))
    _check(bool(targets), f"{cid}: no targets")
    if kind == "handoff":
        _check(bool(raw.get("handoff")), f"{cid}: a hand-off needs its reason")
        _check(isinstance(raw.get("steps"), list) and raw["steps"] and raw.get("missing_access"),
               f"{cid}: a hand-off needs its exact steps and the missing access")
        _check((raw.get("verify") or {}).get("check") in VERIFY_CHECKS, f"{cid}: a hand-off needs a verify check")
        return ActionClass(cid, kind, tuple(targets), value, False, "approver", raw.get("side_effect", ""),
                           raw["handoff"], steps=tuple(str(x) for x in raw["steps"]),
                           missing_access=str(raw["missing_access"]), record_model=raw.get("record_model"),
                           menu=str(raw.get("menu") or ""), prepared=dict(raw.get("prepared") or {}),
                           verify=dict(raw["verify"]), options=tuple(raw.get("options") or ()), **_extras(raw, cid))
    _check(raw.get("role") in ROLES, f"{cid}: role must be one of {ROLES}")
    _check(isinstance(raw.get("reversible"), bool), f"{cid}: reversible must be true or false")
    if kind == "method":
        _check(all(t.method for t in targets), f"{cid}: method classes name methods")
        _check(not raw["reversible"], f"{cid}: a method is never reversible by the executor")
    else:
        _check(all(t.field for t in targets), f"{cid}: {kind} classes name fields")
        for t in targets:
            _check(t.spec.get("rule") in RULES, f"{cid}: value rule must be one of {RULES}")
            if t.spec["rule"] == "reviewer":
                _check(t.spec.get("type") in TYPES, f"{cid}: reviewer type must be one of {TYPES}")
            if t.spec["rule"] == "fixed":
                _check("value" in t.spec, f"{cid}: a fixed rule needs a value")
    if kind == "create":
        _check(not raw["reversible"], f"{cid}: a create is never reversible (the fixer may not unlink)")
    return ActionClass(cid, kind, tuple(targets), value, raw["reversible"], raw["role"], raw.get("side_effect", ""),
                       "", dict(raw.get("precondition") or {}), bool(raw.get("company_context")),
                       raw.get("record_model"), options=tuple(raw.get("options") or ()), **_extras(raw, cid))


def _extras(raw: dict, cid: str) -> dict:
    """D21 keys, validated: all optional, all data (no new model, field or method for the fixer)."""
    comp = dict(raw.get("companion") or {})
    _check(not comp or (set(comp) <= {"class", "why"} and comp.get("class") and comp.get("why")),
           f"{cid}: companion needs class and why")
    forms = tuple(dict(f) for f in raw.get("standard_forms") or ())
    _check(all(set(f) == {"from", "to", "source"} for f in forms), f"{cid}: standard_forms need from, to, source")
    mf = dict(raw.get("map_from") or {})
    _check(not mf or set(mf) == {"model", "record_field", "value_field"}, f"{cid}: map_from needs model, "
           "record_field, value_field")
    _check(isinstance(raw.get("deliberate_state", False), bool), f"{cid}: deliberate_state must be true or false")
    return {"deliberate_state": bool(raw.get("deliberate_state")), "companion": comp,
            "partial": str(raw.get("partial") or ""), "standard_forms": forms, "map_from": mf}


def load(path: Path | str | None = None) -> Catalogue:
    data = yaml.safe_load(Path(path or DEFAULT_FILE).read_text(encoding="utf-8")) or {}
    raws = data.get("classes") if isinstance(data, dict) else None
    _check(isinstance(raws, list) and raws, "expected a non-empty 'classes' list")
    classes = {}
    for raw in raws:
        c = _parse_class(raw)
        _check(c.id not in classes, f"duplicate class {c.id}")
        classes[c.id] = c
    for c in classes.values():
        _check(not c.companion or c.companion["class"] in classes, f"{c.id}: unknown companion class")
    return Catalogue(classes)


@lru_cache(maxsize=1)
def default() -> Catalogue:
    return load()


# ------------------------------------------------------------------ value checks

def _when(value: str, typ: str) -> datetime:
    try:
        d = datetime.strptime(value, FMT if typ == "datetime" and len(value) > 10 else "%Y-%m-%d")
    except (TypeError, ValueError):
        raise ValueRefused(f"{value!r} is not a {typ} (YYYY-MM-DD{' HH:MM:SS' if typ == 'datetime' else ''})")
    return d.replace(tzinfo=timezone.utc)


def check_value(t: Target, value, now: datetime | None = None):
    """The value the reviewer gave, checked against the target's spec; returns it normalised."""
    spec = t.spec
    rule = spec["rule"]
    if rule == "fixed":
        if value is not None and value != spec["value"]:
            raise ValueRefused(f"this class always writes {spec['value']!r}")
        return spec["value"]
    if rule == "xmlid":
        aliases = {str(k).strip().lower(): v for k, v in (spec.get("aliases") or {}).items()}
        if isinstance(value, str) and value.strip().lower() in aliases:
            value = aliases[value.strip().lower()]
        if not (isinstance(value, str) and re.fullmatch(r"[a-z0-9_]+\.[A-Za-z0-9_]+", value)):
            raise ValueRefused("give a module record as module.name")
        return value
    if rule in ("m2m_add", "m2m_remove"):
        if not (isinstance(value, int) and not isinstance(value, bool) and value > 0):
            raise ValueRefused("give one record id")
        return value
    typ = spec.get("type")
    if spec.get("nullable") and (value is None or (value is False and typ == "record")):
        return None  # an empty link (Odoo reads it as False)
    if typ == "bool":
        if not isinstance(value, bool):
            raise ValueRefused("give true or false")
        return value
    if typ in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or (typ == "int" and not isinstance(value, int)):
            raise ValueRefused(f"give a number ({typ})")
        if "min" in spec and value < spec["min"] or "max" in spec and value > spec["max"]:
            raise ValueRefused(f"must be between {spec.get('min', '-inf')} and {spec.get('max', 'inf')}")
        return value
    if typ in ("string", "email", "domain"):
        if not isinstance(value, str) or not value.strip():
            raise ValueRefused("give a non-empty text")
        value = value.strip()
        if len(value) > int(spec.get("max", 500)):
            raise ValueRefused("text too long")
        if typ == "email" and not _EMAIL.match(value):
            raise ValueRefused("not an e-mail address")
        if is_placeholder(value):
            raise ValueRefused(f"{value!r} looks like a placeholder, not a real value")
        if typ == "domain":
            _check_domain(value)
        return value
    if typ in ("date", "datetime"):
        when, now = _when(value, typ), now or datetime.now(timezone.utc)
        if "min_days" in spec and when < now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=spec["min_days"]):
            raise ValueRefused("date is too early")
        if "max_days" in spec and when > now + timedelta(days=spec["max_days"]):
            raise ValueRefused("date is too far ahead")
        return value
    if typ == "selection":
        if value not in spec.get("choices", []):
            raise ValueRefused(f"choose one of {spec.get('choices')}")
        return value
    if typ == "record":
        if not (isinstance(value, int) and not isinstance(value, bool) and value > 0):
            raise ValueRefused("give one record id")
        return value
    if typ == "records":
        if not (isinstance(value, list) and value and all(isinstance(v, int) and not isinstance(v, bool) and v > 0
                                                          for v in value)):
            raise ValueRefused("give a list of record ids")
        return sorted(set(value))
    if typ == "line":
        if not (isinstance(value, dict) and set(value) == {"product_id", "product_qty"}
                and isinstance(value["product_id"], int) and isinstance(value["product_qty"], (int, float))
                and value["product_qty"] > 0):
            raise ValueRefused("give product_id and a positive product_qty")
        return {"product_id": value["product_id"], "product_qty": float(value["product_qty"])}
    raise ValueRefused(f"unsupported type {typ!r}")


# Values a model writes when it does not know the real one (D21). Never a fix.
_PLACEHOLDER = re.compile(
    r"@(example|test|domain|email|company|yourcompany|sample)\.(com|org|net)\b|^(test|foo|bar|user|name|email|"
    r"someone|your[._-]?\w*|changeme|dummy|placeholder|sample)@|\bxxx+\b|\b0000+\b|lorem|ipsum|"
    r"\b(placeholder|change[ _-]?me|to be (confirmed|defined)|tbd)\b|<[^>@]+>|\[[A-Z _]+\]", re.I)


def is_placeholder(value) -> bool:
    return isinstance(value, str) and bool(_PLACEHOLDER.search(value.strip()))


def standard_form(c: ActionClass, value):
    """(value, source) with a known non-standard form replaced by the standard one the catalogue names."""
    if not isinstance(value, str):
        return value, None
    key = re.sub(r"[\s\"']", "", value)
    for f in c.standard_forms:
        if re.sub(r"[\s\"']", "", f["from"]) == key:
            return f["to"], f["source"]
    return value, None


def _check_domain(text: str) -> None:
    """A record-rule domain: a bracketed list of terms; nothing that could reach Python internals."""
    low = text.lower()
    if not (text.startswith("[") and text.endswith("]")) or any(b in low for b in _DOMAIN_FORBIDDEN):
        raise ValueRefused("not an acceptable domain")
    probe = re.sub(r"\buser\.[a-z_.]+\b|\bcompany_ids\b|\bcompany_id\b|\btime\.[a-z_.()]+", "0", text)
    try:
        parsed = ast.literal_eval(probe)
    except (ValueError, SyntaxError):
        raise ValueRefused("the domain is not a list of terms")
    if not isinstance(parsed, list):
        raise ValueRefused("the domain is not a list")
