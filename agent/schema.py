"""Verdict schema and evidence enforcement.

The model's claims are checked against what the tools actually returned: each
evidence item must cite a successful tool call by ref ("T3") and quote text that
appears in that result (or, for a quote that lists several JSON fields, fields that all
belong to ONE object of that result, with equal values, in the same order). A "cause" or
"no fault found" verdict without any
verifiable evidence is downgraded to "not sure". This is enforced here, in
code, not left to the prompt.
"""
import json
import re
from dataclasses import asdict, dataclass

VERDICTS = ("cause", "not sure", "no fault found")
CONFIDENCE = ("high", "medium", "low")
MAX_QUOTE = 300
MIN_QUOTE = 3
MIN_STEPS, MAX_STEPS = 3, 6
MAX_STEP = 300
MAX_NEXT_CHECKS = 5

_VERDICT_ALIASES = {
    "cause": "cause", "likely cause": "cause", "fault found": "cause",
    "not sure": "not sure", "unsure": "not sure", "unknown": "not sure", "inconclusive": "not sure",
    "no fault found": "no fault found", "no fault": "no fault found", "no issue": "no fault found",
}


@dataclass
class ToolCall:
    ref: str
    tool: str
    args: dict
    ok: bool
    result: str
    secs: float = 0.0
    repeat_of: str | None = None  # an identical earlier call answered this one (Odoo not called)
    by_code: bool = False  # a read-only lookup made by code (agent/resolve.py), not by the model

    def to_dict(self, max_result: int = 400) -> dict:
        d = asdict(self)
        d["result"] = self.result[:max_result]
        return d


_CURLY = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


def _norm(text: str) -> str:
    """Lower-case, straighten curly quotes, drop JSON quoting/escapes and brackets, collapse whitespace."""
    text = text.translate(_CURLY).lower().replace("\\n", " ").replace("\\", "")
    text = re.sub(r"[\"{}\[\]]", " ", text)
    text = re.sub(r"\s*([:,])\s*", r"\1 ", text)
    return re.sub(r"\s+", " ", text).strip(" ,")


def display_confidence(verdict: str | None, confidence: str | None) -> str | None:
    """A "not sure" verdict shows no confidence (also for older stored results)."""
    if verdict == "not sure" or confidence not in CONFIDENCE:
        return None
    return confidence


def normalize_verdict(value) -> str:
    key = re.sub(r"[\s_\-]+", " ", str(value or "")).strip().lower()
    return _VERDICT_ALIASES.get(key, "invalid")


def parse_answer(text: str | None) -> dict | None:
    """Pull the first JSON object with a 'verdict' key out of the model's reply."""
    if not text:
        return None
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "verdict" in obj:
            return obj
    return None


def _as_fields(quote: str) -> dict | None:
    """A quote like '"name": "X", "domain": "Y"' as {name: X, domain: Y}; None if it isn't one."""
    q = quote.translate(_CURLY).strip().strip(",").strip()
    for text in ((q,) if q.startswith("{") else ("{" + q + "}",)):
        try:
            obj = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return None
        return obj if isinstance(obj, dict) and obj else None
    return None


def _parse_result(result: str):
    try:
        return json.loads(result)
    except (json.JSONDecodeError, ValueError):
        i = result.find("{")
        try:
            return json.loads(result[i:]) if i >= 0 else None
        except (json.JSONDecodeError, ValueError):
            return None


def _subset(q, r) -> bool:
    """q is contained in r: dict keys present in r in the same order with matching values,
    lists of the same length matching element by element, scalars equal."""
    if isinstance(q, dict):
        if not isinstance(r, dict) or not set(q) <= set(r):
            return False
        pos = [list(r).index(k) for k in q]
        return pos == sorted(pos) and all(_subset(v, r[k]) for k, v in q.items())
    if isinstance(q, list):
        return isinstance(r, list) and len(q) == len(r) and all(_subset(a, b) for a, b in zip(q, r))
    return q == r


def _objects(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _objects(v)
    elif isinstance(node, list):
        for v in node:
            yield from _objects(v)


def match_fields(quote: str, result: str) -> str | None:
    """For a quote that is a list of JSON fields: "one" if they all come from one object of the
    result (same values, same order), "different" if every field exists somewhere but not
    together in one object, else None."""
    fields = _as_fields(quote)
    parsed = _parse_result(result) if fields else None
    if parsed is None:
        return None
    objs = list(_objects(parsed))
    if any(_subset(fields, o) for o in objs):
        return "one"
    if all(any(_subset({k: v}, o) for o in objs) for k, v in fields.items()):
        return "different"
    return None


def check_evidence(items, trace: list[ToolCall]) -> tuple[list[dict], list[dict]]:
    by_ref = {c.ref: c for c in trace}
    valid, rejected = [], []
    for ev in items if isinstance(items, list) else []:
        if not isinstance(ev, dict):
            rejected.append({"item": str(ev)[:100], "reason": "not an object"})
            continue
        ref, quote = str(ev.get("ref", "")).strip().strip("[]"), str(ev.get("quote") or "").strip()
        call = by_ref.get(ref)
        reason, match = None, "verbatim"
        if call is None:
            reason = f"unknown ref '{ref}'"
        elif not call.ok:
            reason = f"{ref} was a failed tool call"
        elif len(quote) < MIN_QUOTE:
            reason = "empty quote"
        elif _norm(quote[:MAX_QUOTE]) not in _norm(call.result):
            how = match_fields(quote[:MAX_QUOTE], call.result)
            if how == "one":
                match = "fields of one object"
            elif how == "different":
                reason = (f"quote joins fields from different objects in {ref}; each field exists, "
                          "but not together in one record")
            else:
                reason = (f"quote not found in {ref} result (not one continuous piece of it, and not "
                          "fields of one object)")
        if reason:
            rejected.append({"ref": ref, "quote": quote[:MAX_QUOTE], "reason": reason})
        else:
            valid.append({"ref": ref, "tool": call.tool, "args": call.args,
                          "quote": quote[:MAX_QUOTE], "why": str(ev.get("why") or "")[:300], "match": match})
    return valid, rejected


# A leading enumeration the model wrote itself ("1.", "1)", "(1)", "Step 1:"): the screen and the Jira comment
# number the list, so a kept prefix showed as "1. 1. Open ...". Removed once; "1.5 kg" (no space) is kept.
_ENUM = re.compile(r"^(?:step\s*)?\(?\d{1,2}\s*[.):\-–](?:\s+|$)", re.I)


def strip_enumeration(text: str) -> str:
    return _ENUM.sub("", text.strip(), count=1).strip()


def _text_list(value, limit: int) -> list[str]:
    items = value if isinstance(value, list) else []
    return [t[:MAX_STEP] for t in (strip_enumeration(str(x or "")) for x in items) if t][:limit]


def grounded_steps(steps: list[str], trace: list[ToolCall]) -> tuple[list[str], list[int]]:
    """Every step is kept. Returns (steps, positions of the unverified ones): a step is unverified when a name it
    quotes ("...") appears in no successful tool result. The screen and the Jira comment mark those steps
    "(not verified from the ERP)"; dropping them lost ordinary UI labels such as "Can be Sold" (D29)."""
    seen = " ".join(_norm(c.result) for c in trace if c.ok)
    unverified = [i for i, step in enumerate(steps)
                  if not all(_norm(n) in seen for n in re.findall(r'"([^"]{2,120})"', step.translate(_CURLY)))]
    return list(steps), unverified


def finalize(raw: dict | None, trace: list[ToolCall], notes: list[str] | None = None,
             extra_refs: set[str] | frozenset = frozenset()) -> dict:
    notes = list(notes or [])
    raw = raw if isinstance(raw, dict) else {}
    if not raw:
        notes.append("no parseable answer from the model")
    verdict = normalize_verdict(raw.get("verdict"))
    if verdict == "invalid":
        if raw:
            notes.append(f"invalid verdict {raw.get('verdict')!r}")
        verdict = "not sure"
    evidence, rejected = check_evidence(raw.get("evidence"), trace)
    cause = (str(raw.get("cause")).strip() if raw.get("cause") else "") or None
    confidence = str(raw.get("confidence", "")).strip().lower()
    confidence = confidence if confidence in CONFIDENCE else "low"

    if verdict == "cause" and not cause:
        notes.append("verdict 'cause' without a cause -> downgraded to 'not sure'")
        verdict = "not sure"
    if verdict in ("cause", "no fault found") and not evidence:
        notes.append(f"verdict '{verdict}' had no verifiable evidence -> downgraded to 'not sure'")
        verdict = "not sure"
    steps, confirm, next_checks, unverified = [], None, [], []
    if verdict == "cause":
        steps, unverified = grounded_steps(_text_list(raw.get("fix_steps"), MAX_STEPS), trace)
        for i in unverified:
            notes.append(f"fix step not verified: it names something no tool result showed: {steps[i][:200]}")
        if steps and len(steps) < MIN_STEPS:
            notes.append(f"only {len(steps)} fix step(s), fewer than {MIN_STEPS}")
        confirm = (str(raw.get("confirm_fixed")).strip()[:MAX_STEP] if raw.get("confirm_fixed") else None) or None
        if not confirm:
            notes.append("no 'how to confirm it is fixed' line")
    else:
        next_checks = _text_list(raw.get("next_checks"), MAX_NEXT_CHECKS)
    if verdict == "not sure":
        confidence = None  # nothing was established, so there is nothing to be confident about
        if cause:
            notes.append(f"unconfirmed hypothesis: {cause[:300]}")
        cause = None
    proposals, handoffs = check_proposals(raw.get("proposed_actions"), verdict, evidence, trace, notes, extra_refs)
    extra = {k: v for k, v in (("proposed_actions", proposals), ("handoffs", handoffs),
                               ("fix_steps_unverified", unverified)) if v}  # only when any
    return {
        **extra,
        "verdict": verdict, "cause": cause, "confidence": confidence,
        "suggested_fix": (str(raw.get("suggested_fix")).strip()[:500] if raw.get("suggested_fix") else None),
        "evidence": evidence, "rejected_evidence": rejected, "notes": notes,
        "fix_steps": steps, "confirm_fixed": confirm, "next_checks": next_checks,
    }


# ------------------------------------------------------------------ proposed fixes (docs/DECISIONS.md D14)

MAX_PROPOSALS = 3
# Which models a tool's result can show records of (search_records: its "model" argument).
TOOL_MODELS = {"get_scheduled_jobs": {"ir.cron"}, "get_access_rules": {"ir.rule", "ir.model.access", "res.users"},
               "get_settings": {"res.company", "account.tax"},
               "get_unreconciled_payments": {"account.payment", "account.move"}}


def _id_in(text: str, rid: int) -> bool:
    return re.search(rf'"(?:id|payment_id)": {rid}[,}}]', text) is not None


def record_in_results(model: str, rid: int, evidence: list[dict], trace: list[ToolCall],
                      extra_refs: set[str] | frozenset = frozenset()) -> bool:
    """The record's id appears in a successful tool call on its model that verified evidence cites (or, for a
    record mapped by code as the catalogue defines it, in that code lookup: agent/resolve.py)."""
    refs = {e["ref"] for e in evidence} | set(extra_refs)
    for c in trace:
        if c.ref in refs and c.ok:
            models = {c.args.get("model")} if c.tool == "search_records" else TOOL_MODELS.get(c.tool, set())
            if model in models and _id_in(c.result, rid):
                return True
    return False


# Signs that a record is in its state on purpose (D21): a proposal that would reverse it is dropped.
INTENDED = re.compile(
    r"\b(discontinu\w*|replaced|superseded|obsolete|deprecated|retired|end[- ]of[- ]life|do not use|don'?t use|"
    r"no longer|on purpose|intention\w*|deliberate\w*|by design|policy|expected|seasonal|phased out|not in use)\b",
    re.I)


def intended_reason(model: str, rid: int, trace: list[ToolCall]) -> tuple[bool, str | None]:
    """(were the record's name/notes read in a successful tool call, the text that shows an intended state)."""
    from .resolve import note_fields
    fields, read = note_fields(model), False
    for c in trace:
        parsed = _parse_result(c.result) if c.ok else None
        if parsed is None:
            continue
        on_model = c.args.get("model") == model if c.tool == "search_records" else model in TOOL_MODELS.get(c.tool, set())
        if not on_model:
            continue
        for o in _objects(parsed):
            if o.get("id") != rid:
                continue
            for f in fields:
                if f in o:
                    read = True
                    m = INTENDED.search(str(o[f] or ""))
                    if m:
                        return True, f"{f}: {str(o[f])[:120]}"
    return read, None


def check_proposals(items, verdict: str, evidence: list[dict], trace: list[ToolCall],
                    notes: list[str], extra_refs: set[str] | frozenset = frozenset()) -> tuple[list[dict], list[dict]]:
    """Keep a proposal only for a "cause" with verified evidence, a catalogue class, a target the class
    covers, a record seen in a verified tool result, and a value that fits the class rule. A hand-off
    class becomes a hand-off note (its steps and missing access come from the catalogue). Anything
    else is dropped and noted. Proposals are never applied here: they become "proposed" actions."""
    if not items:
        return [], []
    if verdict != "cause" or not evidence:
        notes.append(f"proposed fixes dropped: verdict {verdict!r} (only a verified \"cause\" may propose)")
        return [], []
    from .fix_catalogue import ValueRefused, check_value, default, standard_form
    cat, kept, handoffs = default(), [], []
    for p in (items if isinstance(items, list) else [])[:MAX_PROPOSALS]:
        why = None
        try:
            if not isinstance(p, dict):
                raise ValueRefused("not an object")
            c = cat.get(str(p.get("class") or p.get("class_id") or ""))
            if c.kind == "handoff":  # a person does it; with a verified record it gets an action row
                h = {"class_id": c.id, "reason": c.handoff, "steps": list(c.steps), "missing_access": c.missing_access}
                hm, hr = p.get("model") or c.model, p.get("record_id")
                if hm == c.model and isinstance(hr, int) and not isinstance(hr, bool)                         and record_in_results(hm, hr, evidence, trace):
                    h.update(model=hm, record_id=hr)
                else:
                    notes.append(f"hand-off {c.id}: no verified record, so no action row (steps still shown)")
                handoffs.append(h)
                continue
            model, rid, field = p.get("model") or c.model, p.get("record_id"), p.get("field")
            if not isinstance(rid, int) or isinstance(rid, bool):
                raise ValueRefused("record_id must be a number")
            params, value = {}, p.get("value")
            if c.kind == "write":
                t = c.resolve(model, field)
                value, source = standard_form(c, value)
                if source:
                    notes.append(f"{c.id}: value replaced by the standard form ({source})")
                field, value = t.field, check_value(t, value)
            elif c.kind == "create":
                if model != c.model:
                    raise ValueRefused(f"{c.id} acts on {c.model}")
                value = check_value(c.targets[0], value)
            else:
                if model != c.model or not isinstance(value, int) or isinstance(value, bool):
                    raise ValueRefused(f"{c.id} acts on {c.model} and needs the other record's id as value")
                params, value, field = {"payment_id": value}, None, c.targets[0].method
            if not record_in_results(model, rid, evidence, trace, extra_refs):
                raise ValueRefused(f"{model} {rid} is not in a verified tool result")
            if c.deliberate_state:  # D21: never reverse a state a person set on purpose
                read, sign = intended_reason(model, rid, trace)
                if not read:
                    raise ValueRefused(f"{c.id} needs the record's name and notes read first, to rule out an intended state")
                if sign:
                    raise ValueRefused(f"the record looks deliberately in this state ({sign})")
            kept.append({"class_id": c.id, "model": model, "record_id": rid, "field": field, "value": value,
                         "params": params})
        except ValueRefused as e:
            why = str(e)
        if why:
            notes.append(f"proposed fix dropped: {str(p)[:120]}: {why}")
    return kept, handoffs
