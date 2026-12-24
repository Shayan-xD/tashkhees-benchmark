"""Admin-side Odoo helpers for setup and fault-injection scripts ONLY.

These use the admin account and may write. The agent / MCP server must never
import this module (see CLAUDE.md).
"""
import os
import re
import subprocess
import xmlrpc.client
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)

URL = os.getenv("ODOO_URL", "http://127.0.0.1:8069")
DB = os.getenv("ODOO_DB", "erpdb")


class Admin:
    def __init__(self):
        self.user = os.getenv("ODOO_ADMIN_USER", "admin")
        self.pwd = os.getenv("ODOO_ADMIN_PASSWORD", "admin")
        common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common", allow_none=True)
        self.uid = common.authenticate(DB, self.user, self.pwd, {})
        if not self.uid:
            raise SystemExit(f"Admin login failed on {URL} db={DB}")
        self._m = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)

    def __call__(self, model, method, *args, **kwargs):
        return self._m.execute_kw(DB, self.uid, self.pwd, model, method, list(args), kwargs)

    def ref(self, xmlid: str) -> int:
        module, name = xmlid.split(".")
        rec = self("ir.model.data", "search_read", [("module", "=", module), ("name", "=", name)],
                   fields=["res_id"], limit=1)
        if not rec:
            raise LookupError(xmlid)
        return rec[0]["res_id"]

    def model_id(self, model: str) -> int:
        return self("ir.model", "search", [("model", "=", model)], limit=1)[0]


def odoo_shell(code: str) -> str:
    """Run Python inside `odoo shell` in the container (for private ORM methods)."""
    cmd = ["docker", "compose", "exec", "-T", "odoo", "odoo", "shell", "-d", DB,
           "--no-http", "--logfile=", "--log-level=warn"]
    res = subprocess.run(cmd, input=code, capture_output=True, text=True, cwd=ROOT)
    if res.returncode:
        raise RuntimeError(f"odoo shell failed:\n{res.stderr[-2000:]}")
    return res.stdout


def set_env_var(key: str, value: str) -> None:
    text = ENV_FILE.read_text() if ENV_FILE.exists() else ""
    line = f"{key}={value}"
    if re.search(rf"^{key}=.*$", text, flags=re.M):
        text = re.sub(rf"^{key}=.*$", line, text, flags=re.M)
    else:
        text += f"\n{line}\n"
    ENV_FILE.write_text(text)
