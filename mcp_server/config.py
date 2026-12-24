"""Odoo connection settings for the read-only agent, taken from the selected client in
the client registry (mcp_server/clients.py, data/clients.yaml). Only the read-only
agent's credentials live here; the secret comes from the env var the client names."""
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class OdooSettings:
    url: str
    db: str
    user: str
    api_key: str


def odoo_settings(client=None) -> OdooSettings:
    """Settings for `client` (a clients.Client), default the selected client (ERP_CLIENT)."""
    from .clients import selected_client
    c = client or selected_client()
    return OdooSettings(url=c.odoo_url, db=c.odoo_db, user=c.odoo_user, api_key=c.odoo_key())
