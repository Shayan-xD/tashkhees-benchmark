"""MCP toolbox: runs the odoo-readonly MCP server over stdio for one client ERP and
exposes its tools to the LLM in OpenAI function-calling format."""
import json
import logging
import os
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import StdioServerParameters
from mcp.client import Client

from mcp_server.clients import Client as ErpClient, get_client, selected_client_id

ROOT = Path(__file__).resolve().parent.parent
MAX_RESULT_CHARS = 6000  # backstop; the tools already trim their output
MAX_DESCRIPTION_CHARS = 1600  # backstop only: no tool description may reach it (tests/test_clients.py)
TRANSPORT_FAILURE = "tool call failed:"  # prefix for MCP transport errors (infrastructure)
LOG_TOOLS = {"read_log"}
log = logging.getLogger("agent.toolbox")


FIXER_ENV_PREFIX = "ODOO_FIXER_"  # the fixer key (D14) never reaches the MCP server or the model


def mcp_env() -> dict:
    """The environment for the MCP subprocess: everything except the fixer user's settings."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(FIXER_ENV_PREFIX)}


class MCPToolBox:
    def __init__(self, client_id: str | None = None):
        self.erp: ErpClient = get_client(client_id or selected_client_id())  # fails fast if unknown
        self._stack = AsyncExitStack()
        self._client = None
        self._tools = []
        self.start_seconds: float | None = None  # time to start the MCP server and list its tools

    async def __aenter__(self):
        t0 = time.perf_counter()
        env = {**mcp_env(), "ERP_CLIENT": self.erp.id}  # the server connects to this client's Odoo
        params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"],
                                       cwd=str(ROOT), env=env)
        self._client = await self._stack.enter_async_context(Client(params))
        self._tools = [t for t in (await self._client.list_tools()).tools
                       if self.erp.logs_available or t.name not in LOG_TOOLS]
        self.start_seconds = round(time.perf_counter() - t0, 2)
        log.info("MCP toolbox for client %s started in %.2fs", self.erp.id, self.start_seconds)
        return self

    async def __aexit__(self, *exc):
        await self._stack.aclose()

    def openai_tools(self) -> list[dict]:
        return [{"type": "function", "function": {
            "name": t.name, "description": (t.description or "")[:MAX_DESCRIPTION_CHARS],
            "parameters": t.input_schema if hasattr(t, "input_schema") else t.inputSchema,
        }} for t in self._tools]

    async def call(self, name: str, args: dict) -> tuple[str, bool]:
        """Returns (text, ok). Never raises for tool-level failures."""
        try:
            res = await self._client.call_tool(name, args)
        except Exception as e:  # protocol/transport errors
            return f"{TRANSPORT_FAILURE} {type(e).__name__}: {str(e)[:300]}", False
        text = "\n".join(getattr(c, "text", "") for c in res.content) or json.dumps(
            getattr(res, "structured_content", None))
        try:  # compact JSON: fewer tokens than the server's pretty-printed form
            text = json.dumps(json.loads(text), ensure_ascii=False, separators=(", ", ": "))
        except ValueError:
            pass
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...[truncated]"
        return text, not res.is_error
