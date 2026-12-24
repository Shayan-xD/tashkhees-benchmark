"""Diagnostic tool logic. Plain functions over a read-only client, so they are
testable without MCP. Outputs are deliberately small (low LLM token budgets)."""
import difflib
import re
import xmlrpc.client
from datetime import datetime, timezone

from .odoo_client import ALLOWED_FIELDS, ALLOWED_MODELS

MAX_JOBS = 30
MAX_RECORDS = 25
MAX_FIELDS = 10
MAX_NAMES = 5      # names shown per many2many value
EMPTY = "none"     # an empty linked field (many2one / x2many) in tool results
_NAME_LEN = 80
_STR_LEN = 120
_DOMAIN_LEN = 250
_FIELD_RE = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")
_OPS = {"=", "!=", ">", ">=", "<", "<=", "like", "ilike", "not like", "not ilike", "in", "not in",
        "=like", "=ilike"}
_SKIP_TYPES = {"binary", "html", "properties", "properties_definition", "json"}
# D21: note fields that say why a record is in its state. Read as plain text (tags removed, truncated) so the
# agent can see "discontinued", "replaced", "on purpose". Same models, same allow-list; only these html fields.
NOTE_HTML = {("product.template", "description"), ("product.product", "description"), ("res.partner", "comment")}
_TAG = re.compile(r"<[^>]+>")
_PERMS = (("r", "perm_read"), ("w", "perm_write"), ("c", "perm_create"), ("d", "perm_unlink"))

DEFAULT_FIELDS = {
    "sale.order": ["name", "partner_id", "user_id", "date_order", "state",
                   "amount_untaxed", "amount_tax", "amount_total"],
    "sale.order.line": ["order_id", "product_id", "product_uom_qty", "price_unit", "tax_id", "price_total"],
    "sale.report": ["name", "date", "user_id", "partner_id", "state", "price_total"],
    "account.move": ["name", "move_type", "partner_id", "invoice_date", "state", "payment_state",
                     "amount_untaxed", "amount_tax", "amount_total", "amount_residual", "invoice_origin"],
    "account.move.line": ["move_id", "account_id", "partner_id", "debit", "credit", "reconciled"],
    "account.payment": ["name", "partner_id", "payment_type", "amount", "date", "state", "ref", "is_reconciled"],
    "account.tax": ["name", "amount", "type_tax_use", "price_include", "active"],
    "product.template": ["name", "list_price", "taxes_id", "active", "description_sale"],
    "product.product": ["name", "list_price", "taxes_id", "active", "description_sale"],
    "res.partner": ["name", "is_company", "email", "comment"],
    "res.users": ["login", "name", "active", "share"],
    # Added 2026-11-03 (docs/DECISIONS.md D11): names, states, flags, dates only; no bodies.
    "stock.picking": ["name", "picking_type_id", "partner_id", "origin", "state", "scheduled_date"],
    "stock.move": ["reference", "product_id", "product_uom_qty", "quantity", "state", "picking_id"],
    "stock.route": ["name", "active", "sale_selectable", "product_selectable", "warehouse_ids"],
    "stock.rule": ["name", "action", "route_id", "location_src_id", "location_dest_id", "active"],
    "stock.location": ["complete_name", "usage", "active", "warehouse_id"],
    "stock.warehouse": ["name", "code", "delivery_steps", "reception_steps", "active"],
    "stock.warehouse.orderpoint": ["name", "product_id", "location_id", "product_min_qty", "product_max_qty",
                                   "active"],
    "stock.quant": ["product_id", "location_id", "quantity", "reserved_quantity", "lot_id"],
    "product.pricelist": ["name", "active", "currency_id", "company_id"],
    "product.pricelist.item": ["pricelist_id", "product_tmpl_id", "compute_price", "fixed_price",
                               "percent_price", "date_start", "date_end", "min_quantity"],
    "account.fiscal.position": ["name", "auto_apply", "country_id", "active"],
    "account.fiscal.position.tax": ["position_id", "tax_src_id", "tax_dest_id"],
    "account.payment.term": ["name", "active"],
    "account.payment.term.line": ["payment_id", "value", "value_amount", "nb_days", "delay_type"],
    "mail.template": ["name", "model", "subject", "email_to"],  # the client refuses any other field
    # Added 2026-11-04 (D13): names, states, flags, dates, amounts; never notes or bodies.
    "purchase.order": ["name", "partner_id", "state", "date_order", "date_planned", "amount_total",
                       "invoice_status", "receipt_status", "requisition_id"],
    "purchase.order.line": ["order_id", "product_id", "product_qty", "qty_received", "qty_invoiced", "price_unit",
                            "date_planned"],
    "purchase.requisition": ["name", "type_id", "vendor_id", "state", "date_end", "ordering_date"],
    "mrp.production": ["name", "product_id", "product_qty", "bom_id", "state", "reservation_state",
                       "date_start", "components_availability"],
    "mrp.bom": ["product_tmpl_id", "type", "code", "active", "product_qty", "subcontractor_ids"],
    "mrp.bom.line": ["bom_id", "product_id", "product_qty"],
    "mrp.workcenter": ["name", "code", "active", "working_state"],
    "mrp.routing.workcenter": ["name", "bom_id", "workcenter_id", "active", "time_cycle_manual"],
    "pos.config": ["name", "active", "payment_method_ids", "journal_id", "limit_categories",
                   "iface_available_categ_ids", "current_session_state"],
    "pos.session": ["name", "config_id", "user_id", "state", "start_at", "stop_at"],
    "pos.order": ["name", "session_id", "partner_id", "state", "amount_total", "date_order"],
    "pos.payment.method": ["name", "active", "journal_id", "is_cash_count", "split_transactions"],
    "account.account": ["code", "name", "account_type", "deprecated", "reconcile"],
    "account.journal": ["name", "code", "type", "active", "company_id"],
    "stock.landed.cost": ["name", "date", "state", "amount_total", "picking_ids", "vendor_bill_id"],
    # Added 2026-12-01; the client refuses any field outside ALLOWED_FIELDS for these.
    "ir.mail_server": ["name", "smtp_host", "smtp_port", "smtp_encryption", "from_filter", "active"],
    "mail.mail": ["subject", "state", "failure_reason", "scheduled_date", "create_date"],
    "pos.category": ["name"],
}


class ToolInputError(ValueError):
    """Bad arguments from the model; returned to it as an error message."""


# ------------------------------------------------------------------ helpers

def _short_dt(value) -> str:
    return value[:16] if value else "never"  # "YYYY-MM-DD HH:MM" (UTC)


def _short(value, n=_STR_LEN):
    if isinstance(value, str) and len(value) > n:
        return value[: n - 3] + "..."
    return value


def _m2o(value):
    return f"{value[1]} [{value[0]}]" if isinstance(value, (list, tuple)) and len(value) == 2 else None


def _perms(row) -> str:
    return "".join(p for p, k in _PERMS if row[k]) or "-"


def _names(client, model: str, ids: list[int]) -> dict[int, str]:
    if not ids or model not in ALLOWED_MODELS:
        return {}
    rows = client.call(model, "read", [list(ids)], fields=["display_name"])
    return {r["id"]: _short(r["display_name"], 60) for r in rows}


def _fmt_rows(client, rows: list[dict], meta: dict) -> list[dict]:
    """Many2one -> 'Name [id]', x2many -> names (capped), strings truncated, False -> None.
    An empty linked field (many2one, many2many, one2many) shows as EMPTY ("none"), so "no
    value" is unmistakable instead of a bare [] or null."""
    rel_ids: dict[str, set] = {}
    for r in rows:
        for f, v in r.items():
            if meta.get(f, {}).get("type") in ("many2many", "one2many") and v:
                rel_ids.setdefault(f, set()).update(v[:MAX_NAMES])
    names = {f: _names(client, meta[f]["relation"], sorted(ids)) for f, ids in rel_ids.items()}
    out = []
    for r in rows:
        rec = {}
        for f, v in r.items():
            t = meta.get(f, {}).get("type")
            if t == "many2one":
                rec[f] = _m2o(v) or EMPTY
            elif t in ("many2many", "one2many"):
                if not v:
                    rec[f] = EMPTY
                    continue
                shown = [names.get(f, {}).get(i, str(i)) for i in v[:MAX_NAMES]]
                rec[f] = shown + ([f"+{len(v) - MAX_NAMES} more"] if len(v) > MAX_NAMES else [])
            elif t == "html":  # only NOTE_HTML fields get here: plain text, short
                rec[f] = _short(" ".join(_TAG.sub(" ", v).split())) if v else None
            elif v is False and t not in ("boolean", "integer", "float", "monetary"):
                rec[f] = None
            else:
                rec[f] = _short(v)
        out.append(rec)
    return out


def closest_fields(name: str, meta: dict, n: int = 5) -> list[str]:
    """Valid field names most like `name`: substring matches first, then fuzzy matches."""
    base = name.split(".")[0].lower()
    valid = [f for f, m in meta.items() if m.get("type") not in _SKIP_TYPES]
    subs = sorted((f for f in valid if base and (base in f or f in base)), key=len)
    fuzzy = difflib.get_close_matches(base, valid, n=n, cutoff=0.6)
    return list(dict.fromkeys(fuzzy[:1] + subs + fuzzy))[:n]


def _unknown_field(field: str, model: str, meta: dict) -> "ToolInputError":
    hint = closest_fields(str(field), meta)
    return ToolInputError(f"unknown field '{field}' on {model}"
                          + (f"; closest valid fields: {', '.join(hint)}" if hint else ""))


def _fault_text(e: xmlrpc.client.Fault) -> str:
    lines = [ln for ln in str(e.faultString).strip().splitlines() if ln.strip()]
    return _short(lines[-1] if lines else "Odoo error", 200)


def _user(client, login: str) -> dict:
    rows = client.call("res.users", "search_read", [[("login", "=", login)]],
                       fields=["name", "login", "groups_id", "share", "active"], limit=1,
                       context={"active_test": False})
    if not rows:
        raise ToolInputError(f"no user with login '{login}'")
    return rows[0]


# ------------------------------------------------------------------ tools

def get_scheduled_jobs(client, name_contains: str | None = None,
                       only_inactive: bool = False, limit: int = 15) -> dict:
    domain = []
    if name_contains:
        domain.append(("name", "ilike", name_contains))
    if only_inactive:
        domain.append(("active", "=", False))
    limit = max(1, min(int(limit), MAX_JOBS))
    rows = client.call("ir.cron", "search_read", [domain],
                       fields=["name", "active", "lastcall", "nextcall", "interval_number", "interval_type"],
                       order="active, name", limit=limit + 1,  # +1 to detect truncation
                       context={"active_test": False})
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    jobs = [{
        "id": r["id"],
        "name": (r["name"] or "")[:_NAME_LEN],
        "active": r["active"],
        "last_run": _short_dt(r["lastcall"]),
        "next_run": _short_dt(r["nextcall"]),
        "every": f"{r['interval_number']} {r['interval_type']}",
        "overdue": bool(r["active"] and r["nextcall"] and r["nextcall"] < now),
    } for r in rows[:limit]]
    return {"count": len(jobs), "truncated": len(rows) > limit, "jobs": jobs}


def search_records(client, model: str, filters: list | None = None, fields: list[str] | None = None,
                   limit: int = 10, order: str | None = None, include_archived: bool = False) -> dict:
    if model not in ALLOWED_MODELS:
        raise ToolInputError(f"model '{model}' is not allowed; allowed: {', '.join(sorted(ALLOWED_MODELS))}")
    meta = client.call(model, "fields_get", [], attributes=["type", "relation"])
    domain = []
    for f in filters or []:
        if f in ("|", "&", "!"):
            domain.append(f)
            continue
        if not (isinstance(f, (list, tuple)) and len(f) == 3):
            raise ToolInputError(f"filter must be [field, operator, value], got {f!r}")
        field, op, value = f
        if not (isinstance(field, str) and _FIELD_RE.match(field) and field.split(".")[0] in meta):
            raise _unknown_field(field, model, meta)
        if model in ALLOWED_FIELDS and field.split(".")[0] not in ALLOWED_FIELDS[model]:
            raise ToolInputError(f"'{field}' of {model} is not readable; readable: {sorted(ALLOWED_FIELDS[model])}")
        head = field.split(".")[0]
        if "." in field and meta[head].get("type") not in ("many2one", "one2many", "many2many"):
            hint = (" For saved filters use get_report_filters instead." if model == "ir.filters" else "")
            raise ToolInputError(f"'{head}' on {model} is not a relation ({meta[head].get('type')}), so "
                                 f"'{field}' is not a valid path; filter on it directly, e.g. "
                                 f"[{head!r}, {op!r}, {value!r}].{hint}")
        if op not in _OPS:
            raise ToolInputError(f"operator '{op}' not allowed; use one of {sorted(_OPS)}")
        domain.append([field, op, value])
    wanted = fields or DEFAULT_FIELDS.get(model, ["display_name"])
    restricted = ALLOWED_FIELDS.get(model)
    use = [f for f in wanted if f in meta and (meta[f]["type"] not in _SKIP_TYPES or (model, f) in NOTE_HTML)
           and (restricted is None or f in restricted)][:MAX_FIELDS]
    ignored = [f for f in wanted if f not in use]
    linked = [f for f in ignored if isinstance(f, str) and "." in f]
    if not use:
        # An empty field list would make Odoo return EVERY field (some unreadable for the
        # read-only user, so the call fails). Never send it; tell the model what to ask instead.
        raise ToolInputError(_no_fields_message(model, ignored, linked, meta))
    for part in (order or "").split(",") if order else []:
        name = part.split()[0] if part.split() else ""
        if not (_FIELD_RE.match(name) and name in meta):
            if _FIELD_RE.match(name):
                raise _unknown_field(name, model, meta)
            raise ToolInputError(f"bad order '{order}'")
        if restricted is not None and name not in restricted:
            raise ToolInputError(f"cannot order by '{name}' of {model}; readable: {sorted(restricted)}")
    ctx = {"active_test": not include_archived}
    limit = max(1, min(int(limit), MAX_RECORDS))
    try:
        total = client.call(model, "search_count", [domain], context=ctx)
        rows = client.call(model, "search_read", [domain], fields=use, limit=limit,
                           order=order or "id desc", context=ctx)
    except xmlrpc.client.Fault as e:
        raise ToolInputError(_fault_text(e)) from None
    res = {"model": model, "total": total, "returned": len(rows), "records": _fmt_rows(client, rows, meta)}
    if ignored:
        res["ignored_fields"] = ignored
        hints = {f: closest_fields(f, meta) for f in ignored if f not in meta}
        if hints := {f: h for f, h in hints.items() if h}:
            res["did_you_mean"] = hints
        if linked:
            res["note"] = _linked_note(linked)
    return res


def _linked_note(linked: list[str]) -> str:
    head = linked[0].split(".")[0]
    return (f"Linked fields such as {linked[0]} are not supported: linked fields already return their name "
            f'as "Name [id]", so request {head}, never {linked[0]}. For other fields of the related records, '
            f"do a second search on the related model.")


def _no_fields_message(model: str, ignored: list, linked: list[str], meta: dict) -> str:
    """Why nothing was read: every requested field was dropped."""
    shown = ", ".join(str(f) for f in ignored[:MAX_FIELDS]) or "(none)"
    msg = f"none of the requested fields can be returned for {model} ({shown}); nothing was read."
    if linked:
        return f"{msg} {_linked_note(linked)}"
    hints = sorted({h for f in ignored if f not in meta for h in closest_fields(str(f), meta)})
    restricted = ALLOWED_FIELDS.get(model)
    if restricted is not None:
        return f"{msg} Readable fields: {', '.join(sorted(restricted))}."
    return f"{msg} Use plain field names of {model}" + (f", e.g. {', '.join(hints[:5])}." if hints else ".")


def get_access_rules(client, model: str | None = None, user_login: str | None = None) -> dict:
    if not model and not user_login:
        raise ToolInputError("give a model (e.g. 'sale.order') and/or a user_login")
    out: dict = {}
    user_groups: set[int] = set()
    if user_login:
        u = _user(client, user_login)
        user_groups = set(u["groups_id"])
        groups = client.call("res.groups", "read", [u["groups_id"]], fields=["full_name"])
        out["user"] = {"id": u["id"], "login": u["login"], "name": u["name"], "active": u["active"],
                       "internal_user": not u["share"],
                       "groups": sorted(g["full_name"] for g in groups)[:30]}
    ctx = {"active_test": False}
    rule_domain = [("model_id.model", "=", model)] if model else [("groups", "in", sorted(user_groups))]
    rules = client.call("ir.rule", "search_read", [rule_domain],
                        fields=["name", "model_id", "groups", "domain_force", "global", "active",
                                "perm_read", "perm_write", "perm_create", "perm_unlink",
                                "write_date", "write_uid"],
                        order="write_date desc", limit=20, context=ctx)
    gnames = _names(client, "res.groups", sorted({g for r in rules for g in r["groups"]}))
    out["record_rules"] = [{
        "id": r["id"], "name": r["name"], "model": _m2o(r["model_id"]),
        "groups": [gnames.get(g, str(g)) for g in r["groups"]] or "ALL USERS (global)",
        "domain": _short(r["domain_force"] or "[]", _DOMAIN_LEN),
        "active": r["active"], "perms": _perms(r),
        **({"applies_to_user": bool(r["active"] and (r["global"] or user_groups & set(r["groups"])))}
           if user_login else {}),
        "modified": _short_dt(r["write_date"]), "modified_by": _m2o(r["write_uid"]),
    } for r in rules]
    if model:
        acls = client.call("ir.model.access", "search_read", [[("model_id.model", "=", model)]],
                           fields=["name", "group_id", "perm_read", "perm_write", "perm_create",
                                   "perm_unlink", "active"], limit=15, context=ctx)
        out["access_rights"] = [{
            "id": a["id"], "group": _m2o(a["group_id"]) or "ALL USERS", "perms": _perms(a), "active": a["active"],
            **({"applies_to_user": bool(a["active"] and (not a["group_id"] or a["group_id"][0] in user_groups))}
               if user_login else {}),
        } for a in acls]
    return out


_COMPANY_FIELDS = ["name", "currency_id", "country_id", "account_sale_tax_id", "account_purchase_tax_id",
                   "tax_calculation_rounding_method", "fiscalyear_last_month", "fiscalyear_last_day",
                   "period_lock_date", "fiscalyear_lock_date", "tax_lock_date"]


def get_settings(client) -> dict:
    meta = client.call("res.company", "fields_get", [], attributes=["type", "relation"])
    companies = client.call("res.company", "search_read", [[]],  # main company (lowest id) first
                            fields=[f for f in _COMPANY_FIELDS if f in meta], limit=5, order="id")
    tax_meta = client.call("account.tax", "fields_get", [], attributes=["type", "relation"])
    taxes = client.call("account.tax", "search_read", [[("type_tax_use", "in", ["sale", "purchase"])]],
                        fields=DEFAULT_FIELDS["account.tax"], limit=15, context={"active_test": False})
    return {"companies": _fmt_rows(client, companies, meta), "taxes": _fmt_rows(client, taxes, tax_meta)}


def get_report_filters(client, model: str | None = None, user_login: str | None = None) -> dict:
    domain: list = []
    if model:
        domain.append(("model_id", "=", model))
    if user_login:
        uid = _user(client, user_login)["id"]
        domain += ["|", ("user_id", "=", uid), ("user_id", "=", False)]
    rows = client.call("ir.filters", "search_read", [domain],
                       fields=["name", "model_id", "user_id", "is_default", "domain", "context",
                               "active", "write_date"],
                       order="write_date desc", limit=15, context={"active_test": False})
    return {"count": len(rows), "filters": [{
        "name": r["name"], "model": r["model_id"],
        "owner": _m2o(r["user_id"]) or "shared (all users)",
        "is_default": r["is_default"], "active": r["active"],
        "domain": _short(r["domain"], _DOMAIN_LEN), "context": _short(r["context"], 100),
        "modified": _short_dt(r["write_date"]),
    } for r in rows]}


def get_unreconciled_payments(client, partner: str | None = None, limit: int = 10) -> dict:
    domain = [("is_reconciled", "=", False), ("state", "=", "posted")]
    if partner:
        domain.append(("partner_id.name", "ilike", partner))
    limit = max(1, min(int(limit), MAX_RECORDS))
    pays = client.call("account.payment", "search_read", [domain],
                       fields=["name", "partner_id", "payment_type", "partner_type", "amount", "date", "ref"],
                       order="date desc", limit=limit)
    out = []
    for p in pays:
        inv_type = "out_invoice" if p["partner_type"] == "customer" else "in_invoice"
        invs = client.call("account.move", "search_read", [[
            ("partner_id", "=", p["partner_id"] and p["partner_id"][0]), ("move_type", "=", inv_type),
            ("state", "=", "posted"), ("payment_state", "in", ["not_paid", "partial"])]],
            fields=["name", "invoice_date", "amount_total", "amount_residual", "payment_state"],
            order="invoice_date desc", limit=3)
        out.append({
            "payment_id": p["id"], "payment": p["name"], "partner": _m2o(p["partner_id"]), "type": p["payment_type"],
            "amount": p["amount"], "date": p["date"], "memo": _short(p["ref"] or None, 60),
            "open_invoices_of_partner": [{
                "id": i["id"], "invoice": i["name"], "date": i["invoice_date"], "total": i["amount_total"],
                "residual": i["amount_residual"], "payment_state": i["payment_state"],
                "same_amount_as_payment": abs(i["amount_residual"] - p["amount"]) < 0.01,
            } for i in invs],
        })
    return {"count": len(out), "unreconciled_payments": out}
