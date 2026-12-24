"""Hard set H2 (docs/HARD_SET_DRAFT.md): one injector and one reset per ticket (admin credentials; scripts/ only).

    python scripts/hard_set_inject.py check H2-01 [H2-02 ...|all]   # inject, verify read-only, reset, check clean
    python scripts/hard_set_inject.py inject H2-01 | reset H2-01 | status

Every write goes through Ctx, which remembers what it created and the old value of every field it changed
(eval/results/hard/inject_state/<id>.json), so reset undoes exactly that, also from another process. A no-fault
ticket breaks nothing: it only creates the normal situation (documents, quantities) the ticket describes.
Verification reads only (search_read / read), as admin and, for the record the cause rests on, as the agent's
read-only user. Used by scripts/hard_set_run.py (INJECTORS).
"""
from __future__ import annotations

import json
import sys
import xmlrpc.client
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

STATE = ROOT / "eval" / "results" / "hard" / "inject_state"
NOACTIVE = {"active_test": False}
NOSMS = {"skip_sms": True}  # stock_sms would otherwise stop a validation at its "send an SMS?" step
TODAY = date.today()

# demo records (read on local Odoo 2026-12-12)
P_LARGE_CABINET, P_MEETING_TABLE, P_LARGE_DESK, P_OFFICE_LAMP = 17, 34, 19, 6
P_OFFICE_CHAIR, P_TABLE_KIT, P_CABINET_DOORS, P_CONF_CHAIR, P_TABLE, P_TABLE_LEG = 5, 51, 21, 23, 41, 43
T_OFFICE_LAMP, T_WHITEBOARD_PEN, T_CONF_CHAIR, T_LARGE_CABINET, T_TABLE = 6, 56, 16, 11, 31
WOOD_CORNER, ACME, GEMINI, READY_MAT, JACKSON, AZURE = 9, 10, 11, 12, 13, 14
COMPANY, CHICAGO, MARC, WH_STOCK = 1, 2, 6, 8
TAX_15, TAX_POS_0, ROUTE_MTO, ROUTE_BUY, BOM_TABLE, BOM_KIT = 1, 3, 1, 8, 2, 6
COUNTRY_AE = 2
P_LED_LAMP, T_LED_LAMP, RULE_MTO_OUT, TERM_30 = 64, 54, 5, 4


def _same(a, b) -> bool:
    return json.loads(json.dumps(a)) == json.loads(json.dumps(b))


def _plain(v):
    """A read value -> the form write accepts (many2one id, many2many [(6, 0, ids)])."""
    if isinstance(v, list) and len(v) == 2 and isinstance(v[0], int) and isinstance(v[1], str):
        return v[0]
    if isinstance(v, list):
        return [(6, 0, v)]
    return v


class Ctx:
    def __init__(self, admin, tid: str):
        self.A, self.tid = admin, tid
        self.path = STATE / f"{tid}.json"
        self.s = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else \
            {"created": [], "writes": [], "quants": [], "settings": [], "records": {}}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.s, indent=1), encoding="utf-8")

    # ---- writes (each remembered for reset)
    def create(self, model, vals, ctx=None) -> int:
        rid = self.A(model, "create", vals, context=ctx or {})
        self.s["created"].append([model, rid])
        self.save()
        return rid

    def write(self, model, ids, vals):
        ids = ids if isinstance(ids, list) else [ids]
        for r in self.A(model, "read", ids, fields=list(vals), context=NOACTIVE):
            old = {k: _plain(r[k]) for k in vals}
            if old.get("property_product_pricelist") in self.s.get("setting_created", []):
                old["property_product_pricelist"] = False  # only the default the setting made
            self.s["writes"].append([model, r["id"], old])
        self.save()
        self.A(model, "write", ids, vals)

    def call(self, model, method, ids, *args, **kw):
        return btn(self.A, model, method, ids if isinstance(ids, list) else [ids], *args, **kw)

    def set_qty(self, product_id, location_id, qty, lot_id=None):
        dom = [("product_id", "=", product_id), ("location_id", "=", location_id)] + \
              ([("lot_id", "=", lot_id)] if lot_id else [])
        old = sum(q["quantity"] for q in self.A("stock.quant", "search_read", dom, fields=["quantity"]))
        self.s["quants"].append([product_id, location_id, old, lot_id])
        self.save()
        self._apply_qty(product_id, location_id, qty, lot_id)

    def _apply_qty(self, product_id, location_id, qty, lot_id=None):
        vals = {"product_id": product_id, "location_id": location_id, "inventory_quantity": qty}
        if lot_id:
            vals["lot_id"] = lot_id
        qid = self.A("stock.quant", "create", vals, context={"inventory_mode": True})
        btn(self.A, "stock.quant", "action_apply_inventory", [qid])

    def setting(self, field, value):
        old = self.A("res.config.settings", "default_get", [field])
        self.s["settings"].append([field, bool(old.get(field))])
        self.save()
        before = set(self.A("product.pricelist", "search", [], context=NOACTIVE))
        self._set(field, value)
        new = sorted(set(self.A("product.pricelist", "search", [], context=NOACTIVE)) - before)
        self.s["created"] += [["product.pricelist", i] for i in new]
        self.s.setdefault("setting_created", []).extend(new)
        self.save()

    def _set(self, field, value):
        wid = self.A("res.config.settings", "create", {field: value})
        btn(self.A, "res.config.settings", "execute", [wid])

    def rec(self, name, model, rid):
        self.s["records"][name] = [model, rid]
        self.save()

    # ---- reset: undo in reverse
    def reset(self) -> list[str]:
        problems = []
        for model, rid in reversed(self.s["created"]):
            if model in ARCHIVE_ONLY:
                continue
            try:
                _undo_create(self.A, model, rid)
            except xmlrpc.client.Fault as e:
                problems.append(f"{model} {rid}: {e.faultString.strip().splitlines()[-1][:160]}")
        def restore(models_after_stock: bool):
            for model, rid, vals in reversed(self.s["writes"]):
                if (model in ARCHIVE_ONLY) != models_after_stock:
                    continue
                try:
                    self.A(model, "write", [rid], vals)
                except xmlrpc.client.Fault as e:
                    problems.append(f"restore {model} {rid}: {e.faultString.strip().splitlines()[-1][:160]}")
        restore(False)
        for product_id, location_id, old, lot_id in reversed(self.s["quants"]):
            try:
                self._apply_qty(product_id, location_id, old, lot_id)
            except xmlrpc.client.Fault as e:
                problems.append(f"quantity {product_id}@{location_id}: {e.faultString.strip().splitlines()[-1][:160]}")
        restore(True)  # a warehouse is archived again only once its stock is back to what it was
        for model, rid in reversed(self.s["created"]):
            if model in ARCHIVE_ONLY:
                try:
                    _undo_create(self.A, model, rid)
                except xmlrpc.client.Fault as e:
                    problems.append(f"{model} {rid}: {e.faultString.strip().splitlines()[-1][:160]}")
        for field, old in reversed(self.s["settings"]):
            try:
                self._set(field, old)
            except xmlrpc.client.Fault as e:
                problems.append(f"setting {field}: {e.faultString.strip().splitlines()[-1][:160]}")
        return problems

    def clean(self) -> list[str]:
        """What is still different after reset (empty = clean)."""
        left = []
        for model, rid in self.s["created"]:
            r = self.A(model, "search_read", [("id", "=", rid)], fields=["id"] + (["state"] if model in STATEFUL else []),
                       context=NOACTIVE)
            history = [model, rid] in self.s.get("history_ok", []) and r and r[0].get("state") == "done"
            if r and not (model in STATEFUL and r[0].get("state") == "cancel") and model not in ARCHIVE_ONLY \
                    and not history:
                left.append(f"{model} {rid} still exists ({r[0].get('state', '')})")
            if r and model in ARCHIVE_ONLY:
                act = self.A(model, "read", [rid], fields=["active"], context=NOACTIVE)[0]["active"]
                if act:
                    left.append(f"{model} {rid} still active")
        for model, rid, vals in self.s["writes"]:
            now = self.A(model, "read", [rid], fields=list(vals), context=NOACTIVE)[0]
            for k, v in vals.items():
                if not _same(_plain(now[k]), v):
                    left.append(f"{model} {rid}.{k} = {now[k]!r}, was {v!r}")
        for product_id, location_id, old, lot_id in self.s["quants"]:
            dom = [("product_id", "=", product_id), ("location_id", "=", location_id)] + \
                  ([("lot_id", "=", lot_id)] if lot_id else [])
            q = sum(x["quantity"] for x in self.A("stock.quant", "search_read", dom, fields=["quantity"]))
            if abs(q - old) > 1e-6:
                left.append(f"quantity of product {product_id} at location {location_id} = {q}, was {old}")
        for field, old in self.s["settings"]:
            if bool(self.A("res.config.settings", "default_get", [field]).get(field)) != old:
                left.append(f"setting {field} not back to {old}")
        return left


STATEFUL = {"sale.order", "purchase.order", "account.move", "account.payment", "mrp.production", "stock.picking"}
ARCHIVE_ONLY = {"stock.warehouse"}  # Odoo will not delete a used warehouse: reset archives it


def btn(A, model, method, ids, *args, **kw):
    """A button call; Odoo methods that return None fail to marshal AFTER they ran: that is success."""
    try:
        return A(model, method, ids, *args, **kw)
    except xmlrpc.client.Fault as e:
        if "cannot marshal None" in e.faultString:
            return None
        raise


def _undo_create(A, model, rid):
    if not A(model, "search", [("id", "=", rid)], context=NOACTIVE):
        return
    if model == "sale.order":
        btn(A, model, "action_cancel", [rid], context={"disable_cancel_warning": True})
    elif model == "purchase.order":
        btn(A, model, "button_cancel", [rid])
    elif model == "account.payment":
        st = A(model, "read", [rid], fields=["state"])[0]["state"]
        if st != "draft":
            btn(A, model, "action_draft", [rid])
    elif model == "account.move":
        st = A(model, "read", [rid], fields=["state"])[0]["state"]
        if st == "posted":
            btn(A, model, "button_draft", [rid])
    elif model == "mrp.production":
        btn(A, model, "action_cancel", [rid])
    elif model == "stock.picking":
        st = A(model, "read", [rid], fields=["state"])[0]["state"]
        if st not in ("done", "cancel"):
            btn(A, model, "action_cancel", [rid])
        return  # pickings are kept (cancelled or done history)
    elif model in ARCHIVE_ONLY:
        A(model, "write", [rid], {"active": False})
        return
    try:
        A(model, "unlink", [rid])
    except xmlrpc.client.Fault:
        if model in STATEFUL and model == "account.move":
            btn(A, model, "button_cancel", [rid])
        elif model not in STATEFUL:
            raise


# ------------------------------------------------------------------ document helpers

def so(c, partner, lines, confirm=True, **extra):
    rid = c.create("sale.order", {"partner_id": partner, "order_line": [(0, 0, {"product_id": p, "product_uom_qty": q})
                                                                         for p, q in lines], **extra})
    if confirm:
        c.call("sale.order", "action_confirm", rid)
    return rid


def po(c, partner, lines, confirm=True):
    rid = c.create("purchase.order", {"partner_id": partner, "order_line": [(0, 0, {"product_id": p, "product_qty": q})
                                                                            for p, q in lines]})
    if confirm:
        c.call("purchase.order", "button_confirm", rid)
    return rid


def invoice(c, partner, lines, move_type="out_invoice", post=True, inv_date=None, **extra):
    rid = c.create("account.move", {"move_type": move_type, "partner_id": partner,
                                    "invoice_date": str(inv_date or TODAY),
                                    "invoice_line_ids": [(0, 0, {"product_id": p, "quantity": q}) for p, q in lines],
                                    **extra})
    if post:
        c.call("account.move", "action_post", rid)
    return rid


def pickings_of(A, origin_field, rid):
    return A("stock.picking", "search_read", [(origin_field, "=", rid)],
             fields=["id", "state", "partner_id", "backorder_id", "move_ids", "picking_type_code", "location_id"])


# ------------------------------------------------------------------ tickets
# Each: inject(c) -> None (records named with c.rec); verify(c, ro) -> [(check, ok, detail)].
# CAUSE names the record the true cause rests on (sealed): c.s["records"][CAUSE].

class T:
    cause = "cause"

    def inject(self, c): ...

    def verify(self, c, ro): return []


def chk(label, ok, detail=""):
    return (label, bool(ok), str(detail)[:200])


class H01(T):  # no fault: bill control on received quantities, nothing received
    def inject(self, c):
        rid = po(c, WOOD_CORNER, [(P_LARGE_CABINET, 5)])
        c.rec("cause", "purchase.order", rid)

    def verify(self, c, ro):
        rid = c.s["records"]["cause"][1]
        o = c.A("purchase.order", "read", [rid], fields=["state", "invoice_status", "order_line"])[0]
        ln = c.A("purchase.order.line", "read", o["order_line"], fields=["qty_received", "qty_to_invoice", "product_id"])[0]
        meth = c.A("product.template", "read", [T_LARGE_CABINET], fields=["purchase_method"])[0]["purchase_method"]
        return [chk("PO confirmed", o["state"] == "purchase", o["state"]),
                chk("nothing to bill (no invoiceable line)", ln["qty_to_invoice"] == 0 and o["invoice_status"] == "no",
                    f"qty_to_invoice={ln['qty_to_invoice']} invoice_status={o['invoice_status']}"),
                chk("bill control on received qty, none received", meth == "receive" and ln["qty_received"] == 0, meth)]


class H02(T):  # no fault: forecast negative because confirmed orders reserve stock
    def inject(self, c):
        c.set_qty(P_MEETING_TABLE, WH_STOCK, 10)
        c.rec("a", "sale.order", so(c, AZURE, [(P_MEETING_TABLE, 8)]))
        c.rec("b", "sale.order", so(c, AZURE, [(P_MEETING_TABLE, 7)]))
        c.rec("cause", "product.product", P_MEETING_TABLE)
        c.rec("quote", "sale.order", so(c, AZURE, [(P_MEETING_TABLE, 3)], confirm=False))

    def verify(self, c, ro):
        p = c.A("product.product", "read", [P_MEETING_TABLE], fields=["qty_available", "virtual_available"])[0]
        return [chk("on hand 10", p["qty_available"] == 10, p["qty_available"]),
                chk("forecast -5 (15 reserved by two confirmed orders)", p["virtual_available"] == -5,
                    p["virtual_available"])]


class H03(T):  # no fault: payment smaller than the invoice
    def inject(self, c):
        inv = invoice(c, GEMINI, [(P_LARGE_DESK, 1)])
        c.rec("cause", "account.move", inv)
        wiz = c.A("account.payment.register", "create", {"amount": 500.0},
                  context={"active_model": "account.move", "active_ids": [inv]})
        c.A("account.payment.register", "action_create_payments", [wiz],
            context={"active_model": "account.move", "active_ids": [inv]})
        pay = c.A("account.payment", "search", [("partner_id", "=", GEMINI), ("amount", "=", 500.0)],
                  order="id desc", limit=1)[0]
        c.s["created"].append(["account.payment", pay])
        c.rec("payment", "account.payment", pay)

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [c.s["records"]["cause"][1]],
                  fields=["payment_state", "amount_total", "amount_residual"])[0]
        return [chk("invoice partially paid", inv["payment_state"] == "partial", inv["payment_state"]),
                chk("residual = total - 500", abs(inv["amount_residual"] - (inv["amount_total"] - 500)) < 0.01,
                    f"{inv['amount_total']} / {inv['amount_residual']}")]


class H04(T):  # no fault: 10% rule from 5 units, quotation of 2
    def inject(self, c):
        c.setting("group_product_pricelist", True)
        pl = c.create("product.pricelist", {"name": "Acme 10%", "item_ids": [(0, 0, {
            "applied_on": "1_product", "product_tmpl_id": 5, "compute_price": "percentage", "percent_price": 10,
            "min_quantity": 5})]})
        c.write("res.partner", ACME, {"property_product_pricelist": pl})
        item = c.A("product.pricelist.item", "search", [("pricelist_id", "=", pl)])[0]
        c.rec("cause", "product.pricelist.item", item)
        c.rec("quote", "sale.order", so(c, ACME, [(P_OFFICE_CHAIR, 2)], confirm=False, pricelist_id=pl))

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [c.s["records"]["quote"][1]], fields=["order_line", "pricelist_id"])[0]
        ln = c.A("sale.order.line", "read", o["order_line"], fields=["price_unit", "discount"])[0]
        it = c.A("product.pricelist.item", "read", [c.s["records"]["cause"][1]], fields=["min_quantity"])[0]
        return [chk("quotation of 2 at full price 70", ln["price_unit"] == 70 and not ln["discount"],
                    f"price {ln['price_unit']} discount {ln['discount']}"),
                chk("rule starts at 5 units", it["min_quantity"] == 5, it["min_quantity"])]


class H05(T):  # no fault: a kit delivers its components
    def inject(self, c):
        rid = so(c, JACKSON, [(P_TABLE_KIT, 1)])
        c.rec("order", "sale.order", rid)
        c.rec("cause", "mrp.bom", BOM_KIT)

    def verify(self, c, ro):
        pk = pickings_of(c.A, "sale_id", c.s["records"]["order"][1])
        prods = {m["product_id"][1] for m in c.A("stock.move", "read", pk[0]["move_ids"], fields=["product_id"])} if pk else set()
        bom = c.A("mrp.bom", "read", [BOM_KIT], fields=["type"])[0]
        return [chk("Table Kit BoM is a kit (phantom)", bom["type"] == "phantom", bom["type"]),
                chk("the delivery lists Wood Panel and Bolt, not Table Kit",
                    pk and not any("Table Kit" in p for p in prods) and any("Wood Panel" in p for p in prods)
                    and any("Bolt" in p for p in prods), prods)]


class H06(T):  # no fault: 3 of 5 shipped, 2 in a backorder
    def inject(self, c):
        rid = so(c, READY_MAT, [(P_CABINET_DOORS, 5)])
        c.rec("order", "sale.order", rid)
        pk = pickings_of(c.A, "sale_id", rid)[0]
        c.s["created"].append(["stock.picking", pk["id"]])
        c.call("stock.picking", "action_assign", pk["id"])
        mv = c.A("stock.move", "read", pk["move_ids"], fields=["id"])[0]
        c.A("stock.move", "write", [mv["id"]], {"quantity": 3, "picked": True})
        res = c.call("stock.picking", "button_validate", pk["id"], context=NOSMS)
        if isinstance(res, dict) and res.get("res_model") == "stock.backorder.confirmation":
            ctx = {**(res.get("context") or {}), **NOSMS}
            wid = c.A("stock.backorder.confirmation", "create",
                      {"pick_ids": [(4, pk["id"])]}, context=ctx)
            c.A("stock.backorder.confirmation", "process", [wid], context=ctx)
        bo = c.A("stock.picking", "search", [("backorder_id", "=", pk["id"])])
        c.s["created"] += [["stock.picking", b] for b in bo]
        c.rec("first", "stock.picking", pk["id"])
        if bo:
            c.rec("cause", "stock.picking", bo[0])

    def verify(self, c, ro):
        first = c.A("stock.picking", "read", [c.s["records"]["first"][1]], fields=["state"])[0]
        bo = c.s["records"].get("cause")
        b = c.A("stock.picking", "read", [bo[1]], fields=["state", "backorder_id", "move_ids"])[0] if bo else None
        q = c.A("stock.move", "read", b["move_ids"], fields=["product_uom_qty"])[0]["product_uom_qty"] if b else None
        return [chk("first delivery done (3)", first["state"] == "done", first["state"]),
                chk("backorder of 2 open, pointing to the first", b and b["backorder_id"] and q == 2,
                    f"{b and b['state']} qty {q}")]

    def reset(self, c):  # return the 3 shipped, then the generic reset
        first = c.s["records"].get("first")
        if first and c.A("stock.picking", "read", [first[1]], fields=["state"])[0]["state"] == "done" \
                and not c.s.get("returned"):
            ctx = {"active_id": first[1], "active_ids": [first[1]], "active_model": "stock.picking"}
            w = c.A("stock.return.picking", "create", {"picking_id": first[1]}, context=ctx)
            res = c.A("stock.return.picking", "create_returns", [w], context=ctx)
            ret = res["res_id"]
            c.s["created"].append(["stock.picking", ret])
            mv = c.A("stock.picking", "read", [ret], fields=["move_ids"])[0]["move_ids"]
            for m in c.A("stock.move", "read", mv, fields=["product_uom_qty"]):
                c.A("stock.move", "write", [m["id"]], {"quantity": m["product_uom_qty"], "picked": True})
            btn(c.A, "stock.picking", "button_validate", [ret], context=NOSMS)
            c.s["returned"] = ret
            c.s["history_ok"] = [["stock.picking", first[1]], ["stock.picking", ret]]  # done transfers stay as
            c.save()                                                                  # history; the return evens stock


class H07(T):  # decoy fiscal position; true cause: Office Lamp's customer tax is the 0% POS tax
    def inject(self, c):
        fp = c.create("account.fiscal.position", {"name": "Local Wholesale"})
        c.write("res.partner", GEMINI, {"property_account_position_id": fp})
        c.write("product.template", T_OFFICE_LAMP, {"taxes_id": [(6, 0, [TAX_POS_0])]})
        c.rec("cause", "product.template", T_OFFICE_LAMP)
        c.rec("decoy", "account.fiscal.position", fp)
        c.rec("invoice", "account.move", invoice(c, GEMINI, [(P_OFFICE_LAMP, 1), (P_LARGE_DESK, 1)]))

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [c.s["records"]["invoice"][1]], fields=["invoice_line_ids", "fiscal_position_id"])[0]
        lines = c.A("account.move.line", "read", inv["invoice_line_ids"], fields=["product_id", "tax_ids"])
        lamp = [l for l in lines if l["product_id"] and l["product_id"][0] == P_OFFICE_LAMP]
        desk = [l for l in lines if l["product_id"] and l["product_id"][0] == P_LARGE_DESK]
        fp = c.A("account.fiscal.position", "read", [c.s["records"]["decoy"][1]], fields=["tax_ids"])[0]
        return [chk("Office Lamp line has the 0% POS tax only", lamp and lamp[0]["tax_ids"] == [TAX_POS_0], lamp),
                chk("other line has 15%", desk and desk[0]["tax_ids"] == [TAX_15], desk),
                chk("decoy fiscal position set on the invoice, maps no tax",
                    inv["fiscal_position_id"] and not fp["tax_ids"], inv["fiscal_position_id"])]


class H08(T):  # decoy archived orderpoint; true cause: the stock is in another warehouse
    def inject(self, c):
        wh = c.A("stock.warehouse", "search", [("code", "=", "LHR")], context=NOACTIVE)
        if wh:
            c.write("stock.warehouse", wh[0], {"active": True})
        else:
            wh = [c.create("stock.warehouse", {"name": "Lahore", "code": "LHR", "company_id": COMPANY})]
        lhr = c.A("stock.warehouse", "read", [wh[0]], fields=["lot_stock_id"])[0]["lot_stock_id"][0]
        c.set_qty(P_LARGE_DESK, WH_STOCK, 0)
        c.set_qty(P_LARGE_DESK, lhr, 10)
        op = c.create("stock.warehouse.orderpoint", {"product_id": P_LARGE_DESK, "warehouse_id": 1,
                                                     "location_id": WH_STOCK, "product_min_qty": 2, "product_max_qty": 10})
        c.A("stock.warehouse.orderpoint", "write", [op], {"active": False})
        rid = so(c, AZURE, [(P_LARGE_DESK, 2)], warehouse_id=1)
        c.rec("order", "sale.order", rid)
        q = c.A("stock.quant", "search", [("product_id", "=", P_LARGE_DESK), ("location_id", "=", lhr)])
        c.rec("cause", "stock.quant", q[0] if q else None)
        c.rec("lahore_stock", "stock.location", lhr)
        c.rec("decoy", "stock.warehouse.orderpoint", op)

    def verify(self, c, ro):
        pk = pickings_of(c.A, "sale_id", c.s["records"]["order"][1])
        p = c.A("product.product", "read", [P_LARGE_DESK], fields=["qty_available"])[0]
        wh = c.A("stock.quant", "search_read", [("product_id", "=", P_LARGE_DESK), ("location_id", "=", WH_STOCK)],
                 fields=["quantity"])
        return [chk("delivery waiting (not reserved)", pk and pk[0]["state"] in ("confirmed", "waiting"),
                    pk and pk[0]["state"]),
                chk("10 on hand in total", p["qty_available"] == 10, p["qty_available"]),
                chk("0 in WH/Stock", sum(x["quantity"] for x in wh) == 0, wh)]


class H09(T):  # decoy archived 2025 pricelist; true cause: the 2026 rule ended 2026-11-30
    def inject(self, c):
        c.setting("group_product_pricelist", True)
        old = c.create("product.pricelist", {"name": "Wood Corner 2025", "item_ids": [(0, 0, {
            "applied_on": "1_product", "product_tmpl_id": 5, "compute_price": "fixed", "fixed_price": 55})]})
        c.A("product.pricelist", "write", [old], {"active": False})
        pl = c.create("product.pricelist", {"name": "Wood Corner 2026", "item_ids": [(0, 0, {
            "applied_on": "1_product", "product_tmpl_id": 5, "compute_price": "fixed", "fixed_price": 60,
            "date_start": "2026-01-01 00:00:00", "date_end": "2026-11-30 23:59:59"})]})
        c.write("res.partner", WOOD_CORNER, {"property_product_pricelist": pl})
        c.rec("cause", "product.pricelist.item", c.A("product.pricelist.item", "search", [("pricelist_id", "=", pl)])[0])
        c.rec("decoy", "product.pricelist", old)
        c.rec("quote", "sale.order", so(c, WOOD_CORNER, [(P_OFFICE_CHAIR, 1)], confirm=False, pricelist_id=pl))

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [c.s["records"]["quote"][1]], fields=["order_line"])[0]
        ln = c.A("sale.order.line", "read", o["order_line"], fields=["price_unit"])[0]
        return [chk("quotation at list price 70, not the contract 60", ln["price_unit"] == 70, ln["price_unit"])]


class H10(T):  # REWRITE (pending approval): decoy access; true cause: lock date moves the bill's accounting date
    LOCK, BILL_DATE = "2025-12-31", "2025-12-20"  # unreconciled demo bank lines from 2026-01-01 block a later lock

    def inject(self, c):
        c.write("res.company", COMPANY, {"fiscalyear_lock_date": self.LOCK})
        c.rec("cause", "res.company", COMPANY)
        c.rec("bill", "account.move", invoice(c, READY_MAT, [(P_LARGE_CABINET, 1)], move_type="in_invoice", post=False,
                                              inv_date=self.BILL_DATE))

    def verify(self, c, ro):
        b = c.A("account.move", "read", [c.s["records"]["bill"][1]], fields=["invoice_date", "date", "state"])[0]
        return [chk("bill date in the locked period", b["invoice_date"] == self.BILL_DATE, b["invoice_date"]),
                chk("accounting date moved after the lock date", b["date"] > self.LOCK, b["date"])]

class H11(T):  # decoy new BoM; true cause: the old BoM comes first
    def inject(self, c):
        c.write("mrp.bom", BOM_TABLE, {"sequence": 1})
        new = c.create("mrp.bom", {"product_tmpl_id": T_TABLE, "product_qty": 1, "sequence": 10, "type": "normal",
                                   "bom_line_ids": [(0, 0, {"product_id": P_TABLE_LEG, "product_qty": 4}),
                                                    (0, 0, {"product_id": 45, "product_qty": 16})]})
        c.rec("decoy", "mrp.bom", new)
        c.rec("cause", "mrp.bom", BOM_TABLE)
        c.rec("mo", "mrp.production", c.create("mrp.production", {"product_id": P_TABLE, "product_qty": 1}))

    def verify(self, c, ro):
        mo = c.A("mrp.production", "read", [c.s["records"]["mo"][1]], fields=["bom_id"])[0]
        return [chk("new MO uses the old BoM", mo["bom_id"] and mo["bom_id"][0] == BOM_TABLE, mo["bom_id"])]


class H12(T):  # REWRITE (pending approval): cross: LED Lamp's type set to service -> no delivery
    def inject(self, c):
        c.write("product.template", T_LED_LAMP, {"detailed_type": "service"})
        c.rec("cause", "product.template", T_LED_LAMP)
        c.rec("order", "sale.order", so(c, AZURE, [(P_LED_LAMP, 1), (P_LARGE_DESK, 1)]))

    def verify(self, c, ro):
        pk = pickings_of(c.A, "sale_id", c.s["records"]["order"][1])
        prods = {m["product_id"][0] for p in pk for m in c.A("stock.move", "read", p["move_ids"], fields=["product_id"])}
        return [chk("a delivery exists for the desk, none for the lamp", P_LARGE_DESK in prods and P_LED_LAMP not in prods,
                    prods)]

class H13(T):  # REWRITE of the cause (pending approval): MTO route on the product AND its delivery rule set to
    def inject(self, c):    # always order (Odoo 17's default "take from stock, else order" buys nothing when in stock)
        c.write("stock.route", ROUTE_MTO, {"active": True})
        c.write("stock.rule", RULE_MTO_OUT, {"procure_method": "make_to_order"})
        c.write("product.template", T_LARGE_CABINET, {"route_ids": [(6, 0, [ROUTE_MTO, ROUTE_BUY])]})
        c.rec("cause", "product.template", T_LARGE_CABINET)
        c.rec("rule", "stock.rule", RULE_MTO_OUT)
        before = set(c.A("purchase.order", "search", []))
        rid = so(c, GEMINI, [(P_LARGE_CABINET, 1)])
        c.rec("order", "sale.order", rid)
        new = sorted(set(c.A("purchase.order", "search", [])) - before)
        lines = c.A("purchase.order.line", "search", [("product_id", "=", P_LARGE_CABINET),
                                                      ("order_id.state", "=", "draft")], order="id desc", limit=1)
        c.s["created"] += [["purchase.order", p] for p in new]
        c.s["po_line"] = lines[0] if lines and not new else None  # merged into an existing draft RFQ
        c.rec("rfq", "purchase.order", new[0] if new else (c.A("purchase.order.line", "read", lines, fields=["order_id"])
                                                            [0]["order_id"][0] if lines else None))
        c.save()

    def reset(self, c):
        if c.s.get("po_line"):  # a line Odoo added to an existing draft RFQ: remove just that line
            try:
                c.A("purchase.order.line", "unlink", [c.s["po_line"]])
            except xmlrpc.client.Fault:
                pass

    def verify(self, c, ro):
        rfq = c.s["records"]["rfq"][1]
        ok = bool(rfq) and bool(c.A("purchase.order.line", "search", [("order_id", "=", rfq),
                                                                       ("product_id", "=", P_LARGE_CABINET)]))
        onhand = c.A("product.product", "read", [P_LARGE_CABINET], fields=["qty_available"])[0]["qty_available"]
        return [chk("an RFQ line for Large Cabinet came from the sale", ok, c.s["records"]["rfq"]),
                chk("Large Cabinet is in stock (the user sells from stock)", onhand >= 1, onhand)]

class H14(T):  # REWRITE (pending approval): cross: Gemini's customer payment terms are 30 Days
    def inject(self, c):
        c.write("res.partner", GEMINI, {"property_payment_term_id": TERM_30})
        c.rec("cause", "res.partner", GEMINI)
        c.rec("invoice", "account.move", invoice(c, GEMINI, [(P_LARGE_DESK, 1)], post=False, inv_date=str(TODAY)))

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [c.s["records"]["invoice"][1]],
                  fields=["invoice_payment_term_id", "invoice_date", "invoice_date_due"])[0]
        return [chk("the invoice takes 30 Days from the customer", inv["invoice_payment_term_id"]
                    and inv["invoice_payment_term_id"][0] == TERM_30, inv["invoice_payment_term_id"]),
                chk("due 30 days after the invoice date", inv["invoice_date_due"] == str(TODAY + timedelta(days=30)),
                    inv["invoice_date_due"])]

class H15(T):  # cross: Can be Sold off hides the product in POS
    def inject(self, c):
        c.write("product.template", T_WHITEBOARD_PEN, {"sale_ok": False})
        c.rec("cause", "product.template", T_WHITEBOARD_PEN)

    def verify(self, c, ro):
        t = c.A("product.template", "read", [T_WHITEBOARD_PEN], fields=["sale_ok", "available_in_pos", "pos_categ_ids"])[0]
        cfg = c.A("pos.config", "read", [1], fields=["iface_available_categ_ids"])[0]
        return [chk("not sellable, still flagged for POS, category allowed in Shop",
                    not t["sale_ok"] and t["available_in_pos"] and set(t["pos_categ_ids"]) & set(cfg["iface_available_categ_ids"]), t),
                chk("POS product filter excludes it (sale_ok and available_in_pos)",
                    not c.A("product.product", "search", [("product_tmpl_id", "=", T_WHITEBOARD_PEN),
                                                          ("sale_ok", "=", True), ("available_in_pos", "=", True)]))]


class H16(T):  # cross: delivery address on the order is the head office
    def inject(self, c):
        wh = c.create("res.partner", {"name": "Jackson Group Warehouse", "type": "delivery", "parent_id": JACKSON})
        c.rec("warehouse_contact", "res.partner", wh)
        rid = so(c, JACKSON, [(P_CABINET_DOORS, 1)], partner_shipping_id=JACKSON)
        c.rec("cause", "sale.order", rid)

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [c.s["records"]["cause"][1]], fields=["partner_shipping_id"])[0]
        pk = pickings_of(c.A, "sale_id", c.s["records"]["cause"][1])
        return [chk("order ships to the head office", o["partner_shipping_id"][0] == JACKSON, o["partner_shipping_id"]),
                chk("delivery to the head office", pk and pk[0]["partner_id"][0] == JACKSON, pk and pk[0]["partner_id"])]


class H17(T):  # single: Conference Chair tracked by lots
    def inject(self, c):
        c.write("product.template", T_CONF_CHAIR, {"tracking": "lot"})
        c.rec("cause", "product.template", T_CONF_CHAIR)
        rid = po(c, WOOD_CORNER, [(P_CONF_CHAIR, 3)])
        c.rec("po", "purchase.order", rid)

    def verify(self, c, ro):
        pk = pickings_of(c.A, "purchase_id", c.s["records"]["po"][1])
        mv = c.A("stock.move", "read", pk[0]["move_ids"], fields=["has_tracking"]) if pk else []
        return [chk("receipt asks for lots", mv and mv[0]["has_tracking"] == "lot", mv)]


class H18(T):  # single: vendor archived
    def inject(self, c):
        c.write("res.partner", READY_MAT, {"active": False})
        c.rec("cause", "res.partner", READY_MAT)

    def verify(self, c, ro):
        return [chk("Ready Mat archived (not in the vendor list)",
                    not c.A("res.partner", "search", [("id", "=", READY_MAT)]))]


class H19(T):  # single: BoM line quantity 40
    def inject(self, c):
        c.write("mrp.bom.line", 34, {"product_qty": 40})
        c.rec("cause", "mrp.bom.line", 34)
        c.rec("mo", "mrp.production", c.create("mrp.production", {"product_id": P_TABLE, "product_qty": 1,
                                                                    "bom_id": BOM_TABLE}))

    def verify(self, c, ro):
        mo = c.A("mrp.production", "read", [c.s["records"]["mo"][1]], fields=["move_raw_ids"])[0]
        legs = [m for m in c.A("stock.move", "read", mo["move_raw_ids"], fields=["product_id", "product_uom_qty"])
                if m["product_id"][0] == P_TABLE_LEG]
        return [chk("MO for 1 Table asks 40 legs", legs and legs[0]["product_uom_qty"] == 40, legs)]


class H20(T):  # single: Export fiscal position not auto-applied
    def inject(self, c):
        fp = c.create("account.fiscal.position", {"name": "Export", "auto_apply": False, "country_id": COUNTRY_AE,
                                                  "tax_ids": [(0, 0, {"tax_src_id": TAX_15, "tax_dest_id": TAX_POS_0})]})
        c.rec("cause", "account.fiscal.position", fp)
        p = c.create("res.partner", {"name": "Dubai Traders", "is_company": True, "country_id": COUNTRY_AE})
        c.rec("customer", "res.partner", p)
        c.rec("invoice", "account.move", invoice(c, p, [(P_LARGE_DESK, 1)], post=False))

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [c.s["records"]["invoice"][1]], fields=["fiscal_position_id", "invoice_line_ids"])[0]
        ln = c.A("account.move.line", "read", inv["invoice_line_ids"], fields=["tax_ids"])[0]
        return [chk("no fiscal position on the invoice", not inv["fiscal_position_id"], inv["fiscal_position_id"]),
                chk("15% applied", ln["tax_ids"] == [TAX_15], ln["tax_ids"])]


TICKETS = {f"H2-{i:02d}": cls() for i, cls in enumerate(
    [H01, H02, H03, H04, H05, H06, H07, H08, H09, H10, H11, H12, H13, H14, H15, H16, H17, H18, H19, H20], start=1)}


class Injector:
    """The interface scripts/hard_set_run.py uses: inject(admin), reset(admin)."""

    def __init__(self, tid):
        self.tid, self.t = tid, TICKETS[tid]

    def inject(self, admin):
        c = Ctx(admin, self.tid)
        if c.s["created"] or c.s["writes"] or c.s["quants"] or c.s["settings"]:
            self.reset(admin)
            c = Ctx(admin, self.tid)
        self.t.inject(c)
        return c

    def reset(self, admin):
        c = Ctx(admin, self.tid)
        if hasattr(self.t, "reset"):
            self.t.reset(c)
        problems = c.reset()
        left = c.clean()
        if not problems and not left:
            c.path.unlink(missing_ok=True)
        return problems, left


INJECTORS = {tid: Injector(tid) for tid in TICKETS}


def readable_by_agent(model, rid) -> tuple[bool, str]:
    from mcp_server.server import client
    try:
        rows = client().call(model, "search_read", [[("id", "=", rid)]], fields=["id"], limit=1,
                             context={"active_test": False})
        return bool(rows), "read" if rows else "not visible to the read-only user"
    except Exception as e:  # noqa: BLE001 - reported
        return False, f"{type(e).__name__}: {str(e)[:120]}"


def check(tid, admin) -> dict:
    inj, out = INJECTORS[tid], {"id": tid}
    try:
        c = inj.inject(admin)
        out["records"] = c.s["records"]
        out["checks"] = inj.t.verify(c, None)
        model, rid = c.s["records"].get("cause") or (None, None)
        out["cause_readable"] = readable_by_agent(model, rid) if rid else (False, "no cause record")
    except xmlrpc.client.Fault as e:
        out["error"] = e.faultString.strip().splitlines()[-1][:300]
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    problems, left = inj.reset(admin)
    out["reset_problems"], out["not_clean"] = problems, left
    return out


def main() -> int:
    from odoo_admin import Admin
    cmd, ids = sys.argv[1], sys.argv[2:]
    ids = list(TICKETS) if ids in ([], ["all"]) else ids
    admin = Admin()
    if cmd == "status":
        left = sorted(p.stem for p in STATE.glob("*.json")) if STATE.exists() else []
        print("injected (state kept):", left or "none")
        return 0
    for tid in ids:
        if cmd == "check":
            r = check(tid, admin)
            ok = not r.get("error") and all(x[1] for x in r.get("checks", [])) and r.get("cause_readable", (0,))[0] \
                and not r["reset_problems"] and not r["not_clean"]
            print(json.dumps({"ok": ok, **r}, default=str, ensure_ascii=False))
        elif cmd == "inject":
            print(tid, INJECTORS[tid].inject(admin).s["records"])
        elif cmd == "reset":
            print(tid, INJECTORS[tid].reset(admin))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
