"""Create (or repair) the read-only agent group, user and API key. Safe to re-run.

    python scripts/setup_readonly_user.py
    python scripts/setup_readonly_user.py --acls-only   # update the group's read ACLs; key untouched
    python scripts/setup_readonly_user.py --acls-only --include-mail-server   # opt in (see below)

--include-mail-server also grants read on ir.mail_server. It is OFF by default: Odoo grants
read per model, not per field, so with it the read-only user could read the SMTP password
through Odoo's own API (our code allow-list still never asks for it). Without the flag the
agent cannot see outgoing mail servers; such tickets go to an administrator. Running the
script again without the flag removes that permission.

- Group "AI Agent Read-Only" with ir.model.access rows granting READ ONLY.
- User `ai_agent_readonly` in that group only (deliberately NOT "Internal User",
  which would bring write rights on many models).
- A fresh API key named "mcp-agent" (old ones revoked), written to .env.
"""
import sys

from odoo_admin import Admin, odoo_shell, set_env_var

GROUP_NAME = "AI Agent Read-Only"
LOGIN = "ai_agent_readonly"
KEY_NAME = "mcp-agent"

# Keep in sync with ALLOWED_MODELS in mcp_server/odoo_client.py:
# READ_MODELS (default) + OPT_IN_MODELS == ALLOWED_MODELS.
READ_MODELS = [
    "ir.cron", "ir.actions.server", "ir.rule", "ir.model.access", "ir.model",
    "ir.logging", "ir.filters",
    "res.users", "res.groups", "res.partner", "res.company", "res.currency", "res.currency.rate",
    "sale.order", "sale.order.line", "sale.report",
    "account.move", "account.move.line", "account.payment", "account.tax",
    "account.journal", "account.invoice.report",
    "product.template", "product.product",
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
    # Added 2026-12-01. Odoo ACLs are per model, not per field: the field limits for these
    # (no mail bodies or addresses) live in ALLOWED_FIELDS in odoo_client.py.
    "mail.mail", "pos.category",
    # Added 2026-12-02 (docs/DECISIONS.md D15): field limits in ALLOWED_FIELDS (odoo_client.py).
    "ir.model.data", "account.partial.reconcile", "account.full.reconcile",
    # Added 2026-12-02 (docs/DECISIONS.md D19): country names and codes (field limits in ALLOWED_FIELDS).
    "res.country",
]

# Models granted only on request (flag -> models): their Odoo read permission would expose a
# secret field that our code allow-list hides but Odoo's API would not.
OPT_IN_MODELS = {"--include-mail-server": ["ir.mail_server"]}


def read_models(argv: list[str]) -> list[str]:
    """The models to grant read on: the default list plus any opted-in ones."""
    extra = [m for flag, ms in OPT_IN_MODELS.items() if flag in argv for m in ms]
    return READ_MODELS + extra


def ensure_group(a: Admin) -> int:
    ids = a("res.groups", "search", [("name", "=", GROUP_NAME)])
    gid = ids[0] if ids else a("res.groups", "create", {"name": GROUP_NAME})
    a("res.groups", "write", [gid], {"implied_ids": [(5, 0, 0)]})  # no inherited rights
    return gid


def ensure_read_acls(a: Admin, gid: int, models: list[str] | None = None) -> None:
    # Remove any non-read ACL that may have crept in, then add/repair read ones.
    existing = a("ir.model.access", "search_read", [("group_id", "=", gid)], fields=["model_id"])
    by_model = {r["model_id"][0]: r["id"] for r in existing}
    for model in models or READ_MODELS:
        mid = a.model_id(model)
        vals = {"perm_read": True, "perm_write": False, "perm_create": False, "perm_unlink": False}
        if mid in by_model:
            a("ir.model.access", "write", [by_model.pop(mid)], vals)
        else:
            a("ir.model.access", "create", {"name": f"ai_agent_ro {model}", "model_id": mid,
                                            "group_id": gid, **vals})
    if by_model:  # ACLs for models no longer in the list
        a("ir.model.access", "unlink", list(by_model.values()))


def ensure_user(a: Admin, gid: int) -> int:
    ids = a("res.users", "search", [("login", "=", LOGIN)], context={"active_test": False})
    vals = {"name": "AI Agent (read-only)", "active": True, "groups_id": [(6, 0, [gid])]}
    if ids:
        a("res.users", "write", ids, vals)
        return ids[0]
    return a("res.users", "create", {"login": LOGIN, **vals})


def new_api_key(uid: int) -> str:
    code = f"""
user = env['res.users'].browse({uid})
env['res.users.apikeys'].search([('user_id', '=', user.id), ('name', '=', '{KEY_NAME}')]).unlink()
key = env['res.users.apikeys'].with_user(user)._generate(None, '{KEY_NAME}')
env.cr.commit()
print('APIKEY=' + key)
"""
    out = odoo_shell(code)
    for line in out.splitlines():
        if line.startswith("APIKEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(f"no key in odoo shell output:\n{out[-1000:]}")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    acls_only = "--acls-only" in argv
    models = read_models(argv)
    a = Admin()
    gid = ensure_group(a)
    ensure_read_acls(a, gid, models)  # removes ACLs of models not in `models` (incl. opt-ins)
    if "ir.mail_server" not in models:
        print("ir.mail_server: no read access (default; --include-mail-server grants it)")
    if acls_only:  # e.g. after adding models to the allow-list: no new API key, .env untouched
        n = a("ir.model.access", "search_count", [("group_id", "=", gid), ("perm_read", "=", True)])
        print(f"group id={gid}: {n} read-only ACLs (API key and .env unchanged)")
        return 0
    uid = ensure_user(a, gid)
    groups = a("res.users", "read", [uid], fields=["groups_id"])[0]["groups_id"]
    assert groups == [gid], f"user has extra groups: {groups}"
    key = new_api_key(uid)
    set_env_var("ODOO_USER", LOGIN)
    set_env_var("ODOO_API_KEY", key)
    print(f"group id={gid}, user id={uid} ({LOGIN}), {len(models)} read-only ACLs, "
          f"new API key written to .env")
    return 0


if __name__ == "__main__":
    sys.exit(main())
