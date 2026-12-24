"""Make the model's proposed fixes usable before they are checked (docs/DECISIONS.md D21).

Runs in the agent loop after the final answer and before agent/schema.py checks it. Everything here only READS:
lookups go through the same read-only MCP tools as the model's own calls (search_records), are added to the
trace as tool calls made by code, and schema.check_proposals still decides what is kept. Nothing here can keep a
proposal whose record is not in a verified tool result; a lookup that does not find exactly one record drops the
proposal with the reason in the notes.

- recover_proposals: a final answer salvaged from a rejected tool call may carry its proposals elsewhere in the
  rejected text: they are taken from there.
- a value given as a NAME where the class needs a record id is resolved by an exact (case-insensitive) name match
  on the relation model; one match only.
- a missing record id is taken from the evidence-cited results when they show exactly one record of the model.
- a proposal on a line model is mapped to the class's record model only when the catalogue says how (map_from).
- classes that reverse a deliberate state (deliberate_state) get the record's name and notes read, so the
  intended-reason gate in schema.check_proposals has them.
- fix steps given only as text become a proposal when they name a catalogue class or a target field and exactly
  one verified record of that model; otherwise they stay text.
"""
import json
import re

from .schema import ToolCall, TOOL_MODELS, _objects, _parse_result, check_evidence, normalize_verdict

NOTE_FIELDS = {  # the fields that say why a record is in its state (name always included)
    "product.template": ("description_sale", "description_purchase", "description"),
    "product.product": ("description_sale", "description_purchase", "description"),
    "res.partner": ("comment",),
    "mrp.bom": ("code",),
}
_M2O_ID = re.compile(r"\[(\d+)\]\s*$")


def note_fields(model: str) -> tuple[str, ...]:
    return ("name",) + NOTE_FIELDS.get(model, ())


def recover_proposals(answer: dict, generation: str) -> list | None:
    """Proposals anywhere in a rejected generation, when the salvaged answer has none of its own."""
    if not isinstance(answer, dict) or answer.get("proposed_actions") or not generation:
        return None
    found, dec = [], json.JSONDecoder()
    for m in re.finditer(r"[\[{]", generation):
        try:
            obj, _ = dec.raw_decode(generation, m.start())
        except json.JSONDecodeError:
            continue
        for o in _objects(obj):
            if isinstance(o.get("proposed_actions"), list):
                found += [p for p in o["proposed_actions"] if isinstance(p, dict)]
            elif ("class" in o or "class_id" in o) and "model" in o:
                found.append(o)
    out = []
    for p in found:  # each once, in order
        if p not in out:
            out.append(p)
    return out or None


def _model_of(call: ToolCall) -> set:
    return {call.args.get("model")} if call.tool == "search_records" else TOOL_MODELS.get(call.tool, set())


def _records(call: ToolCall) -> list[dict]:
    parsed = _parse_result(call.result) if call.ok else None
    return [o for o in _objects(parsed) if isinstance(o.get("id"), int)] if parsed is not None else []


def cited_ids(model: str, evidence: list[dict], trace: list[ToolCall]) -> set[int]:
    refs = {e["ref"] for e in evidence}
    return {r["id"] for c in trace if c.ref in refs and c.ok and model in _model_of(c) for r in _records(c)}


class Lookup:
    """Read-only lookups through the toolbox; each becomes a ToolCall in the trace (made by code)."""

    def __init__(self, toolbox, trace: list[ToolCall], notes: list[str]):
        self.toolbox, self.trace, self.notes, self.refs = toolbox, trace, notes, set()

    async def search(self, model: str, filters: list, fields: list[str], limit: int = 5,
                     archived: bool = False) -> tuple[ToolCall, list[dict]]:
        args = {"model": model, "filters": filters, "fields": fields, "limit": limit}
        if archived:
            args["include_archived"] = True
        text, ok = await self.toolbox.call("search_records", args)
        call = ToolCall(f"T{len(self.trace) + 1}", "search_records", args, ok, text, 0.0, by_code=True)
        self.trace.append(call)
        self.notes.append(f"{call.ref}: lookup by code (read-only) on {model}")
        parsed = _parse_result(text) if ok else None
        rows = parsed.get("records") if isinstance(parsed, dict) else None
        return call, (rows if isinstance(rows, list) else [])


def _target(c, p: dict):
    try:
        return c.resolve(p.get("model") or c.targets[0].model, p.get("field"))
    except Exception:  # noqa: BLE001 - schema.check_proposals reports it
        return None


async def _value_by_name(c, p: dict, look: Lookup) -> str | None:
    """A name where a record id is needed -> the id, on exactly one exact match. Returns a drop reason or None."""
    t = _target(c, p)
    if t is None or not isinstance(p.get("value"), str):
        return None
    spec = t.spec
    needs_id = spec.get("rule") in ("m2m_add", "m2m_remove") or spec.get("type") in ("record", "records")
    rel = spec.get("relation")
    if not needs_id or not rel:
        return None
    name = p["value"].strip()
    call, rows = await look.search(rel, [["name", "=ilike", name]], ["id", "name"], limit=3)
    if not call.ok:
        return f"could not look up {name!r} on {rel}"
    if len(rows) != 1:
        return f"{name!r} matches {len(rows)} {rel} records (needs exactly one)"
    p["value"] = [rows[0]["id"]] if spec.get("type") == "records" else rows[0]["id"]
    look.notes.append(f"value {name!r} resolved to {rel} {rows[0]['id']} ({call.ref})")
    return None


async def _map_record(c, p: dict, look: Lookup) -> str | None:
    """A proposal on a line model -> the class's record model, as the catalogue's map_from says."""
    mf = c.map_from
    rid = p.get("record_id")
    if not mf or p.get("model") != mf["model"] or p.get("model") == c.model or not isinstance(rid, int):
        return None
    ids = [rid] + ([p["value"]] if isinstance(p.get("value"), int) and not isinstance(p.get("value"), bool) else [])
    call, rows = await look.search(mf["model"], [["id", "in", ids]], ["id", mf["record_field"], mf["value_field"]],
                                   limit=len(ids))
    by_id = {r.get("id"): r for r in rows}
    own = _M2O_ID.search(str((by_id.get(rid) or {}).get(mf["value_field"]) or "")) if call.ok else None
    if own:  # the line given as the record is the VALUE's own line (e.g. the payment's): never map it to its entry
        other = by_id.get(p.get("value")) if p.get("value") != rid else None
        if other is not None and not _M2O_ID.search(str(other.get(mf["value_field"]) or "")):
            rid = other["id"]  # roles swapped: the other line is the record's (e.g. the invoice's)
        else:
            p.update(model=c.model, value=int(own.group(1)))
            p.pop("record_id", None)  # _fill_record takes the one record of c.model the evidence cites, if exactly one
            look.notes.append(f"{mf['model']} {p.get('record_id', rid)} is the {mf['value_field']}'s own line; "
                              f"the {c.model} is taken from the cited results")
            return None
        p["value"] = int(own.group(1))
        look.notes.append(f"{mf['model']} lines swapped: the {mf['value_field']}'s line was given as the record")
    m = _M2O_ID.search(str((by_id.get(rid) or {}).get(mf["record_field"]) or ""))
    if not call.ok or not m:
        return f"{mf['model']} {rid} has no {mf['record_field']} to map to {c.model}"
    target_id = int(m.group(1))
    val = by_id.get(p.get("value")) if not own else None
    if val is not None:  # the other record given as a line: take its linked record (e.g. the payment)
        v = _M2O_ID.search(str(val.get(mf["value_field"]) or ""))
        if not v:
            return f"{mf['model']} {p['value']} has no {mf['value_field']}"
        p["value"] = int(v.group(1))
    check, rows2 = await look.search(c.model, [["id", "=", target_id]], ["id", "name"], limit=1)
    if not check.ok or len(rows2) != 1:
        return f"{c.model} {target_id} could not be read"
    look.refs.add(check.ref)
    look.notes.append(f"{mf['model']} {rid} mapped to {c.model} {target_id} ({check.ref}), as the catalogue defines")
    p.update(model=c.model, record_id=target_id)
    return None


def _fill_record(c, p: dict, evidence: list[dict], trace: list[ToolCall], notes: list[str]) -> str | None:
    """No record id: the one record of the class's model in the evidence-cited results, if there is exactly one."""
    if isinstance(p.get("record_id"), int) and not isinstance(p.get("record_id"), bool):
        return None
    model = c.model if (p.get("model") in {t.model for t in c.targets} | {c.model, None}) else p.get("model")
    ids = cited_ids(model, evidence, trace)
    if len(ids) != 1:
        return f"no record id given and the cited results show {len(ids)} {model} records (needs exactly one)"
    p.update(model=model, record_id=ids.pop())
    notes.append(f"record id taken from the cited results: {model} {p['record_id']}")
    return None


async def _read_notes(c, p: dict, look: Lookup) -> None:
    """For a class that reverses a deliberate state: make sure the record's name and notes were read."""
    model, rid = p.get("model") or c.model, p.get("record_id")
    if not c.deliberate_state or not isinstance(rid, int):
        return
    want = set(note_fields(model))
    for call in look.trace:
        if call.ok and model in _model_of(call):
            for r in _records(call):
                if r["id"] == rid and want & set(r):
                    if set(NOTE_FIELDS.get(model, ())) <= set(r):
                        return
    await look.search(model, [["id", "=", rid]], ["id", *note_fields(model)], limit=1, archived=True)


def from_text(raw: dict, catalogue, evidence: list[dict], trace: list[ToolCall], notes: list[str]) -> list[dict]:
    """Fix steps given only as text -> proposals, when the text names a class id or a target's field and the
    cited results show exactly one record of that model. Values: fixed classes, or a record id written as
    "(ID n)" in the same step for a record-type value. Anything else stays text."""
    steps = [str(s) for s in raw.get("fix_steps") or [] if isinstance(s, str)] + [str(raw.get("suggested_fix") or "")]
    out = []
    for c in catalogue.classes.values():
        if c.kind != "write":
            continue
        for t in c.targets:
            label = t.field.replace("property_", "").replace("_ids", "").replace("_id", "")
            for step in steps:
                low = step.lower()
                hit = c.id in low or t.field in low or _label(low, label)
                if not hit:
                    continue
                ids = cited_ids(t.model, evidence, trace)
                if len(ids) != 1:
                    continue
                spec = t.spec
                if spec.get("rule") == "fixed":
                    value = None
                elif spec.get("type") == "record":
                    m = re.search(r"\bid[:\s]*(\d+)\b", step, re.I)
                    if not m or int(m.group(1)) not in seen_ids(spec.get("relation") or "", trace):
                        continue
                    value = int(m.group(1))
                else:
                    continue
                prop = {"class": c.id, "model": t.model, "record_id": next(iter(ids)), "field": t.field, "value": value}
                if prop not in out:
                    out.append(prop)
                break
    if out:
        notes.append(f"{len(out)} proposal(s) built from the fix steps' text: {', '.join(p['class'] for p in out)}")
    return out[:3]


def seen_ids(model: str, trace: list[ToolCall]) -> set[int]:
    """Ids of `model` records in any successful tool result."""
    return {r["id"] for c in trace if c.ok and model in _model_of(c) for r in _records(c)}


def _label(text: str, label: str) -> bool:
    """'payment terms' in the text for a field named payment_term (plural and spaces allowed). Only labels of two
    words or more: a one-word label ("active") is too common to name a field."""
    words = [w for w in label.split("_") if w]
    if len(words) < 2:
        return False
    pattern = r"\b" + r"[\s_-]+".join(re.escape(w) + "s?" for w in words) + r"\b"
    return re.search(pattern, text) is not None


async def prepare(raw: dict | None, trace: list[ToolCall], toolbox, notes: list[str]) -> set[str]:
    """Resolve the answer's proposals in place. Returns refs of code lookups that verify a mapped record."""
    if not isinstance(raw, dict) or normalize_verdict(raw.get("verdict")) != "cause":
        return set()
    from .fix_catalogue import ValueRefused, default
    from .prompts import actions_enabled
    cat = default()
    evidence, _ = check_evidence(raw.get("evidence"), trace)
    if not evidence:
        return set()
    if not raw.get("proposed_actions") and actions_enabled():
        built = from_text(raw, cat, evidence, trace, notes)
        if built:
            raw["proposed_actions"] = built
    items = raw.get("proposed_actions")
    if not isinstance(items, list) or not items:
        return set()
    look, kept = Lookup(toolbox, trace, notes), []
    for p in items[:3]:
        if not isinstance(p, dict):
            kept.append(p)
            continue
        p = dict(p)
        try:
            c = cat.get(str(p.get("class") or p.get("class_id") or ""))
        except ValueRefused:
            kept.append(p)
            continue
        why = None
        if c.kind != "handoff":
            why = await _map_record(c, p, look) or _fill_record(c, p, evidence, trace, notes) \
                or await _value_by_name(c, p, look)
        if why:
            notes.append(f"proposed fix dropped: {str(p)[:120]}: {why}")
            continue
        await _read_notes(c, p, look)
        kept.append(p)
    raw["proposed_actions"] = kept
    return look.refs
