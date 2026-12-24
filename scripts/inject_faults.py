"""Inject / remove the diagnostic scenarios (see data/faults.yaml). Idempotent.

    python scripts/inject_faults.py status
    python scripts/inject_faults.py inject 1        # or: inject all
    python scripts/inject_faults.py reset 3         # or: reset all
    python scripts/inject_faults.py inject 1b       # extra variant: job runs but fails
    python scripts/inject_faults.py inject 12       # catalogue scenarios 6-30 (classifier data)
    python scripts/inject_faults.py inject H4       # second held-out set H4-H6, N3-N4 (never for tuning)
    python scripts/inject_faults.py inject M7       # module-level held-out set M1-M20 (never for tuning)

Uses the ADMIN account. Records this script creates are tracked in
ir.config_parameter (key prefix "erp_diag."), which the agent cannot read, so
nothing in the visible data names the fault.
"""
import json
import sys
import xmlrpc.client
import time as _time
from datetime import date, datetime, time, timedelta, timezone

from odoo_admin import DB, URL, Admin, odoo_shell

CRON_NAME = "Daily Sales Summary"
CRON_CODE = "model.search_count([('state', '=', 'sale')])"
# Variant 1b: references a field that does not exist -> ValueError on every run.
CRON_CODE_BROKEN = "model.search_count([('summary_date', '>=', datetime.date.today())])"
TAX_PRODUCT = "Large Meeting Table"
RULE_XMLID = "sale.sale_order_report_personal_rule"
RULE_OK = "['|',('user_id','=',user.id),('user_id','=',False)]"
RULE_BROKEN = "[('user_id','=',user.id),('user_id','=',False)]"
FILTER_NAME = "My Sales - This Month"
FMT = "%Y-%m-%d %H:%M:%S"


def _now_minus(secs: int) -> str:
    return (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=secs)).strftime(FMT)


def get_param(a: Admin, key: str):
    val = a("ir.config_parameter", "get_param", f"erp_diag.{key}")
    return json.loads(val) if val else None


def set_param(a: Admin, key: str, value) -> None:
    a("ir.config_parameter", "set_param", f"erp_diag.{key}", json.dumps(value) if value is not None else False)


def partner(a: Admin, name: str) -> int:
    return a("res.partner", "search", [("name", "=", name), ("is_company", "=", True)], limit=1)[0]


def product_variant(a: Admin, name: str) -> int:
    return a("product.product", "search", [("name", "=", name)], limit=1)[0]


class Fault1:
    """Scheduled job disabled since last Monday."""

    @staticmethod
    def cron_id(a: Admin) -> int:
        ids = a("ir.cron", "search", [("name", "=", CRON_NAME)], context={"active_test": False})
        if ids:
            return ids[0]
        return a("ir.cron", "create", {
            "name": CRON_NAME, "model_id": a.model_id("sale.order"), "state": "code",
            "code": CRON_CODE,
            "interval_number": 1, "interval_type": "days", "numbercall": -1,
            "user_id": a.uid, "nextcall": Fault1._healthy_times()[1],
        })

    @staticmethod
    def _healthy_times():
        last = datetime.combine(date.today(), time(6))
        if datetime.now(timezone.utc).replace(tzinfo=None) < last:
            last -= timedelta(days=1)
        return last.strftime(FMT), (last + timedelta(days=1)).strftime(FMT)

    def inject(self, a):
        today = date.today()
        monday = today - timedelta(days=today.weekday() or 7)  # last Monday before today
        last = datetime.combine(monday, time(6))
        a("ir.cron", "write", [self.cron_id(a)], {
            "active": False, "lastcall": last.strftime(FMT),
            "nextcall": (last + timedelta(days=1)).strftime(FMT)})

    def reset(self, a):
        last, nxt = self._healthy_times()
        a("ir.cron", "write", [self.cron_id(a)],
          {"active": True, "code": CRON_CODE, "lastcall": last, "nextcall": nxt})

    def is_injected(self, a):
        return not a("ir.cron", "read", [self.cron_id(a)], fields=["active"])[0]["active"]


class Fault1Failing:
    """Variant of fault 1: scheduled job runs but errors (traceback in the log)."""
    LOG_DOMAIN = [("name", "=", "odoo.addons.base.models.ir_cron"), ("level", "=", "ERROR"),
                  ("message", "ilike", CRON_NAME)]

    def inject(self, a, wait_secs: int = 120):
        cron = Fault1.cron_id(a)
        if self.is_injected(a):
            return
        a("ir.cron", "write", [cron], {"active": True, "code": CRON_CODE_BROKEN})
        odoo_shell(f"env['ir.cron'].browse({cron})._trigger()\nenv.cr.commit()\n")
        # Wait until Odoo's cron thread has run the job and logged the failure.
        deadline = _time.time() + wait_secs
        while _time.time() < deadline:
            if a("ir.logging", "search_count", [("name", "=", "odoo.addons.base.models.ir_cron"),
                                                ("level", "=", "ERROR"),
                                                ("message", "ilike", CRON_NAME),
                                                ("create_date", ">=", _now_minus(wait_secs + 5))]):
                return
            _time.sleep(3)
        raise TimeoutError("cron failure was not logged in time (is the Odoo cron thread running?)")

    def reset(self, a):
        if self.is_injected(a):
            Fault1().reset(a)
        # Always drop old failure rows (ir.logging), so they can't leak into later scenarios.
        if ids := a("ir.logging", "search", self.LOG_DOMAIN):
            a("ir.logging", "unlink", ids)

    def is_injected(self, a):
        return a("ir.cron", "read", [Fault1.cron_id(a)], fields=["code"])[0]["code"] != CRON_CODE


class Fault2:
    """Record rule on the sales report edited so the user sees nothing."""

    def _set(self, a, domain):
        a("ir.rule", "write", [a.ref(RULE_XMLID)], {"domain_force": domain})

    def inject(self, a):
        self._set(a, RULE_BROKEN)

    def reset(self, a):
        self._set(a, RULE_OK)

    def is_injected(self, a):
        return a("ir.rule", "read", [a.ref(RULE_XMLID)], fields=["domain_force"])[0]["domain_force"] != RULE_OK


class Fault3:
    """Payment posted but not reconciled with its invoice."""

    @staticmethod
    def ids(a: Admin):
        ids = get_param(a, "fault3")
        if ids and a("account.move", "search_count", [("id", "=", ids[0])]):
            return ids
        # Seed the healthy state once: a posted invoice and its full payment.
        # Done in odoo shell because action_post returns None, which XML-RPC can't send back.
        pid, prod = partner(a, "Azure Interior"), product_variant(a, "Office Chair Black")
        out = odoo_shell(f"""
inv = env['account.move'].create({{
    'move_type': 'out_invoice', 'partner_id': {pid}, 'invoice_date': '{date.today()}',
    'invoice_line_ids': [(0, 0, {{'product_id': {prod}, 'quantity': 4, 'price_unit': 120.5}})]}})
inv.action_post()
pay = env['account.payment'].create({{
    'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': {pid},
    'amount': inv.amount_total, 'journal_id': env['account.journal'].search([('type', '=', 'bank')], limit=1).id,
    'date': '{date.today()}', 'ref': inv.name}})
pay.action_post()
env.cr.commit()
print('IDS=%d,%d' % (inv.id, pay.id))
""")
        ids = [int(x) for x in out.split("IDS=")[1].split()[0].split(",")]
        set_param(a, "fault3", ids)
        Fault3._reconcile(*ids)
        return ids

    @staticmethod
    def _reconcile(inv: int, pay: int):
        odoo_shell(f"""
inv = env['account.move'].browse({inv}); pay = env['account.payment'].browse({pay})
lines = (inv.line_ids | pay.move_id.line_ids).filtered(
    lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)
if len(lines) > 1:
    lines.reconcile()
env.cr.commit()
""")

    def inject(self, a):
        inv, _ = self.ids(a)
        if not self.is_injected(a):
            odoo_shell(f"""
env['account.move'].browse({inv}).line_ids.filtered(
    lambda l: l.account_id.account_type == 'asset_receivable').remove_move_reconcile()
env.cr.commit()
""")

    def reset(self, a):
        inv, pay = self.ids(a)
        if self.is_injected(a):
            self._reconcile(inv, pay)

    def is_injected(self, a):
        inv, _ = self.ids(a)
        return a("account.move", "read", [inv], fields=["payment_state"])[0]["payment_state"] == "not_paid"


class Fault4:
    """Default tax removed from a product; new invoice is lower than the quote."""

    @staticmethod
    def ids(a: Admin):
        return get_param(a, "fault4") and get_param(a, "fault4")["records"]

    def _template(self, a):
        return a("product.template", "search", [("name", "=", TAX_PRODUCT)], limit=1)[0]

    def inject(self, a):
        if self.is_injected(a):
            return
        tmpl, pid, prod = self._template(a), partner(a, "Ready Mat"), product_variant(a, TAX_PRODUCT)
        taxes = a("product.template", "read", [tmpl], fields=["taxes_id"])[0]["taxes_id"]
        so = a("sale.order", "create", {"partner_id": pid, "order_line": [
            (0, 0, {"product_id": prod, "product_uom_qty": 1})]})
        a("product.template", "write", [tmpl], {"taxes_id": [(5, 0, 0)]})
        so_name = a("sale.order", "read", [so], fields=["name"])[0]["name"]
        inv = a("account.move", "create", {
            "move_type": "out_invoice", "partner_id": pid, "invoice_origin": so_name,
            "invoice_line_ids": [(0, 0, {"product_id": prod, "quantity": 1})]})
        set_param(a, "fault4", {"taxes": taxes, "records": [so, inv]})

    def reset(self, a):
        state = get_param(a, "fault4")
        if not state:
            return
        a("product.template", "write", [self._template(a)], {"taxes_id": [(6, 0, state["taxes"])]})
        so, inv = state["records"]
        a("account.move", "unlink", a("account.move", "search", [("id", "=", inv)]))
        a("sale.order", "unlink", a("sale.order", "search", [("id", "=", so)]))
        set_param(a, "fault4", None)

    def is_injected(self, a):
        return bool(get_param(a, "fault4"))


class Fault5:
    """NO FAULT: the user's default report filter shows only the current month."""

    def _filters(self, a):
        return a("ir.filters", "search", [("name", "=", FILTER_NAME), ("model_id", "=", "sale.report")])

    def inject(self, a):
        if self._filters(a):
            return
        first = date.today().replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        demo = a("res.users", "search", [("login", "=", "demo")], context={"active_test": False})[0]
        a("ir.filters", "create", {
            "name": FILTER_NAME, "model_id": "sale.report", "user_id": demo, "is_default": True,
            "domain": f"[('date', '>=', '{first}'), ('date', '<', '{nxt}')]", "context": "{}"})

    def reset(self, a):
        if ids := self._filters(a):
            a("ir.filters", "unlink", ids)

    def is_injected(self, a):
        return bool(self._filters(a))


# ------------------------------------------------------------- held-out set (data/heldout.yaml)

def _draft_invoice(a: Admin, partner_name: str, product_name: str, qty: float) -> int:
    return a("account.move", "create", {
        "move_type": "out_invoice", "partner_id": partner(a, partner_name), "invoice_date": str(date.today()),
        "invoice_line_ids": [(0, 0, {"product_id": product_variant(a, product_name), "quantity": qty})]})


def _drop_invoice(a: Admin, inv_id) -> None:
    if inv_id and (ids := a("account.move", "search", [("id", "=", inv_id), ("state", "=", "draft")])):
        a("account.move", "unlink", ids)


class HeldH1:
    """Held-out H1: product "Office Lamp" archived."""
    NAME = "Office Lamp"

    def _tmpl(self, a):
        return a("product.template", "search", [("name", "=", self.NAME)], context={"active_test": False})

    def inject(self, a):
        a("product.template", "write", self._tmpl(a), {"active": False})

    def reset(self, a):
        a("product.template", "write", self._tmpl(a), {"active": True})

    def is_injected(self, a):
        return not a("product.template", "read", self._tmpl(a), fields=["active"])[0]["active"]


class HeldH2:
    """Held-out H2: the default sales tax's rate changed from 15 to 1.5."""

    def _tax(self, a):
        return a("res.company", "read", [1], fields=["account_sale_tax_id"])[0]["account_sale_tax_id"][0]

    def inject(self, a):
        if self.is_injected(a):
            return
        tax = self._tax(a)
        amount = a("account.tax", "read", [tax], fields=["amount"])[0]["amount"]
        a("account.tax", "write", [tax], {"amount": 1.5})
        inv = _draft_invoice(a, "Gemini Furniture", TAX_PRODUCT, 1)
        set_param(a, "heldout_h2", {"tax": tax, "amount": amount, "invoice": inv})

    def reset(self, a):
        if state := get_param(a, "heldout_h2"):
            a("account.tax", "write", [state["tax"]], {"amount": state["amount"]})
            _drop_invoice(a, state["invoice"])
            set_param(a, "heldout_h2", None)

    def is_injected(self, a):
        return bool(get_param(a, "heldout_h2"))


class HeldH3:
    """Held-out H3: user Marc Demo (demo) archived."""

    def _user(self, a):
        return a("res.users", "search", [("login", "=", "demo")], context={"active_test": False})

    def inject(self, a):
        a("res.users", "write", self._user(a), {"active": False})

    def reset(self, a):
        a("res.users", "write", self._user(a), {"active": True})

    def is_injected(self, a):
        return not a("res.users", "read", self._user(a), fields=["active"])[0]["active"]


class HeldN1:
    """Held-out N1 (NO FAULT): Daily Sales Summary healthy, ran today."""

    def inject(self, a):
        Fault1().reset(a)
        Fault1Failing().reset(a)
        set_param(a, "heldout_n1", True)

    def reset(self, a):
        set_param(a, "heldout_n1", None)

    def is_injected(self, a):
        return bool(get_param(a, "heldout_n1"))


class HeldN2:
    """Held-out N2 (NO FAULT): draft invoice with correct 15% tax for Wood Corner."""

    def inject(self, a):
        if not self.is_injected(a):
            set_param(a, "heldout_n2", {"invoice": _draft_invoice(a, "Wood Corner", "Office Chair", 10)})

    def reset(self, a):
        if state := get_param(a, "heldout_n2"):
            _drop_invoice(a, state["invoice"])
            set_param(a, "heldout_n2", None)

    def is_injected(self, a):
        return bool(get_param(a, "heldout_n2"))


# ------------------------------------------- scenario catalogue (data/faults.yaml ids 6-17)
# Used to build ticket-classifier data; marked `agent_eval: false`, so the agent's dev
# evaluation stays tickets 1-5.

MAIL_CRON_XMLID = "mail.ir_cron_mail_scheduler_action"
SALESMAN_GROUP = "sales_team.group_sale_salesman"
SALE_ORDER_ACL = "sale.access_sale_order"   # sale.order, group "Sales / User: Own Documents Only"
BAD_SMTP_HOST = "smtp.office-relay.invalid"
FISCAL_POSITION = "Export Customers"


def _invoice(a: Admin, partner_name: str, product_name: str, qty: float, inv_date: date | None = None) -> int:
    return a("account.move", "create", {
        "move_type": "out_invoice", "partner_id": partner(a, partner_name),
        "invoice_date": str(inv_date or date.today()),
        "invoice_line_ids": [(0, 0, {"product_id": product_variant(a, product_name), "quantity": qty})]})


def _queue_mail(a: Admin, partner_name: str, subject: str) -> int:
    """An outgoing e-mail as Odoo queues it when a document is sent to a customer."""
    p = a("res.partner", "read", [partner(a, partner_name)], fields=["email", "name"])[0]
    return a("mail.mail", "create", {
        "subject": subject, "email_to": f'"{p["name"]}" <{p["email"]}>',
        "email_from": '"YourCompany" <info@yourcompany.com>',
        "body_html": f"<p>Dear {p['name']}, please find your document attached.</p>", "state": "outgoing"})


def _drop_mail(mail_id) -> None:
    """Delete a queued e-mail and its message (admin can't unlink document-less messages over RPC)."""
    odoo_shell(f"env['mail.mail'].sudo().browse({int(mail_id)}).exists().unlink()\nenv.cr.commit()\n")


class _ParamFault:
    """Base for faults whose injected state is tracked in one ir.config_parameter."""
    KEY = ""

    def is_injected(self, a):
        return bool(get_param(a, self.KEY))


class Cat6MailQueueCronOff(_ParamFault):
    """Catalogue 6: "Mail: Email Queue Manager" scheduled action disabled; e-mails stay queued."""
    KEY = "cat6"

    def inject(self, a):
        if self.is_injected(a):
            return
        cron = a.ref(MAIL_CRON_XMLID)
        old = a("ir.cron", "read", [cron], fields=["lastcall", "nextcall"])[0]
        a("ir.cron", "write", [cron], {"active": False, "lastcall": _now_minus(2 * 86400),
                                       "nextcall": _now_minus(2 * 86400 - 60)})
        mail = _queue_mail(a, "Lumber Inc", "YourCompany Invoice (Ref INV/2026/00031)")
        set_param(a, self.KEY, {"lastcall": old["lastcall"], "nextcall": old["nextcall"], "mail": mail})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_mail(state["mail"])
            a("ir.cron", "write", [a.ref(MAIL_CRON_XMLID)], {
                "active": True, "lastcall": state["lastcall"], "nextcall": state["nextcall"]})
            set_param(a, self.KEY, None)


class Cat7SalesGroupRemoved:
    """Catalogue 7: Marc Demo (demo) removed from the Sales user group."""

    def _ids(self, a):
        return a("res.users", "search", [("login", "=", "demo")], context={"active_test": False})[0], a.ref(SALESMAN_GROUP)

    def inject(self, a):
        user, group = self._ids(a)
        a("res.users", "write", [user], {"groups_id": [(3, group)]})

    def reset(self, a):
        user, group = self._ids(a)
        a("res.users", "write", [user], {"groups_id": [(4, group)]})

    def is_injected(self, a):
        user, group = self._ids(a)
        return group not in a("res.users", "read", [user], fields=["groups_id"])[0]["groups_id"]


class Cat8SaleOrderCreateAclRemoved:
    """Catalogue 8: access right "sale.order" (Sales user group) lost its Create permission."""

    @staticmethod
    def demo_tries_to_create_quotation(a: Admin) -> str:
        """What the user did: try to create a quotation (fails; Odoo logs the ACL denial)."""
        common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common")
        uid = common.authenticate(DB, "demo", "demo", {})
        m = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object")
        try:
            m.execute_kw(DB, uid, "demo", "sale.order", "create", [{"partner_id": partner(a, "Wood Corner")}])
        except xmlrpc.client.Fault as e:
            return e.faultString  # "You are not allowed to create 'Sales Order' (sale.order) records. ..."
        raise RuntimeError("quotation was created: the ACL fault is not effective")

    def inject(self, a):
        if not self.is_injected(a):
            a("ir.model.access", "write", [a.ref(SALE_ORDER_ACL)], {"perm_create": False})
            self.demo_tries_to_create_quotation(a)

    def reset(self, a):
        a("ir.model.access", "write", [a.ref(SALE_ORDER_ACL)], {"perm_create": True})

    def is_injected(self, a):
        return not a("ir.model.access", "read", [a.ref(SALE_ORDER_ACL)], fields=["perm_create"])[0]["perm_create"]


class Cat9PaymentLeftDraft:
    """Catalogue 9: customer payment registered but left in draft; invoice stays unpaid."""

    @staticmethod
    def ids(a: Admin):
        ids = get_param(a, "cat9")
        if ids and a("account.move", "search_count", [("id", "=", ids[0])]):
            return ids
        pid, prod = partner(a, "Lumber Inc"), product_variant(a, "Drawer Black")
        out = odoo_shell(f"""
inv = env['account.move'].create({{
    'move_type': 'out_invoice', 'partner_id': {pid}, 'invoice_date': '{date.today()}',
    'invoice_line_ids': [(0, 0, {{'product_id': {prod}, 'quantity': 3}})]}})
inv.action_post()
pay = env['account.payment'].create({{
    'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': {pid},
    'amount': inv.amount_total, 'journal_id': env['account.journal'].search([('type', '=', 'bank')], limit=1).id,
    'date': '{date.today()}', 'ref': inv.name}})
pay.action_post()
env.cr.commit()
print('IDS=%d,%d' % (inv.id, pay.id))
""")
        ids = [int(x) for x in out.split("IDS=")[1].split()[0].split(",")]
        set_param(a, "cat9", ids)
        Fault3._reconcile(*ids)
        return ids

    def inject(self, a):
        _, pay = self.ids(a)
        if not self.is_injected(a):
            odoo_shell(f"env['account.payment'].browse({pay}).action_draft()\nenv.cr.commit()\n")

    def reset(self, a):
        inv, pay = self.ids(a)
        if self.is_injected(a):
            odoo_shell(f"env['account.payment'].browse({pay}).action_post()\nenv.cr.commit()\n")
            Fault3._reconcile(inv, pay)

    def is_injected(self, a):
        _, pay = self.ids(a)
        return a("account.payment", "read", [pay], fields=["state"])[0]["state"] == "draft"


class Cat10TaxPriceIncluded(_ParamFault):
    """Catalogue 10: the default 15% sales tax switched to "Included in Price"."""
    KEY = "cat10"

    def inject(self, a):
        if self.is_injected(a):
            return
        tax = HeldH2()._tax(a)
        a("account.tax", "write", [tax], {"price_include": True})
        set_param(a, self.KEY, {"tax": tax, "invoice": _invoice(a, "Wood Corner", "Large Desk", 1)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_invoice(a, state["invoice"])
            a("account.tax", "write", [state["tax"]], {"price_include": False})
            set_param(a, self.KEY, None)


class Cat11WrongFiscalPosition(_ParamFault):
    """Catalogue 11: domestic customer given a tax-free "Export Customers" fiscal position."""
    KEY = "cat11"
    PARTNER = "The Jackson Group"

    def inject(self, a):
        if self.is_injected(a):
            return
        tax = HeldH2()._tax(a)
        fp = a("account.fiscal.position", "create", {
            "name": FISCAL_POSITION, "tax_ids": [(0, 0, {"tax_src_id": tax, "tax_dest_id": False})]})
        a("res.partner", "write", [partner(a, self.PARTNER)], {"property_account_position_id": fp})
        set_param(a, self.KEY, {"fp": fp, "invoice": _invoice(a, self.PARTNER, TAX_PRODUCT, 1)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_invoice(a, state["invoice"])
            a("res.partner", "write", [partner(a, self.PARTNER)], {"property_account_position_id": False})
            a("account.fiscal.position", "unlink", a("account.fiscal.position", "search", [("id", "=", state["fp"])]))
            set_param(a, self.KEY, None)


class Cat12ProductNotSaleable:
    """Catalogue 12: "Can be Sold" unticked on product "Corner Desk Right Sit"."""
    NAME = "Corner Desk Right Sit"

    def _tmpl(self, a):
        return a("product.template", "search", [("name", "=", self.NAME)])

    def inject(self, a):
        a("product.template", "write", self._tmpl(a), {"sale_ok": False})

    def reset(self, a):
        a("product.template", "write", self._tmpl(a), {"sale_ok": True})

    def is_injected(self, a):
        return not a("product.template", "read", self._tmpl(a), fields=["sale_ok"])[0]["sale_ok"]


class Cat13JournalLockDate:
    """Catalogue 13: lock date set to end of last month; a late invoice is booked in this month."""
    # Odoo 17 does not refuse to post into a locked period: it moves the accounting date to
    # the first unlocked day (checked: invoice_date 20th of last month -> date 1st of this month).
    # Inject creates the late invoice and has the demo user post it; reset deletes it again, so
    # the healthy database has no extra invoice (it could show up in other scenarios' searches).
    # Odoo only allows deleting the last number of a journal's sequence; if something was posted
    # after it, reset cancels it instead and says so.

    @staticmethod
    def invoice(a: Admin) -> int | None:
        inv = get_param(a, "cat13")
        return inv if inv and a("account.move", "search_count", [("id", "=", inv)]) else None

    def inject(self, a):
        if self.is_injected(a):
            return
        end_last = date.today().replace(day=1) - timedelta(days=1)
        inv = _invoice(a, "Azure Interior", "Office Chair", 2, end_last.replace(day=20))
        set_param(a, "cat13", inv)
        a("res.company", "write", [1], {"period_lock_date": str(end_last)})
        odoo_shell(f"env['account.move'].with_user(env.ref('base.user_demo')).browse({inv}).action_post()\n"
                   "env.cr.commit()\n")

    def reset(self, a):
        a("res.company", "write", [1], {"period_lock_date": False})
        if inv := self.invoice(a):
            out = odoo_shell(f"""
m = env['account.move'].browse({inv})
if m.state != 'draft':
    m.button_draft()
try:
    with env.cr.savepoint():
        m.unlink()
    print('DELETED')
except Exception as e:
    m.button_cancel()
    print('CANCELLED', type(e).__name__)
env.cr.commit()
""")
            if "DELETED" not in out:
                print(f"warning: scenario 13 invoice {inv} could not be deleted, cancelled instead: {out.strip()}")
        set_param(a, "cat13", None)

    def is_injected(self, a):
        co = a("res.company", "read", [1], fields=["period_lock_date"])[0]
        return bool(co["period_lock_date"]) or self.invoice(a) is not None


class Cat14WrongPaymentTerm(_ParamFault):
    """Catalogue 14: customer Acme Corporation's payment terms changed from 30 Days to Immediate."""
    KEY = "cat14"
    PARTNER = "Acme Corporation"

    def inject(self, a):
        if self.is_injected(a):
            return
        pid = partner(a, self.PARTNER)
        old = a("res.partner", "read", [pid], fields=["property_payment_term_id"])[0]["property_payment_term_id"]
        a("res.partner", "write", [pid], {"property_payment_term_id": a.ref("account.account_payment_term_immediate")})
        set_param(a, self.KEY, {"term": old and old[0], "invoice": _invoice(a, self.PARTNER, "Large Cabinet", 1)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_invoice(a, state["invoice"])
            a("res.partner", "write", [partner(a, self.PARTNER)], {"property_payment_term_id": state["term"]})
            set_param(a, self.KEY, None)


class Cat15PaperFormatLetter(_ParamFault):
    """Catalogue 15: company paper format changed from A4 to US Letter (PDFs cut off on A4)."""
    KEY = "cat15"

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("res.company", "read", [1], fields=["paperformat_id"])[0]["paperformat_id"]
        a("res.company", "write", [1], {"paperformat_id": a.ref("base.paperformat_us")})
        set_param(a, self.KEY, {"paperformat": old and old[0]})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("res.company", "write", [1], {"paperformat_id": state["paperformat"]})
            set_param(a, self.KEY, None)


class Cat16BadMailServer(_ParamFault):
    """Catalogue 16: outgoing mail server points to a host that does not exist; e-mails fail."""
    KEY = "cat16"

    # Odoo 17 writes nothing about the failed delivery to odoo.log (checked at the default log
    # level); the evidence is mail.mail.failure_reason and the ir.mail_server record. Only this
    # scenario's e-mail is sent, so other queued e-mails are not touched.
    def inject(self, a):
        if self.is_injected(a):
            return
        server = a("ir.mail_server", "create", {
            "name": "Office Relay", "smtp_host": BAD_SMTP_HOST, "smtp_port": 587,
            "smtp_encryption": "starttls", "smtp_user": "billing@yourcompany.com",
            "smtp_pass": "not-a-real-password", "sequence": 1})
        mail = _queue_mail(a, "Azure Interior", "YourCompany Invoice (Ref INV/2026/00027)")
        set_param(a, self.KEY, {"server": server, "mail": mail})
        odoo_shell(f"env['mail.mail'].browse({mail}).send()\nenv.cr.commit()\n")
        if a("mail.mail", "read", [mail], fields=["state"])[0]["state"] != "exception":
            raise RuntimeError("e-mail did not fail: the mail-server fault is not effective")

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_mail(state["mail"])
            a("ir.mail_server", "unlink", a("ir.mail_server", "search", [("id", "=", state["server"])]))
            set_param(a, self.KEY, None)


class Cat17PartnerNoEmail(_ParamFault):
    """Catalogue 17: customer Gemini Furniture's e-mail address deleted; invoices can't be e-mailed."""
    KEY = "cat17"
    PARTNER = "Gemini Furniture"

    def inject(self, a):
        if self.is_injected(a):
            return
        pid = partner(a, self.PARTNER)
        old = a("res.partner", "read", [pid], fields=["email"])[0]["email"]
        a("res.partner", "write", [pid], {"email": False})
        set_param(a, self.KEY, {"email": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("res.partner", "write", [partner(a, self.PARTNER)], {"email": state["email"]})
            set_param(a, self.KEY, None)


# ---------------------------------------------------------------------------------------
# Scenarios added 2026-11-03: catalogue 18-30 (data/faults.yaml) and the SECOND held-out set
# H4-H6, N3-N4 (data/heldout2.yaml, never used for tuning). Stock scenarios need the stock and
# sale_stock modules (python scripts/init_db.py --install-extra).

WAREHOUSE = 1                     # "YourCompany" warehouse (WH)
CHICAGO_WAREHOUSE = 2             # "Chicago 1", company "My Company (Chicago)" (stock demo data)
CHICAGO_COMPANY = 2
BILLING_GROUP = "account.group_account_invoice"   # "Invoicing / Billing"
QUOTATION_TEMPLATE = "sale.email_template_edi_sale"  # "Sales: Send Quotation"
SEND_INVOICES_CRON = "Send invoices automatically"
TERM_30_DAYS = "account.account_payment_term_30days"
NO_CANCEL_WIZARD = {"disable_cancel_warning": True}


def _demo(a: Admin) -> int:
    return a("res.users", "search", [("login", "=", "demo")], context={"active_test": False})[0]


def _quotation(a: Admin, partner_name: str, product_name: str, qty: float) -> int:
    return a("sale.order", "create", {"partner_id": partner(a, partner_name), "order_line": [
        (0, 0, {"product_id": product_variant(a, product_name), "product_uom_qty": qty})]})


def _drop_order(a: Admin, so_id) -> None:
    """Cancel (no wizard) and delete an order this script created, with its transfers."""
    if not so_id or not (rows := a("sale.order", "search_read", [("id", "=", so_id)], fields=["state", "picking_ids"])):
        return
    picks = rows[0]["picking_ids"]
    if picks:
        a("stock.picking", "action_cancel", picks)
    if rows[0]["state"] != "cancel":
        a("sale.order", "action_cancel", [so_id], context=NO_CANCEL_WIZARD)
    a("sale.order", "unlink", [so_id])
    if picks and (left := a("stock.picking", "search", [("id", "in", picks)])):
        a("stock.picking", "unlink", left)


def try_confirm(a: Admin, partner_name: str, product_name: str, qty: float = 1) -> str:
    """Confirm a throw-away quotation as admin; returns 'confirmed' or Odoo's error. Cleans up."""
    so = _quotation(a, partner_name, product_name, qty)
    try:
        a("sale.order", "action_confirm", [so])
        return "confirmed"
    except xmlrpc.client.Fault as e:
        return e.faultString.strip().splitlines()[-1]
    finally:
        _drop_order(a, so)


def _pricelists(a: Admin, partner_name: str, name: str, items: list, archived: bool = False) -> dict:
    """An empty company-wide "Public Pricelist" (first by sequence, so other customers keep list
    prices) plus the customer's own pricelist with `items`, set on the customer."""
    public = a("product.pricelist", "create", {"name": "Public Pricelist", "sequence": 1})
    own = a("product.pricelist", "create", {"name": name, "sequence": 10, "item_ids": [(0, 0, i) for i in items]})
    pid = partner(a, partner_name)
    old = a("res.partner", "read", [pid], fields=["property_product_pricelist"])[0]["property_product_pricelist"]
    a("res.partner", "write", [pid], {"property_product_pricelist": own})
    if archived:
        a("product.pricelist", "write", [own], {"active": False})
    return {"public": public, "own": own, "partner": pid, "old": old and old[0]}


def _drop_pricelists(a: Admin, state: dict) -> None:
    a("res.partner", "write", [state["partner"]], {"property_product_pricelist": False})
    ids = a("product.pricelist", "search", [("id", "in", [state["public"], state["own"]])],
            context={"active_test": False})
    if ids:
        a("product.pricelist", "unlink", ids)


def _tmpl_id(a: Admin, name: str) -> int:
    return a("product.template", "search", [("name", "=", name)], context={"active_test": False})[0]


class Cat18DeliveryRouteArchived(_ParamFault):
    """Catalogue 18: route "YourCompany: Deliver in 1 step (ship)" archived; orders can't be confirmed."""
    KEY = "cat18"

    @staticmethod
    def route(a: Admin) -> int:
        return a("stock.warehouse", "read", [WAREHOUSE], fields=["delivery_route_id"])[0]["delivery_route_id"][0]

    def inject(self, a):
        if self.is_injected(a):
            return
        a("stock.route", "write", [self.route(a)], {"active": False})  # Odoo archives its rules too
        set_param(a, self.KEY, {"route": self.route(a)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("stock.route", "write", [state["route"]], {"active": True})
            set_param(a, self.KEY, None)


class Cat19DefaultWarehouseChicago(_ParamFault):
    """Catalogue 19: Marc Demo's default warehouse set to "Chicago 1" (no stock there)."""
    KEY = "cat19"

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("res.users", "read", [_demo(a)], fields=["property_warehouse_id"])[0]["property_warehouse_id"]
        a("res.users", "write", [_demo(a)], {"property_warehouse_id": CHICAGO_WAREHOUSE})
        set_param(a, self.KEY, {"old": old and old[0]})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("res.users", "write", [_demo(a)], {"property_warehouse_id": state["old"]})
            set_param(a, self.KEY, None)


class Cat20TwoStepDelivery(_ParamFault):
    """Catalogue 20: warehouse WH switched to 2-step delivery (pick + ship); deliveries wait."""
    KEY = "cat20"

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("stock.warehouse", "read", [WAREHOUSE], fields=["delivery_steps"])[0]["delivery_steps"]
        a("stock.warehouse", "write", [WAREHOUSE], {"delivery_steps": "pick_ship"})
        set_param(a, self.KEY, {"old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("stock.warehouse", "write", [WAREHOUSE], {"delivery_steps": state["old"]})
            set_param(a, self.KEY, None)


class Cat21TrackingSerial(_ParamFault):
    """Catalogue 21: product "Large Cabinet" switched to tracking by unique serial number."""
    KEY = "cat21"
    NAME = "Large Cabinet"

    def inject(self, a):
        if self.is_injected(a):
            return
        t = _tmpl_id(a, self.NAME)
        old = a("product.template", "read", [t], fields=["tracking"])[0]["tracking"]
        a("product.template", "write", [t], {"tracking": "serial"})
        set_param(a, self.KEY, {"old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("product.template", "write", [_tmpl_id(a, self.NAME)], {"tracking": state["old"]})
            set_param(a, self.KEY, None)


class Cat22PricelistWrongFixedPrice(_ParamFault):
    """Catalogue 22: Ready Mat's pricelist has Office Chair at a fixed 7.00 instead of 70.00."""
    KEY = "cat22"
    PARTNER, PRICELIST = "Ready Mat", "Ready Mat Contract 2026"

    def inject(self, a):
        if self.is_injected(a):
            return
        item = {"applied_on": "1_product", "product_tmpl_id": _tmpl_id(a, "Office Chair"),
                "compute_price": "fixed", "fixed_price": 7.0}
        state = _pricelists(a, self.PARTNER, self.PRICELIST, [item])
        state["order"] = _quotation(a, self.PARTNER, "Office Chair", 10)
        set_param(a, self.KEY, state)

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_order(a, state["order"])
            _drop_pricelists(a, state)
            set_param(a, self.KEY, None)


class Cat23PricelistItemExpired(_ParamFault):
    """Catalogue 23: Wood Corner's 10% contract discount ended yesterday (end date set too early)."""
    KEY = "cat23"
    PARTNER, PRICELIST = "Wood Corner", "Wood Corner Contract 2026"

    def inject(self, a):
        if self.is_injected(a):
            return
        today = date.today()
        item = {"applied_on": "3_global", "compute_price": "percentage", "percent_price": 10.0,
                "date_start": f"{today.year}-01-01 00:00:00",
                "date_end": (datetime.combine(today, time(23, 59, 59)) - timedelta(days=1)).strftime(FMT)}
        state = _pricelists(a, self.PARTNER, self.PRICELIST, [item])
        state["order"] = _quotation(a, self.PARTNER, "Large Cabinet", 5)
        set_param(a, self.KEY, state)

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_order(a, state["order"])
            _drop_pricelists(a, state)
            set_param(a, self.KEY, None)


class Cat24BillingGroupRemoved:
    """Catalogue 24: Marc Demo (demo) removed from the "Invoicing / Billing" group."""

    def inject(self, a):
        a("res.users", "write", [_demo(a)], {"groups_id": [(3, a.ref(BILLING_GROUP))]})

    def reset(self, a):
        a("res.users", "write", [_demo(a)], {"groups_id": [(4, a.ref(BILLING_GROUP))]})

    def is_injected(self, a):
        return a.ref(BILLING_GROUP) not in a("res.users", "read", [_demo(a)], fields=["groups_id"])[0]["groups_id"]


class Cat25DefaultCompanyChicago(_ParamFault):
    """Catalogue 25: Marc Demo's default company changed to "My Company (Chicago)"."""
    KEY = "cat25"

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("res.users", "read", [_demo(a)], fields=["company_id"])[0]["company_id"][0]
        a("res.users", "write", [_demo(a)], {"company_id": CHICAGO_COMPANY})
        set_param(a, self.KEY, {"old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("res.users", "write", [_demo(a)], {"company_id": state["old"]})
            set_param(a, self.KEY, None)


class Cat26FiscalPositionAutoApplied(_ParamFault):
    """Catalogue 26: an auto-applied fiscal position for the United States maps the 15% tax to none."""
    KEY = "cat26"
    NAME = "Domestic B2B"

    def inject(self, a):
        if self.is_injected(a):
            return
        us = a("res.country", "search", [("code", "=", "US")])[0]
        fp = a("account.fiscal.position", "create", {
            "name": self.NAME, "auto_apply": True, "country_id": us,
            "tax_ids": [(0, 0, {"tax_src_id": HeldH2()._tax(a), "tax_dest_id": False})]})
        set_param(a, self.KEY, {"fp": fp, "invoice": _invoice(a, "Wood Corner", "Office Chair", 10)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_invoice(a, state["invoice"])
            if ids := a("account.fiscal.position", "search", [("id", "=", state["fp"])], context={"active_test": False}):
                a("account.fiscal.position", "unlink", ids)
            set_param(a, self.KEY, None)


class Cat27SendInvoicesCronFarFuture(_ParamFault):
    """Catalogue 27: "Send invoices automatically" next run pushed a year into the future."""
    KEY = "cat27"

    def _cron(self, a):
        return a("ir.cron", "search", [("name", "=", SEND_INVOICES_CRON)])[0]

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("ir.cron", "read", [self._cron(a)], fields=["nextcall"])[0]["nextcall"]
        far = (datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0) + timedelta(days=365)).strftime(FMT)
        a("ir.cron", "write", [self._cron(a)], {"nextcall": far})
        set_param(a, self.KEY, {"old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            old = datetime.strptime(state["old"], FMT)
            while old < now:  # keep the old time of day, next occurrence from now
                old += timedelta(days=1)
            a("ir.cron", "write", [self._cron(a)], {"nextcall": old.strftime(FMT)})
            set_param(a, self.KEY, None)


class Cat28QuotationTemplateBroken(_ParamFault):
    """Catalogue 28: "Sales: Send Quotation" e-mail subject uses a field that does not exist."""
    KEY = "cat28"
    BROKEN = "{{ object.company_id.name }} Quotation (Ref {{ object.quote_reference }})"

    def inject(self, a):
        if self.is_injected(a):
            return
        t = a.ref(QUOTATION_TEMPLATE)
        old = a("mail.template", "read", [t], fields=["subject"])[0]["subject"]
        a("mail.template", "write", [t], {"subject": self.BROKEN})
        set_param(a, self.KEY, {"old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("mail.template", "write", [a.ref(QUOTATION_TEMPLATE)], {"subject": state["old"]})
            set_param(a, self.KEY, None)

    @staticmethod
    def try_send(a: Admin) -> str:
        """Open the e-mail composer with the template, as "Send by Email" does."""
        so = _quotation(a, "Ready Mat", "Office Chair", 1)
        try:
            cid = a("mail.compose.message", "create", {"template_id": a.ref(QUOTATION_TEMPLATE), "model": "sale.order",
                                                       "res_ids": [so], "composition_mode": "comment"})
            a("mail.compose.message", "unlink", [cid])
            return "ok"
        except xmlrpc.client.Fault as e:
            return e.faultString.strip().splitlines()[-1]
        finally:
            _drop_order(a, so)


class Cat29QuotationNotConfirmed(_ParamFault):
    """Catalogue 29 (NO FAULT): Lumber Inc's order is still a quotation, so the sales report leaves it out."""
    KEY = "cat29"

    def inject(self, a):
        if not self.is_injected(a):
            set_param(a, self.KEY, {"order": _quotation(a, "Lumber Inc", "Office Chair", 10)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_order(a, state["order"])
            set_param(a, self.KEY, None)


class Cat30ConfirmedOrderUndeletable(_ParamFault):
    """Catalogue 30 (NO FAULT): a confirmed order can't be deleted, only cancelled (Odoo by design)."""
    KEY = "cat30"

    def inject(self, a):
        if self.is_injected(a):
            return
        so = _quotation(a, "Acme Corporation", "Large Cabinet", 2)
        a("sale.order", "action_confirm", [so])
        set_param(a, self.KEY, {"order": so})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_order(a, state["order"])
            set_param(a, self.KEY, None)


# ----------------------------------------------- second held-out set (data/heldout2.yaml)

class HeldH4ReorderingRuleArchived(_ParamFault):
    """Held-out 2 H4: the Office Chair reordering rule (min 3 / max 5) archived."""
    KEY = "h4"

    @staticmethod
    def rule(a: Admin) -> int:
        return a("stock.warehouse.orderpoint", "search", [("product_id", "=", product_variant(a, "Office Chair"))],
                 context={"active_test": False})[0]

    def inject(self, a):
        if not self.is_injected(a):
            a("stock.warehouse.orderpoint", "write", [self.rule(a)], {"active": False})
            set_param(a, self.KEY, {"rule": self.rule(a)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("stock.warehouse.orderpoint", "write", [state["rule"]], {"active": True})
            set_param(a, self.KEY, None)


class HeldH5PricelistArchived(_ParamFault):
    """Held-out 2 H5: Gemini Furniture's VIP pricelist archived; quotes fall back to list prices."""
    KEY = "h5"
    PARTNER, PRICELIST = "Gemini Furniture", "Gemini Furniture VIP"

    def inject(self, a):
        if self.is_injected(a):
            return
        item = {"applied_on": "3_global", "compute_price": "percentage", "percent_price": 15.0}
        state = _pricelists(a, self.PARTNER, self.PRICELIST, [item], archived=True)
        state["order"] = _quotation(a, self.PARTNER, "Large Cabinet", 4)
        set_param(a, self.KEY, state)

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_order(a, state["order"])
            _drop_pricelists(a, state)
            set_param(a, self.KEY, None)


class HeldH6PaymentTermLineZero(_ParamFault):
    """Held-out 2 H6: the "30 Days" payment term's line changed to 0 days; invoices fall due at once."""
    KEY = "h6"

    def _line(self, a):
        return a("account.payment.term", "read", [a.ref(TERM_30_DAYS)], fields=["line_ids"])[0]["line_ids"][0]

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("account.payment.term.line", "read", [self._line(a)], fields=["nb_days"])[0]["nb_days"]
        a("account.payment.term.line", "write", [self._line(a)], {"nb_days": 0})
        inv = a("account.move", "create", {
            "move_type": "out_invoice", "partner_id": partner(a, "Azure Interior"), "invoice_date": str(date.today()),
            "invoice_payment_term_id": a.ref(TERM_30_DAYS),
            "invoice_line_ids": [(0, 0, {"product_id": product_variant(a, "Large Cabinet"), "quantity": 2})]})
        set_param(a, self.KEY, {"old": old, "invoice": inv})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_invoice(a, state["invoice"])
            a("account.payment.term.line", "write", [self._line(a)], {"nb_days": state["old"]})
            set_param(a, self.KEY, None)


class HeldN3ProductDiscontinued(_ParamFault):
    """Held-out 2 N3 (NO FAULT): "Office Chair Black" archived on purpose as discontinued."""
    KEY = "n3"
    NAME = "Office Chair Black"
    NOTE = "DISCONTINUED 2026-10: no longer sold. Replaced by Office Chair (FURN_7777)."

    def inject(self, a):
        if self.is_injected(a):
            return
        t = _tmpl_id(a, self.NAME)
        old = a("product.template", "read", [t], fields=["description_sale"])[0]["description_sale"]
        a("product.template", "write", [t], {"description_sale": self.NOTE, "active": False})
        set_param(a, self.KEY, {"old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("product.template", "write", [_tmpl_id(a, self.NAME)], {"description_sale": state["old"], "active": True})
            set_param(a, self.KEY, None)


class HeldN4InvoiceReportMyFilter(_ParamFault):
    """Held-out 2 N4 (NO FAULT): Marc's default Invoice Analysis filter shows only his own invoices."""
    KEY = "n4"
    NAME = "My Invoices"

    def inject(self, a):
        if not self.is_injected(a):
            fid = a("ir.filters", "create", {
                "name": self.NAME, "model_id": "account.invoice.report", "user_id": _demo(a), "is_default": True,
                "domain": "[('invoice_user_id', '=', uid)]", "context": "{}"})
            set_param(a, self.KEY, {"filter": fid})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            if ids := a("ir.filters", "search", [("id", "=", state["filter"])], context={"active_test": False}):
                a("ir.filters", "unlink", ids)
            set_param(a, self.KEY, None)


# ---------------------------------------------------------------------------------------
# MODULE-LEVEL HELD-OUT set M1-M20 (data/heldout_modules.yaml), added 2026-11-04. Never used
# for tuning. Needs purchase, mrp, point_of_sale, mrp_subcontracting, stock_landed_costs and
# purchase_requisition (python scripts/init_db.py --install-extra; docs/MODULES.md).

POS_SHOP = "Shop"
BUY_ROUTE = "Buy"
MTO_ROUTE_XMLID = "stock.route_warehouse0_mto"
MANUFACTURE_ROUTE = "Manufacture"
RESUPPLY_ROUTE = "Resupply Subcontractor on Order"
MISC_JOURNAL_CODE = "MISC"
RENT_ACCOUNT_CODE = "612000"
LIABILITY_TYPE = "liability_current"


def _pos_config(a: Admin) -> int:
    return a("pos.config", "search", [("name", "=", POS_SHOP)], limit=1)[0]


def _route(a: Admin, name: str) -> int:
    return a("stock.route", "search", [("name", "=", name)], context={"active_test": False}, limit=1)[0]


def _misc_journal(a: Admin) -> int:
    return a("account.journal", "search", [("code", "=", MISC_JOURNAL_CODE), ("company_id", "=", 1)],
             context={"active_test": False}, limit=1)[0]


def _account(a: Admin, code: str) -> int:
    return a("account.account", "search", [("code", "=", code), ("company_id", "=", 1)], limit=1)[0]


def _misc_entry(a: Admin, ref: str, amount: float, debit_code: str, when: date | None = None) -> int:
    liab = a("account.account", "search", [("account_type", "=", LIABILITY_TYPE), ("company_id", "=", 1)], limit=1)[0]
    return a("account.move", "create", {
        "move_type": "entry", "journal_id": _misc_journal(a), "date": str(when or date.today()), "ref": ref,
        "line_ids": [(0, 0, {"account_id": _account(a, debit_code), "name": ref, "debit": amount}),
                     (0, 0, {"account_id": liab, "name": ref, "credit": amount})]})


def _drop_entry(a: Admin, move_id) -> None:
    if move_id and (ids := a("account.move", "search", [("id", "=", move_id)])):
        if a("account.move", "read", ids, fields=["state"])[0]["state"] != "draft":
            a("account.move", "button_draft", ids)
        a("account.move", "unlink", ids)


def _drop_po(a: Admin, po_id) -> None:
    if not po_id or not (rows := a("purchase.order", "search_read", [("id", "=", po_id)],
                                   fields=["state", "picking_ids", "invoice_ids"])):
        return
    r = rows[0]
    if r["invoice_ids"]:
        _drop_invoice(a, r["invoice_ids"][0])
    if r["state"] != "cancel":
        _quiet(a, "purchase.order", "button_cancel", [po_id])
    a("purchase.order", "unlink", [po_id])
    if r["picking_ids"] and (left := a("stock.picking", "search", [("id", "in", r["picking_ids"])])):
        a("stock.picking", "unlink", left)


def _drop_mo(a: Admin, mo_id) -> None:
    if mo_id and (ids := a("mrp.production", "search", [("id", "=", mo_id)])):
        if a("mrp.production", "read", ids, fields=["state"])[0]["state"] not in ("draft", "cancel"):
            a("mrp.production", "action_cancel", ids)
        a("mrp.production", "unlink", ids)


def _quiet(a: Admin, model: str, method: str, ids: list) -> None:
    """Call a button that returns None: Odoo runs it, then XML-RPC cannot send None back."""
    try:
        a(model, method, ids)
    except xmlrpc.client.Fault as e:
        if "cannot marshal None" not in e.faultString:
            raise


def _new_pos(a: Admin, before: list[int]) -> list[int]:
    return [p for p in a("purchase.order", "search", []) if p not in before]


class ModM1VendorArchived(_ParamFault):
    """Module M1: vendor "The Jackson Group" archived; it can't be chosen on purchase orders."""
    KEY, VENDOR = "m1", "The Jackson Group"

    def inject(self, a):
        if not self.is_injected(a):
            a("res.partner", "write", [partner(a, self.VENDOR)], {"active": False})
            set_param(a, self.KEY, {"partner": partner_any(a, self.VENDOR)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("res.partner", "write", [state["partner"]], {"active": True})
            set_param(a, self.KEY, None)


def partner_any(a: Admin, name: str) -> int:
    return a("res.partner", "search", [("name", "=", name), ("is_company", "=", True)],
             context={"active_test": False}, limit=1)[0]


class ModM2PoTwoStepApproval(_ParamFault):
    """Module M2: purchase two-step approval switched on with a 0 threshold; every PO waits "To Approve"."""
    KEY = "m2"

    def inject(self, a):
        if self.is_injected(a):
            return
        old = a("res.company", "read", [1], fields=["po_double_validation", "po_double_validation_amount"])[0]
        a("res.company", "write", [1], {"po_double_validation": "two_step", "po_double_validation_amount": 0})
        po = as_demo("purchase.order", "create", [{"partner_id": partner(a, "Ready Mat"), "order_line": [
            (0, 0, {"product_id": product_variant(a, "Large Cabinet"), "product_qty": 1})]}])
        as_demo("purchase.order", "button_confirm", [[po]])  # what Marc did: confirm a small order
        set_param(a, self.KEY, {"mode": old["po_double_validation"], "amount": old["po_double_validation_amount"],
                                "po": po})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("res.company", "write", [1], {"po_double_validation": state["mode"],
                                            "po_double_validation_amount": state["amount"]})
            _drop_po(a, state["po"])
            set_param(a, self.KEY, None)


def as_demo(model: str, method: str, args: list):
    """Call as the demo user (Marc Demo, Purchase / User), as he would in the UI."""
    common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common")
    uid = common.authenticate(DB, "demo", "demo", {})
    return xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True).execute_kw(
        DB, uid, "demo", model, method, args)


class ModM3BillBeforeReceipt(_ParamFault):
    """Module M3 (NO FAULT): a confirmed PO can't be billed before its goods are received (bill control)."""
    KEY = "m3"

    def inject(self, a):
        if self.is_injected(a):
            return
        po = a("purchase.order", "create", {"partner_id": partner(a, "Ready Mat"), "order_line": [
            (0, 0, {"product_id": product_variant(a, "Large Cabinet"), "product_qty": 3})]})
        a("purchase.order", "button_confirm", [po])
        set_param(a, self.KEY, {"po": po})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_po(a, state["po"])
            set_param(a, self.KEY, None)

    @staticmethod
    def try_bill(a: Admin) -> str:
        po = get_param(a, "m3")["po"]
        try:
            a("purchase.order", "action_create_invoice", [po])
            return "billed"
        except xmlrpc.client.Fault as e:
            return e.faultString.strip().splitlines()[-1]


class ModM4BomArchived(_ParamFault):
    """Module M4: the bill of materials of "Desk Combination" archived; new MOs have no components."""
    KEY, NAME = "m4", "Desk Combination"

    def _bom(self, a):
        return a("mrp.bom", "search", [("product_tmpl_id", "=", _tmpl_id(a, self.NAME))],
                 context={"active_test": False}, limit=1)[0]

    def inject(self, a):
        if self.is_injected(a):
            return
        bom = self._bom(a)
        a("mrp.bom", "write", [bom], {"active": False})
        mo = a("mrp.production", "create", {"product_id": product_variant(a, self.NAME), "product_qty": 2})
        set_param(a, self.KEY, {"bom": bom, "mo": mo})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_mo(a, state["mo"])
            a("mrp.bom", "write", [state["bom"]], {"active": True})
            set_param(a, self.KEY, None)


class ModM5BomLineRemoved(_ParamFault):
    """Module M5: component "Table Leg" (4 per table) removed from the bill of materials of "Table"."""
    KEY, PRODUCT, COMPONENT = "m5", "Table", "Table Leg"

    def _bom(self, a):
        return a("mrp.bom", "search", [("product_tmpl_id", "=", _tmpl_id(a, self.PRODUCT))], limit=1)[0]

    def inject(self, a):
        if self.is_injected(a):
            return
        bom = self._bom(a)
        line = a("mrp.bom.line", "search_read", [("bom_id", "=", bom), ("product_id", "=", product_variant(a, self.COMPONENT))],
                 fields=["product_qty", "sequence"])[0]
        a("mrp.bom.line", "unlink", [line["id"]])
        set_param(a, self.KEY, {"bom": bom, "qty": line["product_qty"], "sequence": line["sequence"]})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("mrp.bom.line", "create", {"bom_id": state["bom"], "product_id": product_variant(a, self.COMPONENT),
                                         "product_qty": state["qty"], "sequence": state["sequence"]})
            set_param(a, self.KEY, None)


class ModM6ComponentsShort(_ParamFault):
    """Module M6 (NO FAULT): an MO for 40 Desk Combinations waits: not enough components in stock."""
    KEY, NAME = "m6", "Desk Combination"

    def inject(self, a):
        if self.is_injected(a):
            return
        mo = a("mrp.production", "create", {"product_id": product_variant(a, self.NAME), "product_qty": 40})
        a("mrp.production", "action_confirm", [mo])
        set_param(a, self.KEY, {"mo": mo})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_mo(a, state["mo"])
            set_param(a, self.KEY, None)


class ModM7PosNoPaymentMethod(_ParamFault):
    """Module M7: every payment method removed from POS "Shop"; a session cannot be opened."""
    KEY = "m7"

    def inject(self, a):
        if self.is_injected(a):
            return
        cfg = _pos_config(a)
        old = a("pos.config", "read", [cfg], fields=["payment_method_ids"])[0]["payment_method_ids"]
        a("pos.config", "write", [cfg], {"payment_method_ids": [(6, 0, [])]})
        set_param(a, self.KEY, {"methods": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("pos.config", "write", [_pos_config(a)], {"payment_method_ids": [(6, 0, state["methods"])]})
            set_param(a, self.KEY, None)

    @staticmethod
    def try_open(a: Admin) -> str:
        try:
            a("pos.config", "open_ui", [_pos_config(a)])
        except xmlrpc.client.Fault as e:
            return e.faultString.strip().splitlines()[-1]
        for s in a("pos.session", "search", [("config_id", "=", _pos_config(a)), ("state", "!=", "closed")]):
            a("pos.session", "unlink", [s])
        return "opened"


class ModM8PosCategoryHidden(_ParamFault):
    """Module M8: POS category "Chairs" removed from the categories POS "Shop" may show."""
    KEY, CATEGORY = "m8", "Chairs"

    def inject(self, a):
        if self.is_injected(a):
            return
        cfg = _pos_config(a)
        r = a("pos.config", "read", [cfg], fields=["limit_categories", "iface_available_categ_ids"])[0]
        cat = a("pos.category", "search", [("name", "=", self.CATEGORY)], limit=1)[0]
        a("pos.config", "write", [cfg], {"limit_categories": True, "iface_available_categ_ids": [(3, cat)]})
        set_param(a, self.KEY, {"limit": r["limit_categories"], "cats": r["iface_available_categ_ids"]})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("pos.config", "write", [_pos_config(a)], {"limit_categories": state["limit"],
                                                        "iface_available_categ_ids": [(6, 0, state["cats"])]})
            set_param(a, self.KEY, None)


class ModM9PaidPosOrder(_ParamFault):
    """Module M9 (NO FAULT): a paid POS order in a closed session can't be deleted (refund it instead)."""
    KEY = "m9"

    @staticmethod
    def order(a: Admin) -> int:
        return a("pos.order", "search", [("state", "in", ["paid", "done", "invoiced"])], order="id desc", limit=1)[0]

    def inject(self, a):  # nothing to change: the user's expectation is the problem
        if not self.is_injected(a):
            set_param(a, self.KEY, {"order": self.order(a)})

    def reset(self, a):
        if get_param(a, self.KEY):
            set_param(a, self.KEY, None)

    @staticmethod
    def try_delete(a: Admin) -> str:
        try:
            a("pos.order", "unlink", [get_param(a, "m9")["order"]])
            return "deleted"
        except xmlrpc.client.Fault as e:
            return e.faultString.strip().splitlines()[-1]


def _try_post(a: Admin, move_id: int) -> str:
    try:
        a("account.move", "action_post", [move_id])
        return "posted"
    except xmlrpc.client.Fault as e:
        return e.faultString.strip().splitlines()[-1]


class ModM10JournalArchived(_ParamFault):
    """Module M10: the "Miscellaneous Operations" journal archived; its entries cannot be posted."""
    KEY = "m10"

    def inject(self, a):
        if self.is_injected(a):
            return
        # Odoo refuses to archive a journal with draft entries: archive first, then create the
        # entry the user tries to post (creating it in an archived journal is allowed).
        a("account.journal", "write", [_misc_journal(a)], {"active": False})
        move = _misc_entry(a, "Office cleaning accrual", 450.0, "600000")
        set_param(a, self.KEY, {"move": move})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_entry(a, state["move"])
            a("account.journal", "write", [_misc_journal(a)], {"active": True})
            set_param(a, self.KEY, None)


class ModM11AccountDeprecated(_ParamFault):
    """Module M11: expense account 612000 Rent marked deprecated; rent entries cannot be posted."""
    KEY = "m11"

    def inject(self, a):
        if self.is_injected(a):
            return
        move = _misc_entry(a, "Warehouse rent November", 1200.0, RENT_ACCOUNT_CODE)
        a("account.account", "write", [_account(a, RENT_ACCOUNT_CODE)], {"deprecated": True})
        set_param(a, self.KEY, {"move": move})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("account.account", "write", [_account(a, RENT_ACCOUNT_CODE)], {"deprecated": False})
            _drop_entry(a, state["move"])
            set_param(a, self.KEY, None)


class ModM12DraftEntry(_ParamFault):
    """Module M12 (NO FAULT): the rent accrual entry is still a draft, so posted journal items leave it out."""
    KEY = "m12"

    def inject(self, a):
        if not self.is_injected(a):
            set_param(a, self.KEY, {"move": _misc_entry(a, "Rent accrual November", 1200.0, RENT_ACCOUNT_CODE)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_entry(a, state["move"])
            set_param(a, self.KEY, None)


class ModM13SubcontractorRemoved(_ParamFault):
    """Module M13: Azure Interior removed as subcontractor from the Office Lamp subcontracting BoM."""
    KEY, NAME, VENDOR = "m13", "Office Lamp", "Azure Interior"

    def _bom(self, a):
        return a("mrp.bom", "search", [("product_tmpl_id", "=", _tmpl_id(a, self.NAME)), ("type", "=", "subcontract")],
                 limit=1)[0]

    def inject(self, a):
        if not self.is_injected(a):
            bom = self._bom(a)
            old = a("mrp.bom", "read", [bom], fields=["subcontractor_ids"])[0]["subcontractor_ids"]
            a("mrp.bom", "write", [bom], {"subcontractor_ids": [(3, partner(a, self.VENDOR))]})
            set_param(a, self.KEY, {"bom": bom, "old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("mrp.bom", "write", [state["bom"]], {"subcontractor_ids": [(6, 0, state["old"])]})
            set_param(a, self.KEY, None)


class ModM14ResupplyRouteArchived(_ParamFault):
    """Module M14: route "Resupply Subcontractor on Order" archived; components are not sent to subcontractors."""
    KEY = "m14"

    def inject(self, a):
        if not self.is_injected(a):
            r = _route(a, RESUPPLY_ROUTE)
            a("stock.route", "write", [r], {"active": False})
            set_param(a, self.KEY, {"route": r})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("stock.route", "write", [state["route"]], {"active": True})
            set_param(a, self.KEY, None)


class ModM15FreightNotLandedCost(_ParamFault):
    """Module M15: service product "Freight Charges" not flagged as a landed cost (landed_cost_ok off)."""
    KEY, NAME = "m15", "Freight Charges"

    def inject(self, a):
        if self.is_injected(a):
            return
        p = a("product.product", "create", {"name": self.NAME, "detailed_type": "service", "landed_cost_ok": False,
                                            "purchase_ok": True, "sale_ok": False, "list_price": 0})
        bill = a("account.move", "create", {"move_type": "in_invoice", "partner_id": partner(a, "Ready Mat"),
                                            "invoice_date": str(date.today()),
                                            "invoice_line_ids": [(0, 0, {"product_id": p, "quantity": 1, "price_unit": 150})]})
        set_param(a, self.KEY, {"product": p, "bill": bill})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            _drop_invoice(a, state["bill"])
            if ids := a("product.product", "search", [("id", "=", state["product"])], context={"active_test": False}):
                tmpl = a("product.product", "read", ids, fields=["product_tmpl_id"])[0]["product_tmpl_id"][0]
                a("product.template", "unlink", [tmpl])
            set_param(a, self.KEY, None)


class ModM16LandedCostDraft(_ParamFault):
    """Module M16 (NO FAULT): a 150 freight landed cost was saved but never validated (still draft)."""
    KEY = "m16"

    def inject(self, a):
        if self.is_injected(a):
            return
        p = a("product.product", "create", {"name": "Freight In", "detailed_type": "service", "landed_cost_ok": True})
        lc = a("stock.landed.cost", "create", {"cost_lines": [(0, 0, {"product_id": p, "name": "Freight In",
                                                                       "price_unit": 150, "split_method": "equal"})]})
        set_param(a, self.KEY, {"product": p, "lc": lc})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            if ids := a("stock.landed.cost", "search", [("id", "=", state["lc"])]):
                a("stock.landed.cost", "unlink", ids)
            if ids := a("product.product", "search", [("id", "=", state["product"])], context={"active_test": False}):
                tmpl = a("product.product", "read", ids, fields=["product_tmpl_id"])[0]["product_tmpl_id"][0]
                a("product.template", "unlink", [tmpl])
            set_param(a, self.KEY, None)


class ModM17BlanketOrderExpired(_ParamFault):
    """Module M17: blanket order BO00001 (Wood Corner) given an end date of yesterday."""
    KEY = "m17"

    @staticmethod
    def agreement(a: Admin) -> int:
        return a("purchase.requisition", "search", [("name", "=", "BO00001")], limit=1)[0]

    def inject(self, a):
        if not self.is_injected(a):
            bo = self.agreement(a)
            old = a("purchase.requisition", "read", [bo], fields=["date_end"])[0]["date_end"]
            a("purchase.requisition", "write", [bo], {"date_end": f"{date.today() - timedelta(days=1)} 00:00:00"})
            set_param(a, self.KEY, {"bo": bo, "old": old})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("purchase.requisition", "write", [state["bo"]], {"date_end": state["old"]})
            set_param(a, self.KEY, None)


class ModM18BlanketOrderDraft(_ParamFault):
    """Module M18 (NO FAULT): a new blanket order for Large Desk is still a draft (never confirmed)."""
    KEY = "m18"

    def inject(self, a):
        if not self.is_injected(a):
            bo = a("purchase.requisition", "create", {
                "vendor_id": partner(a, "Wood Corner"), "type_id": a("purchase.requisition.type", "search", [], limit=1)[0],
                "line_ids": [(0, 0, {"product_id": product_variant(a, "Large Desk"), "product_qty": 10, "price_unit": 1199})]})
            set_param(a, self.KEY, {"bo": bo})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            if ids := a("purchase.requisition", "search", [("id", "=", state["bo"])]):
                a("purchase.requisition", "unlink", ids)
            set_param(a, self.KEY, None)


class ModM19ChairMtoBuy(_ParamFault):
    """Module M19: Office Chair set to Replenish on Order (MTO) + Buy; every sale creates an RFQ and waits."""
    KEY, NAME = "m19", "Office Chair"

    def inject(self, a):
        if self.is_injected(a):
            return
        mto = a.ref(MTO_ROUTE_XMLID)
        was_active = a("stock.route", "read", [mto], fields=["active"])[0]["active"]
        a("stock.route", "write", [mto], {"active": True})
        a("product.template", "write", [_tmpl_id(a, self.NAME)], {"route_ids": [(4, mto)]})
        before = a("purchase.order", "search", [])
        so = _quotation(a, "Ready Mat", self.NAME, 2)
        a("sale.order", "action_confirm", [so])
        set_param(a, self.KEY, {"mto_active": was_active, "so": so, "pos": _new_pos(a, before)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            for po in state["pos"]:
                _drop_po(a, po)
            _drop_order(a, state["so"])
            mto = a.ref(MTO_ROUTE_XMLID)
            a("product.template", "write", [_tmpl_id(a, self.NAME)], {"route_ids": [(3, mto)]})
            a("stock.route", "write", [mto], {"active": state["mto_active"]})
            set_param(a, self.KEY, None)


class ModM20TableManufactureRouteRemoved(_ParamFault):
    """Module M20: "Table" lost its Manufacture route; sales beyond stock no longer create MOs."""
    KEY, NAME = "m20", "Table"

    def inject(self, a):
        if not self.is_injected(a):
            a("product.template", "write", [_tmpl_id(a, self.NAME)], {"route_ids": [(3, _route(a, MANUFACTURE_ROUTE))]})
            set_param(a, self.KEY, {"route": _route(a, MANUFACTURE_ROUTE)})

    def reset(self, a):
        if state := get_param(a, self.KEY):
            a("product.template", "write", [_tmpl_id(a, self.NAME)], {"route_ids": [(4, state["route"])]})
            set_param(a, self.KEY, None)

    @staticmethod
    def try_sell(a: Admin, qty: float = 3) -> str:
        """Confirm a sale of `qty` Tables (1 in stock). Table's reordering rule (min 0) runs at
        confirmation. Returns Odoo's error, or "mo:<n>" with the number of MOs created. Cleans up."""
        before = a("mrp.production", "search", [])
        so = _quotation(a, "Ready Mat", "Table", qty)
        try:
            a("sale.order", "action_confirm", [so])
        except xmlrpc.client.Fault as e:
            _drop_order(a, so)
            return e.faultString.strip().splitlines()[-1]
        new = [m for m in a("mrp.production", "search", []) if m not in before]
        for m in new:
            _drop_mo(a, m)
        _drop_order(a, so)
        return f"mo:{len(new)}"


FAULTS = {1: Fault1(), 2: Fault2(), 3: Fault3(), 4: Fault4(), 5: Fault5()}
# Scenario catalogue for classifier data (data/faults.yaml ids 6-17, agent_eval: false).
CATALOGUE = {6: Cat6MailQueueCronOff(), 7: Cat7SalesGroupRemoved(), 8: Cat8SaleOrderCreateAclRemoved(),
             9: Cat9PaymentLeftDraft(), 10: Cat10TaxPriceIncluded(), 11: Cat11WrongFiscalPosition(),
             12: Cat12ProductNotSaleable(), 13: Cat13JournalLockDate(), 14: Cat14WrongPaymentTerm(),
             15: Cat15PaperFormatLetter(), 16: Cat16BadMailServer(), 17: Cat17PartnerNoEmail(),
             18: Cat18DeliveryRouteArchived(), 19: Cat19DefaultWarehouseChicago(), 20: Cat20TwoStepDelivery(),
             21: Cat21TrackingSerial(), 22: Cat22PricelistWrongFixedPrice(), 23: Cat23PricelistItemExpired(),
             24: Cat24BillingGroupRemoved(), 25: Cat25DefaultCompanyChicago(), 26: Cat26FiscalPositionAutoApplied(),
             27: Cat27SendInvoicesCronFarFuture(), 28: Cat28QuotationTemplateBroken(),
             29: Cat29QuotationNotConfirmed(), 30: Cat30ConfirmedOrderUndeletable()}
# Extra variants, not part of the 5 evaluation cases (see data/fault_variants.yaml).
VARIANTS = {"1b": Fault1Failing()}
# Held-out evaluation set (see data/heldout.yaml). Never used for tuning.
HELDOUT = {"H1": HeldH1(), "H2": HeldH2(), "H3": HeldH3(), "N1": HeldN1(), "N2": HeldN2()}
# MODULE-LEVEL held-out set (see data/heldout_modules.yaml). Never used for tuning prompts or code.
HELDOUT_MODULES = {f"M{i}": c() for i, c in enumerate([
    ModM1VendorArchived, ModM2PoTwoStepApproval, ModM3BillBeforeReceipt, ModM4BomArchived, ModM5BomLineRemoved,
    ModM6ComponentsShort, ModM7PosNoPaymentMethod, ModM8PosCategoryHidden, ModM9PaidPosOrder, ModM10JournalArchived,
    ModM11AccountDeprecated, ModM12DraftEntry, ModM13SubcontractorRemoved, ModM14ResupplyRouteArchived,
    ModM15FreightNotLandedCost, ModM16LandedCostDraft, ModM17BlanketOrderExpired, ModM18BlanketOrderDraft,
    ModM19ChairMtoBuy, ModM20TableManufactureRouteRemoved], start=1)}
# SECOND held-out set (see data/heldout2.yaml). Never used for tuning prompts or code.
HELDOUT2 = {"H4": HeldH4ReorderingRuleArchived(), "H5": HeldH5PricelistArchived(), "H6": HeldH6PaymentTermLineZero(),
            "N3": HeldN3ProductDiscontinued(), "N4": HeldN4InvoiceReportMyFilter()}


def reset_all(a: Admin) -> None:
    for f in [*HELDOUT_MODULES.values(), *HELDOUT2.values(), *CATALOGUE.values(), *HELDOUT.values(), *VARIANTS.values(), *FAULTS.values()]:
        f.reset(a)


def main(argv) -> int:
    if not argv or argv[0] not in {"inject", "reset", "status"}:
        print(__doc__)
        return 2
    cmd, target = argv[0], (argv[1] if len(argv) > 1 else "all")
    every = {**{str(k): v for k, v in FAULTS.items()}, **VARIANTS, **HELDOUT,
             **{str(k): v for k, v in CATALOGUE.items()}, **HELDOUT2, **HELDOUT_MODULES}
    if target != "all":
        nums = [target]
    else:  # "inject all" = the 5 evaluation faults; reset/status also cover variants
        nums = [str(k) for k in FAULTS] if cmd == "inject" else list(every)
    a = Admin()
    for n in nums:
        f = every[n]
        if cmd != "status":
            getattr(f, cmd)(a)
        print(f"fault {n} ({f.__doc__.strip()}): {'INJECTED' if f.is_injected(a) else 'healthy'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
