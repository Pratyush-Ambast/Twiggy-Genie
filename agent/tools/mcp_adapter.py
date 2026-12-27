"""MCP Tool Adapter executing the exact same 8 MCP tool handlers with sanitized tracing."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_DIR = REPO_ROOT / "services" / "mcp-server"
API_DIR = REPO_ROOT / "services" / "commerce-api"
for p in (str(MCP_DIR), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.security import redact_secrets  # noqa: E402
from tool_handlers import TOOL_REGISTRY  # noqa: E402


def _sanitize_args(args: dict[str, Any]) -> dict[str, Any]:
    clean = {}
    for k, v in args.items():
        if k.lower() in {"token", "authorization", "api_key", "password", "secret"}:
            clean[k] = "[REDACTED]"
        elif isinstance(v, str):
            clean[k] = redact_secrets(v)
        else:
            clean[k] = v
    return clean


def _summarize_result(tool_name: str, result: dict[str, Any]) -> str:
    if not result.get("ok"):
        return f"Blocked/Error ({result.get('error', 'ERROR')}): {result.get('message', 'Unknown error')}"
    if tool_name == "search_restaurants":
        names = [r["name"] for r in result.get("restaurants", [])[:3]]
        suffix = f" (e.g., {', '.join(names)})" if names else ""
        return f"Found {result.get('count', 0)} restaurants in {result.get('city', '')}{suffix}"
    if tool_name == "get_menu":
        rest = result.get("restaurant", {}).get("name", "")
        return f"Loaded {result.get('count', 0)} safe matching dishes from {rest}"
    if tool_name in {"add_to_cart", "update_cart_item", "remove_from_cart", "view_cart"}:
        cart = result.get("cart", {})
        return f"Cart: {cart.get('item_count', 0)} item(s), Total ₹{cart.get('total_amount', 0):.2f}"
    if tool_name == "preview_order":
        tot = result.get("cart", {}).get("total_amount", 0)
        hv = " [HIGH-VALUE CONFIRM NEEDED]" if result.get("requires_high_value_confirm") else ""
        return f"Preview ready (₹{tot:.2f}, id={result.get('confirmation_id', '')[:12]}...){hv}"
    if tool_name == "place_order":
        ord_d = result.get("order", {})
        return f"Order {ord_d.get('order_number', '')} placed! Status: {ord_d.get('status', '')}"
    if tool_name == "track_order":
        ord_d = result.get("order", {})
        return f"Order {ord_d.get('order_number', '')}: {ord_d.get('status', '')}"
    if tool_name == "cancel_order":
        ord_d = result.get("order", {})
        return f"Order {ord_d.get('order_number', '')} cancelled"
    return "Done"


class MCPToolExecutor:
    """Runs MCP tools for an authenticated user and records sanitized execution traces."""

    def __init__(self, bearer_token: str, db: Session | None = None):
        self._token = bearer_token
        self._db = db
        self.traces: list[dict[str, Any]] = []

    def call(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        fn = TOOL_REGISTRY.get(tool_name)
        if not fn:
            err = {"ok": False, "tool": tool_name, "error": "UNKNOWN_TOOL", "message": f"Tool '{tool_name}' is not allowed."}
            self.traces.append({
                "tool": tool_name,
                "args": _sanitize_args(kwargs),
                "status": "error",
                "duration_ms": 0.0,
                "summary": _summarize_result(tool_name, err),
            })
            return err

        start = time.perf_counter()
        try:
            result = fn(self._token, db=self._db, **kwargs)
        except TypeError as exc:
            result = {
                "ok": False,
                "tool": tool_name,
                "error": "INVALID_ARGUMENTS",
                "message": redact_secrets(f"Invalid arguments for '{tool_name}': {exc}"),
            }
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        self.traces.append({
            "tool": tool_name,
            "args": _sanitize_args(kwargs),
            "status": "ok" if result.get("ok") else "blocked",
            "duration_ms": elapsed_ms,
            "summary": redact_secrets(_summarize_result(tool_name, result)),
        })
        return result
