"""Client registry: which ERP each deployment serves (data/clients.yaml).

The registry holds connection details and the NAME of the env var with each client's
Odoo key, never the secret itself. The agent and the MCP server take their Odoo
connection from the selected client:

    ERP_CLIENT=demo            # selected client id (default "demo")
    ERP_CLIENTS_FILE=...       # optional other registry file (tests)
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = ROOT / "data" / "clients.yaml"
DEFAULT_CLIENT = "demo"
HOSTING = ("self-hosted", "odoo-sh", "odoo-online")
REQUIRED = ("id", "name", "odoo_url", "odoo_db", "odoo_user", "odoo_key_env", "hosting",
            "logs_available", "jira_project_key")
OPTIONAL = ("log_file", "odoo_fixer_user", "odoo_fixer_key_env",  # fixer: actions/ only (D14)
            "jira_site", "jira_labels", "jira_jql",                   # D25: the client's own Jira and filter
            "jira_trigger_status", "jira_review_status")              # D28: status-driven rounds
DEMO_JIRA_SITE = "erp-fault-assistant.atlassian.net"  # the default when a client names no jira_site
_SITE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.atlassian\.net$")
_LABEL = re.compile(r"^[A-Za-z0-9_.-]{1,50}$")
_STATUS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$")  # a Jira status name: no quotes, no JQL
LEGACY_TRIGGER = "To Do"
# a JQL clause ANDed to the project search: plain field conditions only (no ORDER BY, no functions, no ;)
_JQL = re.compile(r"""^[A-Za-z0-9 _.,=!~<>"'()-]{1,200}$""")
SECRET_WORDS = ("password", "secret", "token", "api_key", "apikey")


class ClientConfigError(ValueError):
    """The registry file is invalid."""


class UnknownClientError(LookupError):
    """No client with that id / Jira project key."""


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    odoo_url: str
    odoo_db: str
    odoo_user: str
    odoo_key_env: str
    hosting: str
    logs_available: bool
    jira_project_key: str
    log_file: str | None = None  # relative to the repo root; only used when logs_available
    # The fixer user (docs/DECISIONS.md D14). Only actions/executor.py reads the key behind
    # odoo_fixer_key_env; nothing here does, so the agent and the MCP server never load it.
    odoo_fixer_user: str | None = None
    odoo_fixer_key_env: str | None = None
    jira_site: str | None = None            # D25: host name only, *.atlassian.net; None = the demo site
    jira_labels: tuple[str, ...] | None = None  # only tickets with one of these labels
    jira_jql: str | None = None             # an extra JQL condition, ANDed to the project search
    # D28: the status that starts a round ("To Do" = the legacy mode: a new ticket is diagnosed once), and the status
    # the ticket is moved to after a round's approved comment is posted (None: never change the status).
    jira_trigger_status: str | None = None
    jira_review_status: str | None = None

    def trigger_status(self) -> str:
        return self.jira_trigger_status or LEGACY_TRIGGER

    def status_mode(self) -> bool:
        """Rounds start when a ticket is moved to the trigger status (D28); False: the legacy To Do mode."""
        return self.trigger_status().strip().lower() != LEGACY_TRIGGER.lower()

    def jira_host(self) -> str:
        return (self.jira_site or DEMO_JIRA_SITE).lower()

    def jira_filter(self) -> str:
        """The extra JQL for this client's ticket search ("" when none)."""
        parts = []
        if self.jira_labels:
            parts.append("labels in (" + ", ".join(f'"{x}"' for x in self.jira_labels) + ")")
        if self.jira_jql:
            parts.append(f"({self.jira_jql})")
        return " AND ".join(parts)

    def odoo_key(self) -> str:
        """The secret, read from the env var the registry names (never stored in the file)."""
        return os.getenv(self.odoo_key_env, "")

    def log_path(self) -> str | None:
        if not self.logs_available:
            return None
        if self.log_file:
            p = Path(self.log_file)
            return str(p if p.is_absolute() else ROOT / p)
        return os.getenv("ODOO_LOG_FILE") or str(ROOT / "odoo" / "logs" / "odoo.log")


def registry_file() -> Path:
    """CLIENTS_FILE (D25; ERP_CLIENTS_FILE is the older name) or data/clients.yaml."""
    return Path(os.getenv("CLIENTS_FILE") or os.getenv("ERP_CLIENTS_FILE") or DEFAULT_FILE)


def _parse(entry: dict, where: str) -> Client:
    if not isinstance(entry, dict):
        raise ClientConfigError(f"{where}: each client must be a mapping")
    missing = [k for k in REQUIRED if entry.get(k) in (None, "")]
    if missing:
        raise ClientConfigError(f"{where}: missing {', '.join(missing)}")
    unknown = set(entry) - set(REQUIRED) - set(OPTIONAL)
    if unknown:
        raise ClientConfigError(f"{where}: unknown field(s) {', '.join(sorted(unknown))}")
    for k in entry:
        if k not in ("odoo_key_env", "odoo_fixer_key_env") and any(w in k.lower() for w in SECRET_WORDS):
            raise ClientConfigError(f"{where}: field '{k}' looks like a secret; name an env var instead")
    if entry["hosting"] not in HOSTING:
        raise ClientConfigError(f"{where}: hosting must be one of {', '.join(HOSTING)}")
    if not isinstance(entry["logs_available"], bool):
        raise ClientConfigError(f"{where}: logs_available must be true or false")
    for k in ("odoo_key_env", "odoo_fixer_key_env"):
        v = entry.get(k)
        if v is not None and (not str(v).replace("_", "").isalnum() or not str(v).isupper()):
            raise ClientConfigError(f"{where}: {k} must be an env var NAME like ODOO_API_KEY")
    if bool(entry.get("odoo_fixer_user")) != bool(entry.get("odoo_fixer_key_env")):
        raise ClientConfigError(f"{where}: odoo_fixer_user and odoo_fixer_key_env go together")
    site = entry.get("jira_site")
    if site is not None and not _SITE.match(str(site).lower()):
        raise ClientConfigError(f"{where}: jira_site must be a host name like yourcompany.atlassian.net")
    labels = entry.get("jira_labels")
    if labels is not None:
        if not isinstance(labels, list) or not 1 <= len(labels) <= 10 or not all(_LABEL.match(str(x)) for x in labels):
            raise ClientConfigError(f"{where}: jira_labels must be a list of 1 to 10 plain labels")
        entry = {**entry, "jira_labels": tuple(str(x) for x in labels)}
    jql = entry.get("jira_jql")
    if jql is not None and (not _JQL.match(str(jql)) or re.search(r"(?i)\border\s+by\b", str(jql))):
        raise ClientConfigError(f"{where}: jira_jql must be a plain condition (letters, quotes, = != ~ ( ), no ORDER BY)")
    for k in ("jira_trigger_status", "jira_review_status"):
        v = entry.get(k)
        if v is not None and (not isinstance(v, str) or not _STATUS.match(v) or v.strip().lower() == "done"):
            raise ClientConfigError(f"{where}: {k} must be a plain Jira status name (not Done)")
    rv = entry.get("jira_review_status")
    if rv and rv.strip().lower() == str(entry.get("jira_trigger_status") or LEGACY_TRIGGER).strip().lower():
        raise ClientConfigError(f"{where}: jira_review_status must differ from jira_trigger_status")
    return Client(**{k: entry[k] for k in REQUIRED}, **{k: entry.get(k) for k in OPTIONAL})


def load_clients(path: Path | None = None) -> dict[str, Client]:
    path = Path(path or registry_file())
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as e:
        raise ClientConfigError(f"cannot read client registry {path}: {e.strerror or e}") from None
    entries = data.get("clients") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ClientConfigError(f"{path}: expected a non-empty 'clients' list")
    clients: dict[str, Client] = {}
    for i, entry in enumerate(entries):
        c = _parse(entry, f"{path.name} client #{i + 1}")
        if c.id in clients:
            raise ClientConfigError(f"{path.name}: duplicate client id '{c.id}'")
        clients[c.id] = c
    keys = [c.jira_project_key for c in clients.values()]
    if len(keys) != len(set(keys)):
        raise ClientConfigError(f"{path.name}: a Jira project key is used by more than one client")
    return clients


def get_client(client_id: str, path: Path | None = None) -> Client:
    clients = load_clients(path)
    if client_id not in clients:
        raise UnknownClientError(f"unknown client '{client_id}'; known: {', '.join(sorted(clients))}")
    return clients[client_id]


def client_for_project(project_key: str, path: Path | None = None) -> Client:
    for c in load_clients(path).values():
        if c.jira_project_key.upper() == project_key.upper():
            return c
    raise UnknownClientError(f"no client is mapped to Jira project '{project_key}'")


def selected_client_id() -> str:
    return os.getenv("ERP_CLIENT") or DEFAULT_CLIENT


def selected_client() -> Client:
    return get_client(selected_client_id())
