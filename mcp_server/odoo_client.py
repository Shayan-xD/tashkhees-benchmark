"""Read-only Odoo XML-RPC client.

Every call goes through `ReadOnlyOdooClient.call`, which refuses any method or
model that is not on the allow-list *before* anything is sent to Odoo. This is
the code-level guarantee; the read-only Odoo user is the second layer.
"""
import xmlrpc.client


def _transport(url: str):
    """XML-RPC transport with a timeout (ODOO_TIMEOUT_SECONDS, default 30): a hung Odoo never hangs a diagnosis (D23)."""
    import os
    timeout = float(os.environ.get("ODOO_TIMEOUT_SECONDS", "30") or 30)
    base = xmlrpc.client.SafeTransport if url.startswith("https") else xmlrpc.client.Transport

    class T(base):
        def make_connection(self, host):
            conn = super().make_connection(host)
            conn.timeout = timeout
            return conn
    return T()

from .config import OdooSettings, odoo_settings

ALLOWED_METHODS = frozenset({"search", "search_read", "read", "search_count", "fields_get"})

# Models the diagnostic tools may read. Keep in sync with READ_MODELS in
# scripts/setup_readonly_user.py (the Odoo-side read ACLs).
ALLOWED_MODELS = frozenset({
    "ir.cron", "ir.actions.server", "ir.rule", "ir.model.access", "ir.model",
    "ir.logging", "ir.filters",
    "res.users", "res.groups", "res.partner", "res.company", "res.currency", "res.currency.rate",
    "sale.order", "sale.order.line", "sale.report",
    "account.move", "account.move.line", "account.payment", "account.tax",
    "account.journal", "account.invoice.report",
    "product.template", "product.product",
    # Added 2026-11-03 (docs/DECISIONS.md D11), read-only like the rest:
    "stock.picking", "stock.move", "stock.route", "stock.rule", "stock.location", "stock.warehouse",
    "stock.warehouse.orderpoint", "stock.quant",
    "product.pricelist", "product.pricelist.item",
    "account.fiscal.position", "account.fiscal.position.tax", "account.payment.term",
    "account.payment.term.line",
    "mail.template",
    # Added 2026-11-04 (docs/DECISIONS.md D13), read-only like the rest:
    "purchase.order", "purchase.order.line", "purchase.requisition",
    "mrp.production", "mrp.bom", "mrp.bom.line", "mrp.workcenter", "mrp.routing.workcenter",
    "pos.config", "pos.session", "pos.order", "pos.payment.method",
    "account.account", "stock.landed.cost",
    # Added 2026-12-01, field-restricted below (ALLOWED_FIELDS): outgoing mail servers without
    # credentials, queued/failed e-mails without body or addresses, POS category names.
    "ir.mail_server", "mail.mail", "pos.category",
    # Added 2026-12-02 (docs/DECISIONS.md D15), field-restricted below: xml ids (to resolve a
    # module record such as a paper format or a group) and reconciliations (to verify a fix).
    "ir.model.data", "account.partial.reconcile", "account.full.reconcile",
    # Added 2026-12-02 (docs/DECISIONS.md D19): country names and codes, to check spreadsheet references.
    "res.country",
})

# Models whose readable fields are restricted further. Reads must name their fields, and both
# the fields and any field in the search domain must be in this set: e.g. a mail template's
# body is never read or searched.
ALLOWED_FIELDS = {
    "mail.template": frozenset({"id", "name", "display_name", "subject", "model", "email_to"}),
    # Never smtp_user / smtp_pass / smtp_ssl_certificate / smtp_ssl_private_key. The Odoo read
    # permission for this model is opt-in (setup_readonly_user.py --include-mail-server).
    "ir.mail_server": frozenset({"id", "name", "display_name", "smtp_host", "smtp_port", "smtp_encryption",
                                 "active", "from_filter"}),
    # Never body_html / body / email_to / email_cc / email_from / recipient_ids / attachments.
    "mail.mail": frozenset({"id", "state", "failure_reason", "scheduled_date", "subject", "create_date"}),
    # display_name: the tools show many2many values (pos.config categories) by display_name.
    "pos.category": frozenset({"id", "name", "display_name"}),
    "ir.model.data": frozenset({"id", "module", "name", "model", "res_id"}),
    "account.partial.reconcile": frozenset({"id", "debit_move_id", "credit_move_id", "amount", "full_reconcile_id"}),
    "account.full.reconcile": frozenset({"id", "name", "partial_reconcile_ids", "reconciled_line_ids"}),
    "res.country": frozenset({"id", "name", "display_name", "code"}),
}

MAX_LIMIT = 50
_LIMITED_METHODS = {"search", "search_read"}


class ReadOnlyViolation(PermissionError):
    """A tool tried to call something outside the read-only allow-list."""


class ReadOnlyOdooClient:
    def __init__(self, url: str, db: str, user: str, api_key: str, *, _uid=None, _models=None):
        self.url, self.db, self.user, self._key = url, db, user, api_key
        self._uid = _uid
        self._models = _models  # injectable for offline tests

    @classmethod
    def from_env(cls, settings: OdooSettings | None = None) -> "ReadOnlyOdooClient":
        s = settings or odoo_settings()
        return cls(s.url, s.db, s.user, s.api_key)

    def _connect(self):
        if self._uid is None:
            common = xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/common", allow_none=True,
                                               transport=_transport(self.url))
            self._uid = common.authenticate(self.db, self.user, self._key, {})
            if not self._uid:
                raise ConnectionError(f"Odoo login failed for '{self.user}' on db '{self.db}'")
        if self._models is None:
            self._models = xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/object", allow_none=True,
                                                     transport=_transport(self.url))

    def uid(self) -> int:
        """The diagnostic account's Odoo user id (logs in if needed)."""
        self._connect()
        return self._uid

    def call(self, model: str, method: str, args: list | None = None, **kwargs):
        if method not in ALLOWED_METHODS:
            raise ReadOnlyViolation(f"method '{method}' is not allowed (read-only)")
        if model not in ALLOWED_MODELS:
            raise ReadOnlyViolation(f"model '{model}' is not on the allow-list")
        if model in ALLOWED_FIELDS:
            _check_fields(model, method, args, kwargs)
        if method in _LIMITED_METHODS:
            kwargs["limit"] = min(int(kwargs.get("limit") or MAX_LIMIT), MAX_LIMIT)
        self._connect()
        return self._models.execute_kw(self.db, self._uid, self._key, model, method, args or [], kwargs)


def _domain_fields(domain) -> set[str]:
    out = set()
    for term in domain or []:
        if isinstance(term, (list, tuple)) and len(term) == 3 and isinstance(term[0], str):
            out.add(term[0].split(".")[0])
    return out


def _check_fields(model: str, method: str, args: list | None, kwargs: dict) -> None:
    """Refuse reads of fields outside ALLOWED_FIELDS[model] (also via the search domain)."""
    allowed = ALLOWED_FIELDS[model]
    if method == "fields_get":
        return  # metadata only: names and types, no record values
    args = args or []
    domain = kwargs.get("domain", args[0] if method in ("search", "search_read", "search_count") and args else [])
    bad = _domain_fields(domain) - allowed
    if method in ("read", "search_read"):
        fields = kwargs.get("fields")
        if fields is None and method == "read" and len(args) > 1:
            fields = args[1]
        if not fields:
            raise ReadOnlyViolation(f"reads of '{model}' must name their fields (allowed: {sorted(allowed)})")
        bad |= set(fields) - allowed
    for part in str(kwargs.get("order") or "").split(","):  # sorting by a field leaks its values
        if part.split():
            bad.add(part.split()[0].split(".")[0])
    bad -= allowed
    if bad:
        raise ReadOnlyViolation(f"field(s) {sorted(bad)} of '{model}' are not readable; allowed: {sorted(allowed)}")
