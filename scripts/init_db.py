"""Create the Odoo test database with demo data and the modules we diagnose.

Runs a one-off Odoo process inside the running container (no HTTP), installs the
modules, then restarts the server so it picks up the new database.

    python scripts/init_db.py                          # create erpdb (no-op if it exists)
    python scripts/init_db.py --install-extra          # add every missing EXTRA stage, in order
    python scripts/init_db.py --install-extra purchase # add one stage (idempotent)
    python scripts/init_db.py --status                 # which stages are installed

Extra stages are Odoo 17 Community modules (LGPL-3, Odoo S.A.) installed one at a time with
their demo data, plus "accounting_features" (not a module: gives the admin user the group
"Show Full Accounting Features", so Journal Entries / Journal Items are visible). Existing
records are not changed; if a module's demo data renames the main company, it is renamed back
to "YourCompany" (docs/MODULES.md). Take a backup first: python scripts/backup_db.py --label ...
"""
import subprocess
import sys
import time
import urllib.request
import xmlrpc.client

DB = "erpdb"
MODULES = "sale_management,account"  # sale.report and account.invoice.report come with these
# Order matters (docs/MODULES.md). stock + sale_stock: 2026-11-03; the rest: 2026-11-04.
EXTRA_STAGES = ["stock,sale_stock", "purchase", "mrp", "point_of_sale", "accounting_features",
                "mrp_subcontracting", "stock_landed_costs", "purchase_requisition"]
EXTRA_MODULES = EXTRA_STAGES[0]  # kept for older docs and callers
ACCOUNTING_GROUP = "account.group_account_user"  # "Technical / Show Full Accounting Features"
MAIN_COMPANY = (1, "YourCompany")


def db_exists() -> bool:
    """db.db_exist needs no master password and still works with list_db = False (odoo.local.conf);
    db.list() is refused then. Raises if Odoo cannot be reached: we never install blindly."""
    return bool(xmlrpc.client.ServerProxy("http://127.0.0.1:8069/xmlrpc/2/db").db_exist(DB))


def wait_for_odoo(timeout: float = 180) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8069/web/login", timeout=5) as r:
                if r.status == 200:
                    return
        except OSError:
            pass
        time.sleep(3)
    raise RuntimeError("Odoo did not come back after the restart")


def install(modules: str) -> int:
    cmd = ["docker", "compose", "exec", "-T", "odoo", "odoo",
           "-d", DB, "-i", modules, "--stop-after-init", "--no-http",
           "--logfile=", "--log-level=warn"]  # log to stdout for this run
    print("Installing", modules, "with demo data (takes a few minutes)...")
    t0 = time.time()
    rc = subprocess.call(cmd)
    if rc:
        return rc
    subprocess.call(["docker", "compose", "restart", "odoo"])
    wait_for_odoo()
    print(f"installed {modules} in {time.time() - t0:.0f} s")
    return 0


def _admin():
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
    from odoo_admin import Admin
    return Admin()


def stage_installed(a, stage: str) -> bool:
    if stage == "accounting_features":
        admin = a("res.users", "search", [("login", "=", "admin")])[0]
        return a.ref(ACCOUNTING_GROUP) in a("res.users", "read", [admin], fields=["groups_id"])[0]["groups_id"]
    names = stage.split(",")
    rows = a("ir.module.module", "search_read", [("name", "in", names)], fields=["name", "state"])
    return len(rows) == len(names) and all(r["state"] == "installed" for r in rows)


def keep_stable(a) -> list[str]:
    """Undo demo-data changes to existing records that earlier results depend on."""
    notes = []
    cid, name = MAIN_COMPANY
    now = a("res.company", "read", [cid], fields=["name"])[0]["name"]
    if now != name:
        a("res.company", "write", [cid], {"name": name})
        notes.append(f"main company renamed '{now}' by demo data -> back to '{name}'")
    return notes


def install_stage(stage: str) -> int:
    if stage not in EXTRA_STAGES:
        print(f"unknown stage {stage!r}; stages: {', '.join(EXTRA_STAGES)}")
        return 2
    a = _admin()
    if stage_installed(a, stage):
        print(f"{stage}: already installed - nothing to do")
        return 0
    if stage == "accounting_features":
        admin = a("res.users", "search", [("login", "=", "admin")])[0]
        a("res.users", "write", [admin], {"groups_id": [(4, a.ref(ACCOUNTING_GROUP))]})
        print("accounting_features: admin now has 'Show Full Accounting Features' (Journal Entries, Journal Items)")
        return 0
    rc = install(stage)
    if rc:
        print(f"Install of {stage} failed (exit {rc}).")
        return rc
    a = _admin()
    for n in keep_stable(a):
        print("kept stable:", n)
    print(f"{stage}: installed" if stage_installed(a, stage) else f"{stage}: NOT installed")
    return 0 if stage_installed(a, stage) else 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        exists = db_exists()
    except Exception as e:
        print(f"Cannot reach Odoo at http://127.0.0.1:8069 ({type(e).__name__}); start it with "
              "docker compose up -d, then run this again. Nothing was installed.")
        return 1
    if "--status" in argv:
        a = _admin()
        for s in EXTRA_STAGES:
            print(f"{s:22} {'installed' if stage_installed(a, s) else '-'}")
        return 0
    if "--install-extra" in argv:
        if not exists:
            print(f"Database '{DB}' does not exist; run python scripts/init_db.py first.")
            return 1
        rest = argv[argv.index("--install-extra") + 1:]
        stages = [x for x in rest if not x.startswith("--")][:1] or EXTRA_STAGES
        for s in stages:
            rc = install_stage(s)
            if rc:
                return rc
        return 0
    if exists:
        print(f"Database '{DB}' already exists - nothing to do (use --install-extra to add modules).")
        return 0
    modules = [m for s in EXTRA_STAGES if s != "accounting_features" for m in s.split(",")]
    rc = install(",".join([MODULES, *modules]))  # a fresh database gets every module stage at once
    if rc:
        return rc
    print("Then run: python scripts/init_db.py --install-extra accounting_features")
    print(f"Done. Log in at http://127.0.0.1:8069  (db={DB}, user=admin, password=admin)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
