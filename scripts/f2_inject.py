"""Draft set F2 (docs/F2_SPEC.md): one injector per scenario (admin credentials; scripts/ only).

    python scripts/f2_inject.py inject f2:D01 | reset f2:D01 | status

Two kinds of scenario, each keyed the way data/f2_draft.yaml names it:
- "f2:<id>": a NEW class below. Every write goes through F2Ctx (the Ctx of scripts/hard_set_inject.py, imported, not
  changed), which remembers what it created and the old value of every field it changed, so reset undoes exactly
  that, also from another process. State files: $F2_STATE_DIR, else eval/results/f2/inject_state (fixed repo path, like H2's).
- "inject_faults:<key>": an existing scenario of scripts/inject_faults.py (imported, not changed), used as is.
A healthy class breaks nothing: it only creates the normal situation (documents, quantities) the ticket describes.
Dates: no class uses a fixed date. HN02 (expired quotation), D05 (lead time) and D08 (validity) compute their dates
from today inside inject()/verify(). All partners, products and documents are Odoo demo data (fictional).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import hard_set_inject as H  # noqa: E402  (Ctx, document helpers, demo ids; read-only reuse)
from hard_set_inject import NOACTIVE, T, btn, chk, invoice, pickings_of, po, so  # noqa: E402

STATE = Path(os.environ.get("F2_STATE_DIR") or ROOT / "eval" / "results" / "f2" / "inject_state")  # in the repo, like H2

# demo records (read on local Odoo 2026-12-21)
WOOD_CORNER, ACME, GEMINI, READY_MAT, JACKSON, AZURE, LUMBER = 9, 10, 11, 12, 13, 14, 15
COMPANY, WH, WH_STOCK = 1, 1, 8
P_OFFICE_CHAIR, P_LARGE_CABINET, P_STORAGE_BOX, P_LARGE_DESK, P_PEDAL_BIN = 5, 17, 18, 19, 20
P_CABINET_DOORS, P_DRAWER, P_CABLE_BOX, P_PLY_LAYER, P_WOOD_PANEL = 21, 32, 40, 46, 49
P_DRAWER_BLACK, P_DRAWER_CASE = 52, 53
T_SOFTWARE, T_LARGE_CABINET = 7, 11
CATEG_OFFICE_FURNITURE, ACC_PRODUCT_SALES, ACC_OTHER_INCOME = 8, 24, 28
PT_DELIVERY, BOM_WOOD_PANEL, BOM_DRAWER = 2, 5, 7
SI_WOOD_CORNER_DESK = 6
J_SALES, TERM_IMMEDIATE, MARC = 1, 1, 6


class F2Ctx(H.Ctx):
    """hard_set_inject.Ctx with its state file in STATE."""

    def __init__(self, admin, tid: str):
        self.A, self.tid = admin, tid
        self.path = STATE / f"{tid.replace(':', '_')}.json"
        self.s = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else \
            {"created": [], "writes": [], "quants": [], "settings": [], "records": {}}


def _rid(c, name):
    return c.s["records"][name][1]


def _today() -> date:
    return date.today()


# ------------------------------------------------------------------ new FAULT classes

class X01(T):  # fault: the software product's invoicing policy was switched to delivered quantities
    def inject(self, c):
        c.write("product.template", T_SOFTWARE, {"invoice_policy": "delivery"})
        c.rec("cause", "product.template", T_SOFTWARE)
        c.rec("order", "sale.order", so(c, LUMBER, [(7, 1)]))

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [_rid(c, "order")], fields=["state", "invoice_status"])[0]
        t = c.A("product.template", "read", [T_SOFTWARE], fields=["invoice_policy"])[0]
        return [chk("order confirmed, nothing to invoice", o["state"] == "sale" and o["invoice_status"] == "no", o),
                chk("policy = delivered quantities", t["invoice_policy"] == "delivery", t)]


class X02(T):  # fault (cross-module): Drawer Black's new reordering rule was saved with a manual trigger
    def inject(self, c):
        op = c.create("stock.warehouse.orderpoint", {"product_id": P_DRAWER_BLACK, "warehouse_id": WH,
                                                     "location_id": WH_STOCK, "product_min_qty": 50,
                                                     "product_max_qty": 80, "trigger": "manual"})
        c.rec("cause", "stock.warehouse.orderpoint", op)

    def verify(self, c, ro):
        op = c.A("stock.warehouse.orderpoint", "read", [_rid(c, "cause")],
                 fields=["trigger", "product_min_qty", "qty_forecast", "qty_to_order"])[0]
        return [chk("rule trigger manual", op["trigger"] == "manual", op),
                chk("forecast below the minimum (50)", op["qty_forecast"] < op["product_min_qty"], op),
                chk("quantity to order > 0", op["qty_to_order"] > 0, op["qty_to_order"])]


class X03(T):  # fault: the company's e-mail address has a typo (printed on every document)
    def inject(self, c):
        old = c.A("res.company", "read", [COMPANY], fields=["email"])[0]["email"] or "info@yourcompany.com"
        bad = old.replace("company", "compnay") if "company" in old else "info@yourcompnay.com"
        c.write("res.company", COMPANY, {"email": bad})
        c.s["bad_email"] = bad
        c.save()
        c.rec("cause", "res.company", COMPANY)

    def verify(self, c, ro):
        e = c.A("res.company", "read", [COMPANY], fields=["email"])[0]["email"]
        return [chk("company e-mail has the typo", e == c.s["bad_email"] and "compnay" in e, e)]


class X04(T):  # fault (cross-module): Delivery Orders set to never create a backorder; the rest of a partial delivery is dropped
    def inject(self, c):
        c.write("stock.picking.type", PT_DELIVERY, {"create_backorder": "never"})
        c.rec("cause", "stock.picking.type", PT_DELIVERY)
        rid = so(c, READY_MAT, [(P_CABINET_DOORS, 5)])
        c.rec("order", "sale.order", rid)
        pk = pickings_of(c.A, "sale_id", rid)[0]
        c.s["created"].append(["stock.picking", pk["id"]])
        c.call("stock.picking", "action_assign", pk["id"])
        mv = c.A("stock.move", "read", pk["move_ids"], fields=["id"])[0]
        c.A("stock.move", "write", [mv["id"]], {"quantity": 3, "picked": True})
        btn(c.A, "stock.picking", "button_validate", [pk["id"]], context=H.NOSMS)
        c.rec("first", "stock.picking", pk["id"])
        c.save()

    def reset(self, c):  # return the 3 shipped (done transfers stay as history), then the generic reset
        first = c.s["records"].get("first")
        if first and not c.s.get("returned") and \
                c.A("stock.picking", "read", [first[1]], fields=["state"])[0]["state"] == "done":
            ctx = {"active_id": first[1], "active_ids": [first[1]], "active_model": "stock.picking"}
            w = c.A("stock.return.picking", "create", {"picking_id": first[1]}, context=ctx)
            ret = c.A("stock.return.picking", "create_returns", [w], context=ctx)["res_id"]
            c.s["created"].append(["stock.picking", ret])
            for m in c.A("stock.move", "search_read", [("picking_id", "=", ret)], fields=["product_uom_qty"]):
                c.A("stock.move", "write", [m["id"]], {"quantity": m["product_uom_qty"], "picked": True})
            btn(c.A, "stock.picking", "button_validate", [ret], context=H.NOSMS)
            c.s["returned"] = ret
            c.s["history_ok"] = [["stock.picking", first[1]], ["stock.picking", ret]]
            c.save()

    def verify(self, c, ro):
        pks = pickings_of(c.A, "sale_id", _rid(c, "order"))
        ln = c.A("sale.order.line", "search_read", [("order_id", "=", _rid(c, "order"))],
                 fields=["product_uom_qty", "qty_delivered"])[0]
        pt = c.A("stock.picking.type", "read", [PT_DELIVERY], fields=["create_backorder"])[0]
        return [chk("create backorder = never", pt["create_backorder"] == "never", pt),
                chk("3 of 5 delivered, no open delivery for the other 2", ln["qty_delivered"] == 3
                    and not [p for p in pks if p["state"] not in ("done", "cancel")], (ln, pks))]


class X05(T):  # fault: Marc Demo's own e-mail address is empty, so he cannot send any e-mail
    def inject(self, c):
        c.write("res.users", MARC, {"email": False})
        c.rec("cause", "res.users", MARC)

    def verify(self, c, ro):
        u = c.A("res.users", "read", [MARC], fields=["email"])[0]
        return [chk("Marc has no e-mail", not u["email"], u)]


# ------------------------------------------------------------------ new HEALTHY classes (no fault)

class HN01(T):  # healthy: a posted invoice is locked; it is corrected by reset to draft or a credit note
    def inject(self, c):
        c.rec("cause", "account.move", invoice(c, JACKSON, [(P_LARGE_DESK, 3)]))

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [_rid(c, "cause")], fields=["state", "payment_state"])[0]
        return [chk("invoice posted, not paid", inv["state"] == "posted" and inv["payment_state"] == "not_paid", inv)]


class HN02(T):  # healthy: quotation older than its 30-day validity shows as expired
    def inject(self, c):
        q = so(c, GEMINI, [(P_CABINET_DOORS, 4)], confirm=False)
        sent = datetime.now() - timedelta(days=35)
        c.A("sale.order", "write", [q], {"date_order": sent.strftime("%Y-%m-%d %H:%M:%S"),
                                         "validity_date": str((sent + timedelta(days=30)).date())})
        c.rec("cause", "sale.order", q)

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [_rid(c, "cause")], fields=["state", "validity_date", "is_expired"])[0]
        return [chk("draft quotation, validity date passed", o["state"] == "draft" and o["is_expired"]
                    and o["validity_date"] < str(_today()), o)]


class HN03(T):  # healthy: the RFQ was sent but never confirmed, so no receipt exists yet
    def inject(self, c):
        rfq = po(c, WOOD_CORNER, [(P_STORAGE_BOX, 10)], confirm=False)
        c.A("purchase.order", "write", [rfq], {"state": "sent"})
        c.rec("cause", "purchase.order", rfq)

    def verify(self, c, ro):
        o = c.A("purchase.order", "read", [_rid(c, "cause")], fields=["state", "picking_ids"])[0]
        return [chk("RFQ sent, not confirmed, no receipt", o["state"] == "sent" and not o["picking_ids"], o)]


class HN04(T):  # healthy: stock below the minimum, but an incoming PO already lifts the forecast above it
    def inject(self, c):
        op = c.create("stock.warehouse.orderpoint", {"product_id": P_STORAGE_BOX, "warehouse_id": WH,
                                                     "location_id": WH_STOCK, "product_min_qty": 15,
                                                     "product_max_qty": 30})
        c.set_qty(P_STORAGE_BOX, WH_STOCK, 10)
        rid = po(c, WOOD_CORNER, [(P_STORAGE_BOX, 8)])
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for pk in pickings_of(c.A, "purchase_id", rid):  # arrives today, inside the rule's horizon
            c.A("stock.picking", "write", [pk["id"]], {"scheduled_date": now})
        c.rec("incoming", "purchase.order", rid)
        c.rec("cause", "stock.warehouse.orderpoint", op)

    def verify(self, c, ro):
        op = c.A("stock.warehouse.orderpoint", "read", [_rid(c, "cause")], fields=["qty_to_order"])[0]
        p = c.A("product.product", "read", [P_STORAGE_BOX], fields=["qty_available", "virtual_available"])[0]
        return [chk("on hand below 15, forecast 18 >= 15", p["qty_available"] < 15 and p["virtual_available"] >= 15, p),
                chk("nothing to order", op["qty_to_order"] == 0, op)]


class HN05(T):  # healthy: standard costing; a cheaper PO does not change the product cost
    def inject(self, c):
        rid = po(c, READY_MAT, [(P_LARGE_CABINET, 3)], confirm=False)
        line = c.A("purchase.order", "read", [rid], fields=["order_line"])[0]["order_line"][0]
        c.A("purchase.order.line", "write", [line], {"price_unit": 650.0})
        c.call("purchase.order", "button_confirm", rid)
        c.rec("order", "purchase.order", rid)
        c.rec("cause", "product.category", CATEG_OFFICE_FURNITURE)

    def verify(self, c, ro):
        p = c.A("product.product", "read", [P_LARGE_CABINET], fields=["standard_price"])[0]
        cat = c.A("product.category", "read", [CATEG_OFFICE_FURNITURE], fields=["property_cost_method"])[0]
        ln = c.A("purchase.order.line", "search_read", [("order_id", "=", _rid(c, "order"))], fields=["price_unit"])
        return [chk("cost method standard", cat["property_cost_method"] == "standard", cat),
                chk("PO at 650, cost still 800", ln and ln[0]["price_unit"] == 650 and p["standard_price"] == 800,
                    (ln, p))]


class HN06(T):  # healthy: a confirmed MO reserves components; stock falls only when the MO is done
    def inject(self, c):
        mo = c.create("mrp.production", {"product_id": P_DRAWER, "product_qty": 2, "bom_id": BOM_DRAWER})
        c.call("mrp.production", "action_confirm", mo)
        c.rec("cause", "mrp.production", mo)

    def verify(self, c, ro):
        mo = c.A("mrp.production", "read", [_rid(c, "cause")], fields=["state"])[0]
        q = c.A("product.product", "read", [P_DRAWER_BLACK, P_DRAWER_CASE], fields=["qty_available"])
        return [chk("MO confirmed, not done", mo["state"] in ("confirmed", "progress"), mo),
                chk("component stock unchanged (45 each)", all(x["qty_available"] == 45 for x in q), q)]


class HN07(T):  # healthy: a full credit note was issued and matched, so the invoice shows "Reversed"
    def inject(self, c):
        inv = invoice(c, LUMBER, [(P_CABINET_DOORS, 2)])
        c.rec("cause", "account.move", inv)
        ctx = {"active_model": "account.move", "active_ids": [inv]}
        wiz = c.A("account.move.reversal", "create", {"journal_id": J_SALES, "date": str(_today()),
                                                      "reason": "Goods returned (demo data)"}, context=ctx)
        res = btn(c.A, "account.move.reversal", "refund_moves", [wiz], context=ctx)
        credit = res["res_id"] if isinstance(res, dict) and res.get("res_id") else \
            c.A("account.move", "search", [("reversed_entry_id", "=", inv)], order="id desc", limit=1)[0]
        c.s["created"].append(["account.move", credit])
        c.save()
        if c.A("account.move", "read", [credit], fields=["state"])[0]["state"] == "draft":
            c.call("account.move", "action_post", credit)
        line = c.A("account.move.line", "search", [("move_id", "=", credit),
                                                   ("account_id.account_type", "=", "asset_receivable")])[0]
        if c.A("account.move", "read", [inv], fields=["payment_state"])[0]["payment_state"] == "not_paid":
            btn(c.A, "account.move", "js_assign_outstanding_line", [inv], line)
        c.rec("credit_note", "account.move", credit)

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [_rid(c, "cause")], fields=["payment_state"])[0]
        cn = c.A("account.move", "read", [_rid(c, "credit_note")], fields=["move_type", "state", "reversed_entry_id"])[0]
        return [chk("invoice Reversed", inv["payment_state"] == "reversed", inv),
                chk("posted credit note of the invoice", cn["move_type"] == "out_refund" and cn["state"] == "posted"
                    and cn["reversed_entry_id"] and cn["reversed_entry_id"][0] == _rid(c, "cause"), cn)]


class HN08(T):  # healthy: the same vendor bill number is entered a second time; Odoo warns about the duplicate
    REF = "RM-4471"

    def inject(self, c):
        first = invoice(c, READY_MAT, [(P_STORAGE_BOX, 10)], move_type="in_invoice", ref=self.REF)
        c.rec("first", "account.move", first)
        c.rec("cause", "account.move", invoice(c, READY_MAT, [(P_STORAGE_BOX, 10)], move_type="in_invoice",
                                               post=False, ref=self.REF))

    def verify(self, c, ro):
        b = c.A("account.move", "read", [_rid(c, "cause")], fields=["state", "ref", "duplicated_ref_ids"])[0]
        return [chk("second bill in draft, flagged as duplicate of the first", b["state"] == "draft"
                    and _rid(c, "first") in b["duplicated_ref_ids"], b)]


class HN09(T):  # healthy: confirming a sale does not create the invoice; it is created with Create Invoice
    def inject(self, c):
        c.rec("cause", "sale.order", so(c, JACKSON, [(P_CABLE_BOX, 2)]))

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [_rid(c, "cause")], fields=["state", "invoice_status", "invoice_ids"])[0]
        return [chk("confirmed, to invoice, no invoice yet", o["state"] == "sale"
                    and o["invoice_status"] == "to invoice" and not o["invoice_ids"], o)]


class HN10(T):  # healthy: a counted quantity was entered but never applied, so on hand is unchanged
    def _quant(self, c):
        return c.A("stock.quant", "search", [("product_id", "=", P_CABINET_DOORS), ("location_id", "=", WH_STOCK)],
                   limit=1)[0]

    def inject(self, c):
        q = self._quant(c)
        c.write("stock.quant", q, {"inventory_quantity": 40.0, "inventory_quantity_set": True})
        c.rec("cause", "stock.quant", q)

    def reset(self, c):
        if c.s["records"].get("cause"):
            btn(c.A, "stock.quant", "action_clear_inventory_quantity", [_rid(c, "cause")])

    def verify(self, c, ro):
        q = c.A("stock.quant", "read", [_rid(c, "cause")], fields=["quantity", "inventory_quantity",
                                                                      "inventory_quantity_set"])[0]
        return [chk("counted 40 set, not applied (on hand 33)", q["inventory_quantity"] == 40
                    and q["inventory_quantity_set"] and q["quantity"] == 33, q)]


# ------------------------------------------------------------------ new DECOY classes (clue + true cause)

class D01(T):  # decoy: a new 0% tax; true cause: Office Furniture's income account is 450000 Other Income
    def inject(self, c):
        c.rec("decoy", "account.tax", c.create("account.tax", {"name": "Export 0% (new)", "amount": 0.0,
                                                               "type_tax_use": "sale"}))
        c.write("product.category", CATEG_OFFICE_FURNITURE, {"property_account_income_categ_id": ACC_OTHER_INCOME})
        c.rec("cause", "product.category", CATEG_OFFICE_FURNITURE)
        c.rec("invoice", "account.move", invoice(c, JACKSON, [(P_LARGE_DESK, 1)]))

    def verify(self, c, ro):
        inv = c.A("account.move", "read", [_rid(c, "invoice")], fields=["invoice_line_ids"])[0]
        acc = [l["account_id"][0] for l in c.A("account.move.line", "read", inv["invoice_line_ids"],
                                               fields=["account_id"])]
        return [chk("desk revenue booked on 450000 Other Income", acc == [ACC_OTHER_INCOME], acc)]


class D02(T):  # decoy: vendor payment terms changed; true cause: a blocking purchase warning on Ready Mat
    def inject(self, c):
        c.setting("group_warning_purchase", True)
        c.write("res.partner", READY_MAT, {"purchase_warn": "block",
                                           "purchase_warn_msg": "Do not order: account on hold (old dispute)"})
        c.write("res.partner", READY_MAT, {"property_supplier_payment_term_id": TERM_IMMEDIATE})
        c.rec("cause", "res.partner", READY_MAT)

    def verify(self, c, ro):
        p = c.A("res.partner", "read", [READY_MAT], fields=["purchase_warn", "property_supplier_payment_term_id"])[0]
        return [chk("blocking purchase warning", p["purchase_warn"] == "block", p),
                chk("decoy: supplier terms Immediate", p["property_supplier_payment_term_id"][0] == TERM_IMMEDIATE, p)]


class D03(T):  # decoy: another customer's order took stock; true cause: deliveries reserve manually
    def inject(self, c):
        c.rec("decoy", "sale.order", so(c, GEMINI, [(P_DRAWER, 3)]))
        c.write("stock.picking.type", PT_DELIVERY, {"reservation_method": "manual"})
        c.rec("cause", "stock.picking.type", PT_DELIVERY)
        c.rec("order", "sale.order", so(c, AZURE, [(P_DRAWER, 5)]))

    def verify(self, c, ro):
        mine = pickings_of(c.A, "sale_id", _rid(c, "order"))
        other = pickings_of(c.A, "sale_id", _rid(c, "decoy"))
        p = c.A("product.product", "read", [P_DRAWER], fields=["qty_available"])[0]
        return [chk("new delivery waiting (not reserved)", mine and mine[0]["state"] == "confirmed", mine),
                chk("decoy delivery reserved", other and other[0]["state"] == "assigned", other),
                chk("plenty on hand", p["qty_available"] >= 8, p)]


class D04(T):  # decoy: low Ply Layer stock; true cause: Wood Panel BoM consumption set to strict
    def inject(self, c):
        c.write("mrp.bom", BOM_WOOD_PANEL, {"consumption": "strict"})
        c.rec("cause", "mrp.bom", BOM_WOOD_PANEL)
        c.set_qty(P_PLY_LAYER, WH_STOCK, 4)
        mo = c.create("mrp.production", {"product_id": P_WOOD_PANEL, "product_qty": 1, "bom_id": BOM_WOOD_PANEL})
        c.call("mrp.production", "action_confirm", mo)
        c.rec("mo", "mrp.production", mo)
        raw = c.A("mrp.production", "read", [mo], fields=["move_raw_ids"])[0]["move_raw_ids"]
        ply = [m["id"] for m in c.A("stock.move", "read", raw, fields=["product_id"]) if m["product_id"][0] == P_PLY_LAYER]
        c.A("stock.move", "write", ply, {"quantity": 4, "picked": True})

    def verify(self, c, ro):
        bom = c.A("mrp.bom", "read", [BOM_WOOD_PANEL], fields=["consumption"])[0]
        raw = c.A("mrp.production", "read", [_rid(c, "mo")], fields=["move_raw_ids", "state"])[0]
        ply = [m for m in c.A("stock.move", "read", raw["move_raw_ids"], fields=["product_id", "product_uom_qty",
                                                                                 "quantity"])
               if m["product_id"][0] == P_PLY_LAYER]
        return [chk("BoM consumption strict", bom["consumption"] == "strict", bom),
                chk("4 Ply Layer recorded against 3 expected", ply and ply[0]["quantity"] == 4
                    and ply[0]["product_uom_qty"] == 3, ply)]


class D05(T):  # decoy: the customer's long payment terms; true cause: Large Cabinet's customer lead time is 60 days
    def inject(self, c):
        c.write("product.template", T_LARGE_CABINET, {"sale_delay": 60})
        c.rec("cause", "product.template", T_LARGE_CABINET)
        c.rec("order", "sale.order", so(c, AZURE, [(P_LARGE_CABINET, 1)]))

    def verify(self, c, ro):
        pk = pickings_of(c.A, "sale_id", _rid(c, "order"))
        sd = c.A("stock.picking", "read", [pk[0]["id"]], fields=["scheduled_date"])[0]["scheduled_date"] if pk else ""
        p = c.A("res.partner", "read", [AZURE], fields=["property_payment_term_id"])[0]
        return [chk("delivery scheduled ~60 days out", sd[:10] >= str(_today() + timedelta(days=55)), sd),
                chk("decoy: customer terms End of Following Month", p["property_payment_term_id"][0] == 6, p)]


class D06(T):  # decoy: product cost edited; true cause: Wood Corner's vendor price for Large Desk is 0
    def inject(self, c):
        c.write("product.supplierinfo", SI_WOOD_CORNER_DESK, {"price": 0.0})
        c.rec("cause", "product.supplierinfo", SI_WOOD_CORNER_DESK)
        c.write("product.product", P_LARGE_DESK, {"standard_price": 1350.0})
        c.rec("rfq", "purchase.order", po(c, WOOD_CORNER, [(P_LARGE_DESK, 5)], confirm=False))

    def verify(self, c, ro):
        ln = c.A("purchase.order.line", "search_read", [("order_id", "=", _rid(c, "rfq"))], fields=["price_unit"])
        return [chk("RFQ line price 0", ln and ln[0]["price_unit"] == 0, ln)]


class D07(T):  # decoy: main address edited; true cause: an old invoice-address contact catches the invoices
    def inject(self, c):
        child = c.create("res.partner", {"name": "Accounts (old office)", "type": "invoice", "parent_id": AZURE,
                                         "street": "12 Old Mill Road", "email": "accounts.old@azure-interior.example.com"})
        c.rec("cause", "res.partner", child)
        c.write("res.partner", AZURE, {"street": "7 New Market Square"})
        c.rec("quote", "sale.order", so(c, AZURE, [(P_OFFICE_CHAIR, 2)], confirm=False))

    def reset(self, c):  # the draft quotation refers to the contact: delete it first so the contact can go
        q = c.s["records"].get("quote")
        if q and c.A("sale.order", "search", [("id", "=", q[1])]):
            c.A("sale.order", "unlink", [q[1]])

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [_rid(c, "quote")], fields=["partner_invoice_id"])[0]
        return [chk("quotation invoices the old accounts contact", o["partner_invoice_id"][0] == _rid(c, "cause"), o)]


class D08(T):  # decoy: a 45-day quotation template; true cause: company default quotation validity 3 days
    def inject(self, c):
        c.write("res.company", COMPANY, {"quotation_validity_days": 3})
        c.rec("cause", "res.company", COMPANY)
        c.rec("quote", "sale.order", so(c, LUMBER, [(P_OFFICE_CHAIR, 6)], confirm=False))

    def verify(self, c, ro):
        o = c.A("sale.order", "read", [_rid(c, "quote")], fields=["validity_date", "sale_order_template_id"])[0]
        t = c.A("sale.order.template", "search_read", [], fields=["number_of_days"])
        return [chk("validity 3 days from today", o["validity_date"] == str(_today() + timedelta(days=3)), o),
                chk("decoy: a 45-day template exists, not on the quote", any(x["number_of_days"] == 45 for x in t)
                    and not o["sale_order_template_id"], t)]


NEW = {f"f2:{cls.__name__}": cls() for cls in
       [X01, X02, X03, X04, X05, HN01, HN02, HN03, HN04, HN05, HN06, HN07, HN08, HN09, HN10,
        D01, D02, D03, D04, D05, D06, D07, D08]}


# ------------------------------------------------------------------ reused scenarios (scripts/inject_faults.py)
# Each probe reads exactly the records the scenario touches; f2_check compares it before inject and after reset.

def _ref(a, xmlid):
    m, n = xmlid.split(".")
    return a("ir.model.data", "search_read", [("module", "=", m), ("name", "=", n)], fields=["res_id"])[0]["res_id"]


def _rd(model, dom, fields, order="id"):
    return lambda a: a(model, "search_read", dom, fields=fields, order=order, context=NOACTIVE)


PROBES = {
    "H1": _rd("product.template", [("name", "=", "Office Lamp")], ["active"]),
    "H2": lambda a: [a("account.tax", "read", [1], fields=["amount"]),
                     a("account.move", "search_read", [("partner_id", "=", GEMINI), ("state", "=", "draft")],
                       fields=["id"])],
    "7": lambda a: a("res.groups", "read", [_ref(a, "sales_team.group_sale_salesman")], fields=["users"]),
    "10": _rd("account.tax", [("id", "=", 1)], ["price_include", "amount"]),
    "16": _rd("ir.mail_server", [], ["name", "smtp_host", "sequence", "active"]),
    "17": _rd("res.partner", [("id", "=", GEMINI)], ["email"]),
    "18": _rd("stock.route", [("name", "ilike", "deliver in 1 step")], ["active", "rule_ids"]),
    "22": lambda a: [a("product.pricelist", "search_read", [], fields=["name", "active"], context=NOACTIVE),
                     a("res.partner", "read", [READY_MAT], fields=["property_product_pricelist"])],
    "25": _rd("res.users", [("login", "=", "demo")], ["company_id", "company_ids"]),
    "27": _rd("ir.cron", [("name", "=", "Send invoices automatically")], ["active", "nextcall"]),
    "28": lambda a: a("mail.template", "read", [_ref(a, "sale.email_template_edi_sale")], fields=["subject"]),
    "M2": _rd("res.company", [("id", "=", COMPANY)], ["po_double_validation", "po_double_validation_amount"]),
    "M4": _rd("mrp.bom", [("product_tmpl_id.name", "=", "Desk Combination")], ["active"]),
    "M14": _rd("stock.route", [("name", "ilike", "resupply subcontractor")], ["active"]),
    "M20": _rd("product.template", [("name", "=", "Table")], ["route_ids"]),
    "N2": _rd("account.move", [("partner_id", "=", WOOD_CORNER), ("state", "=", "draft")], ["id"]),
    "M16": _rd("stock.landed.cost", [("state", "!=", "cancel")], ["state", "picking_ids"]),
}


class Reused:
    """An existing scenario of scripts/inject_faults.py behind the same inject(admin) / reset(admin) interface."""

    def __init__(self, key):
        import inject_faults as F
        every = {**{str(k): v for k, v in F.FAULTS.items()}, **F.VARIANTS, **F.HELDOUT,
                 **{str(k): v for k, v in F.CATALOGUE.items()}, **F.HELDOUT2, **F.HELDOUT_MODULES}
        self.key, self.fault, self.probe = key, every[key], PROBES[key]

    def inject(self, admin):
        self.fault.inject(admin)

    def reset(self, admin):
        self.fault.reset(admin)
        return [], []

    def is_injected(self, admin):
        return bool(self.fault.is_injected(admin))


class Injector:
    """The interface scripts/hard_set_run.py uses (inject(admin), reset(admin)), for a NEW class."""

    def __init__(self, key):
        self.key, self.t = key, NEW[key]

    def inject(self, admin):
        c = F2Ctx(admin, self.key)
        if c.s["created"] or c.s["writes"] or c.s["quants"] or c.s["settings"]:
            self.reset(admin)
            c = F2Ctx(admin, self.key)
        self.t.inject(c)
        return c

    def reset(self, admin):
        c = F2Ctx(admin, self.key)
        if hasattr(self.t, "reset"):
            self.t.reset(c)
        problems = c.reset()
        left = c.clean()
        if not problems and not left:
            c.path.unlink(missing_ok=True)
        return problems, left

    def verify(self, admin):
        c = F2Ctx(admin, self.key)
        return self.t.verify(c, None)


def injector(scenario: str):
    """data/f2_draft.yaml `scenario:` -> injector ("f2:<class>" or "inject_faults:<key>")."""
    kind, key = scenario.split(":", 1)
    if kind == "f2":
        return Injector(scenario)
    if kind == "inject_faults":
        return Reused(key)
    raise KeyError(scenario)


def main() -> int:
    from odoo_admin import Admin
    if len(sys.argv) < 2 or sys.argv[1] not in {"inject", "reset", "status"}:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == "status":
        left = sorted(p.stem for p in STATE.glob("*.json")) if STATE.exists() else []
        print("state dir:", STATE, "| injected (state kept):", left or "none")
        return 0
    admin = Admin()
    for sc in sys.argv[2:]:
        inj = injector(sc)
        print(sc, getattr(inj, cmd)(admin) if cmd == "reset" else (inj.inject(admin) and "injected"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
