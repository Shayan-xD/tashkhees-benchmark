"""MCP server "odoo-readonly". Run over stdio:  python -m mcp_server.server"""
import functools
import xmlrpc.client

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import logs, tools
from .clients import Client, selected_client
from .config import odoo_settings
from .odoo_client import ReadOnlyOdooClient, ReadOnlyViolation

server = MCPServer(
    "odoo-readonly",
    instructions=("Read-only diagnostic tools for an Odoo 17 test system. Tools never modify data. Fixes are "
                  "applied only by a separate executor after a human approves them, never through these tools."),
)
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True)

_client: ReadOnlyOdooClient | None = None
_erp: Client | None = None


def erp() -> Client:
    """The client ERP this server serves (ERP_CLIENT, see data/clients.yaml)."""
    global _erp
    if _erp is None:
        _erp = selected_client()
    return _erp


def client() -> ReadOnlyOdooClient:
    global _client
    if _client is None:
        _client = ReadOnlyOdooClient.from_env(odoo_settings(erp()))
    return _client


def readonly_tool(fn):
    """Register fn as a read-only tool; expected failures become short tool errors."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (tools.ToolInputError, ReadOnlyViolation) as e:
            raise ToolError(str(e)) from None
        except xmlrpc.client.Fault as e:
            raise ToolError(f"Odoo error: {tools._fault_text(e)}") from None
        except (ConnectionError, OSError) as e:
            raise ToolError(f"Odoo unreachable: {e}") from None
    return server.tool(annotations=READ_ONLY)(wrapper)


@readonly_tool
def get_scheduled_jobs(name_contains: str | None = None, only_inactive: bool = False,
                       limit: int = 15) -> dict:
    """List Odoo scheduled jobs (ir.cron), including disabled ones.

    Returns name, active, last_run, next_run (UTC), interval, and overdue
    (active but next_run already passed). Disabled jobs are listed first.
    A job that runs but fails still shows a recent last_run; check read_log.

    Args:
        name_contains: case-insensitive part of the job name, e.g. "sales".
        only_inactive: only return disabled jobs.
        limit: max jobs to return (capped at 30).
    """
    return tools.get_scheduled_jobs(client(), name_contains, only_inactive, limit)


@readonly_tool
def read_log(keyword: str | None = None, level: str | None = None, since: str | None = None,
             until: str | None = None, tail: int = 20) -> dict:
    """Read a short window of the Odoo server log (newest last). Never the whole file.

    Entries include their traceback, shortened to the first and last lines.
    Entries caused by this diagnostic account itself are hidden (hidden_own_entries).

    Args:
        keyword: case-insensitive text to match anywhere in an entry (incl. traceback).
        level: minimum level: DEBUG, INFO, WARNING, ERROR or CRITICAL. Use WARNING
            or ERROR to skip routine HTTP request lines.
        since: UTC start time, "YYYY-MM-DD" or "YYYY-MM-DD HH:MM".
        until: UTC end time, same format.
        tail: number of most recent matching entries (capped at 30).
    """
    if not erp().logs_available:
        return {"error": f"no log access for client '{erp().id}' (hosting: {erp().hosting}); "
                         "there is no log evidence for this ticket"}
    c = client()
    try:
        own_uid = c.uid()
    except (ConnectionError, OSError, xmlrpc.client.Error):
        own_uid = None  # Odoo down: still hide entries by login
    return logs.read_log(keyword, level, since, until, tail, path=erp().log_path(),
                         own_uid=own_uid, own_login=c.user)


@readonly_tool
def get_access_rules(model: str | None = None, user_login: str | None = None) -> dict:
    """Show who may see what: record rules (ir.rule) and access rights (ir.model.access).

    With user_login, also lists the user's groups and flags which rules apply to
    that user. Rules are sorted by last modification (most recent first).
    In Odoo, global rules are combined with AND; group rules for the same
    model are combined with OR.

    Args:
        model: technical model name, e.g. "sale.order", "sale.report", "account.move".
        user_login: login of the user who reported the problem, e.g. "demo".
    """
    return tools.get_access_rules(client(), model, user_login)


@readonly_tool
def get_settings() -> dict:
    """Company configuration: currency, default sales/purchase tax, tax rounding,
    fiscal year end, lock dates; plus the list of sales/purchase taxes."""
    return tools.get_settings(client())


@readonly_tool
def get_report_filters(model: str | None = None, user_login: str | None = None) -> dict:
    """Saved and default filters (ir.filters) on list/report views.

    A default filter is applied automatically when the user opens that view.

    Args:
        model: e.g. "sale.report" (Sales Analysis), "account.invoice.report", "sale.order".
        user_login: return that user's own filters plus shared ones.
    """
    return tools.get_report_filters(client(), model, user_login)


@readonly_tool
def search_records(model: str, filters: list | None = None, fields: list[str] | None = None,
                   limit: int = 10, order: str | None = None, include_archived: bool = False) -> dict:
    """Search records of an allowed model, with field filters. Returns total count and a few rows.

    Results show what the read-only diagnostic account can see, NOT what the user who
    reported the ticket sees: that user's record rules and groups may hide records.
    Use get_access_rules / get_report_filters to check a specific user's view.
    For saved or default filters (ir.filters) use get_report_filters, not this tool.
    In filters, a dotted path (partner_id.name) works only through relational fields.
    Linked fields already return their name as "Name [id]": in fields, request
    partner_id, never partner_id.name. An empty value shows as "none".

    Allowed models include: sale.order, sale.order.line, sale.report, account.move,
    account.move.line, account.payment, account.tax, product.template, product.product,
    res.partner, res.users, res.groups, ir.cron, ir.rule, ir.filters, ir.logging,
    mail.mail (queued/failed e-mails, no body), ir.mail_server (no credentials), pos.category.

    Args:
        model: technical model name.
        filters: list of [field, operator, value], ANDed, e.g.
            [["partner_id.name", "ilike", "azure"], ["state", "=", "posted"]].
            Operators: = != > >= < <= like ilike in "not in". Dates as "YYYY-MM-DD".
        fields: fields to return (max 10). Sensible defaults per model if omitted.
        limit: max rows (capped at 25).
        order: e.g. "date_order desc".
        include_archived: also return archived (inactive) records.
    """
    return tools.search_records(client(), model, filters, fields, limit, order, include_archived)


@readonly_tool
def get_unreconciled_payments(partner: str | None = None, limit: int = 10) -> dict:
    """Posted payments not reconciled with any invoice, each with the partner's
    open (unpaid/partial) invoices and whether the amounts match.

    Args:
        partner: part of the partner name, e.g. "azure".
        limit: max payments (capped at 25).
    """
    return tools.get_unreconciled_payments(client(), partner, limit)


if __name__ == "__main__":
    server.run()
