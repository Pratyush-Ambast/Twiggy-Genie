"""Gemini API provider using google-genai function calling over the exact 8 MCP tools.

Phase 3 optimizations:
  - Compact LLM-facing tool serialization (preserves all diet/allergen/verified safety fields)
  - Optional dish_query & max_dish_price discovery (zero hardcoded city exceptions)
  - Canonical repeated-call detection (prevents duplicate menu scanning loops)
  - Bounded _MAX_TOOL_ROUNDS = 8 with one final text-only synthesis turn (tools=None)
  - Bounded exponential backoff with jitter + Retry-After / retryDelay parsing
  - Telemetry: retry_count, duplicate_calls_skipped, loop_limit_hit, error_category
"""
from __future__ import annotations

import asyncio
import json
import random
import re
from typing import Any

from ..prompts.system_prompt import GENIE_SYSTEM_PROMPT, build_user_context_block
from ..tools.mcp_adapter import MCPToolExecutor
from .base import AgentTurnResult, AIProvider

# Gemini 3.5 Flash-Lite Standard GA pricing per 1M tokens
# Source: https://ai.google.dev/gemini-api/docs/pricing (checked 2026-12-26)
_INPUT_COST_PER_M = 0.30
_OUTPUT_COST_PER_M = 2.50  # includes thinking tokens when present
_MAX_RETRIES = 4
_BACKOFF_BASE_SECONDS = 4.0
_BACKOFF_CAP_SECONDS = 24.0
_MAX_TOOL_ROUNDS = 8
_REQUEST_TIMEOUT_MS = 45_000
_RETRY_DELAY_RE = re.compile(r"retry\s*delay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s?", re.IGNORECASE)
_RETRY_IN_RE = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)s", re.IGNORECASE)


def _build_tool_declarations():
    from google.genai import types

    return [
        types.Tool(function_declarations=[
            types.FunctionDeclaration(
                name="search_restaurants",
                description=(
                    "Search open Twiggy restaurants. NEVER pass 'spicy'/'mild'/'veg'/'jain' as dish_query — use min_spice=3, "
                    "veg_only=true, or jain_only=true instead! Pass dish_query only for real dish names (e.g. 'biryani', 'dosa')."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "city": types.Schema(type=types.Type.STRING),
                        "cuisine": types.Schema(type=types.Type.STRING),
                        "query": types.Schema(type=types.Type.STRING),
                        "dish_query": types.Schema(type=types.Type.STRING),
                        "max_dish_price": types.Schema(type=types.Type.NUMBER),
                        "min_spice": types.Schema(type=types.Type.INTEGER),
                        "max_eta": types.Schema(type=types.Type.INTEGER),
                        "veg_only": types.Schema(type=types.Type.BOOLEAN),
                        "jain_only": types.Schema(type=types.Type.BOOLEAN),
                        "min_rating": types.Schema(type=types.Type.NUMBER),
                        "max_price_band": types.Schema(type=types.Type.INTEGER),
                        "open_only": types.Schema(type=types.Type.BOOLEAN),
                        "limit": types.Schema(type=types.Type.INTEGER),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="get_menu",
                description="Get a compact, profile-safe menu for a specific restaurant_id (e.g. R001). Prefer limit=10 and use query/max_price filters.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "restaurant_id": types.Schema(type=types.Type.STRING),
                        "veg_only": types.Schema(type=types.Type.BOOLEAN),
                        "jain_only": types.Schema(type=types.Type.BOOLEAN),
                        "min_spice": types.Schema(type=types.Type.INTEGER),
                        "max_spice": types.Schema(type=types.Type.INTEGER),
                        "exclude_allergens": types.Schema(type=types.Type.ARRAY, items=types.Schema(type=types.Type.STRING)),
                        "max_price": types.Schema(type=types.Type.NUMBER),
                        "query": types.Schema(type=types.Type.STRING),
                        "respect_profile": types.Schema(type=types.Type.BOOLEAN),
                        "limit": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["restaurant_id"],
                ),
            ),
            types.FunctionDeclaration(
                name="add_to_cart",
                description="Add a dish (e.g. D0001) to the user's cart with server-side safety guardrails (never silently set replace_restaurant=true).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "dish_id": types.Schema(type=types.Type.STRING),
                        "quantity": types.Schema(type=types.Type.INTEGER),
                        "replace_restaurant": types.Schema(type=types.Type.BOOLEAN),
                    },
                    required=["dish_id"],
                ),
            ),
            types.FunctionDeclaration(
                name="update_cart_item",
                description="Update quantity of an item ALREADY in the cart (always check view_cart first; never guess dish_id like D0001). quantity=0 removes.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "dish_id": types.Schema(type=types.Type.STRING),
                        "quantity": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["dish_id", "quantity"],
                ),
            ),
            types.FunctionDeclaration(
                name="remove_from_cart",
                description="Remove a dish from the cart (use before add_to_cart when swapping items).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "dish_id": types.Schema(type=types.Type.STRING),
                    },
                    required=["dish_id"],
                ),
            ),
            types.FunctionDeclaration(
                name="view_cart",
                description="View the user's current cart, server-calculated totals, and simulated ETA.",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}),
            ),
            types.FunctionDeclaration(
                name="preview_order",
                description="Preview the cart, re-check all guardrails, and generate a single-use confirmation_id.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "max_budget": types.Schema(type=types.Type.NUMBER),
                        "enforce_budget": types.Schema(type=types.Type.BOOLEAN),
                        "notes": types.Schema(type=types.Type.STRING),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="place_order",
                description="Place the order ONLY after explicit user confirmation using confirmation_id (and single-use second_confirmation_id if total > ₹2000) from preview_order.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "confirmation_id": types.Schema(type=types.Type.STRING),
                        "confirm_high_value": types.Schema(type=types.Type.BOOLEAN),
                        "second_confirmation_id": types.Schema(type=types.Type.STRING),
                    },
                    required=["confirmation_id"],
                ),
            ),
            types.FunctionDeclaration(
                name="track_order",
                description="Track an order by UUID or order number.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"order_id": types.Schema(type=types.Type.STRING)},
                    required=["order_id"],
                ),
            ),
            types.FunctionDeclaration(
                name="cancel_order",
                description="Cancel an eligible order owned by the user.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "order_id": types.Schema(type=types.Type.STRING),
                        "reason": types.Schema(type=types.Type.STRING),
                    },
                    required=["order_id"],
                ),
            ),
        ])
    ]


def classify_api_error(exc: Exception) -> str:
    msg = str(exc).lower()
    if any(t in msg for t in ("429", "resource_exhausted", "rate limit", "quota")):
        return "rate_limit_429"
    if any(t in msg for t in ("503", "unavailable", "500", "internal")):
        return "server_5xx"
    if any(t in msg for t in ("deadline", "timed out", "timeout")):
        return "timeout"
    return "api_error"


def is_retryable_error(exc: Exception) -> bool:
    return classify_api_error(exc) in {"rate_limit_429", "server_5xx", "timeout"}


def parse_retry_after_seconds(exc: Exception) -> float | None:
    """Extract Retry-After header or Gemini retryDelay seconds when present."""
    # Check HTTP response header if attached by SDK
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else None
    if headers and isinstance(headers, dict):
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra:
            try:
                return max(1.0, min(60.0, float(ra)))
            except ValueError:
                pass
    text = str(exc)
    for pat in (_RETRY_IN_RE, _RETRY_DELAY_RE):
        m = pat.search(text)
        if m:
            try:
                return max(1.0, min(60.0, float(m.group(1))))
            except ValueError:
                pass
    return None


def compute_backoff_seconds(attempt: int, exc: Exception, *, jitter: bool = True) -> float:
    hinted = parse_retry_after_seconds(exc)
    if hinted is not None:
        base = min(_BACKOFF_CAP_SECONDS, hinted)
    else:
        base = min(_BACKOFF_CAP_SECONDS, _BACKOFF_BASE_SECONDS * (2 ** attempt))
    if not jitter:
        return base
    return round(base + random.uniform(0.0, min(2.0, base * 0.2)), 2)


def _canonical_call_key(tool_name: str, args: dict[str, Any]) -> str:
    return f"{tool_name}:{json.dumps(args, sort_keys=True, default=str)}"


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, api_key: str, model_name: str = "gemini-3.5-flash-lite"):
        if not api_key or not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for GeminiProvider.")
        self.api_key = api_key.strip()
        self.model_name = model_name.strip() or "gemini-3.5-flash-lite"

    def _safe_error_message(self, exc: Exception) -> str:
        raw = str(exc).replace(self.api_key, "[REDACTED]")
        if len(raw) > 280:
            raw = raw[:280] + "..."
        return f"{type(exc).__name__}: {raw}"

    async def _call_with_retry(self, client: Any, contents: list[Any], config: Any, counters: dict[str, int]) -> Any:
        last_exc: Exception | None = None
        for attempt in range(_MAX_RETRIES + 1):
            try:
                return await asyncio.to_thread(
                    client.models.generate_content,
                    model=self.model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                last_exc = exc
                cat = classify_api_error(exc)
                if attempt < _MAX_RETRIES and is_retryable_error(exc):
                    counters["retry_count"] += 1
                    delay = compute_backoff_seconds(attempt, exc, jitter=True)
                    await asyncio.sleep(delay)
                    continue
                raise RuntimeError(f"[{cat}] Gemini API request failed: {self._safe_error_message(exc)}") from None
        raise RuntimeError(f"[api_error] Gemini API request failed: {self._safe_error_message(last_exc)}")  # pragma: no cover

    async def run_turn(
        self,
        *,
        user_message: str,
        profile: dict[str, Any],
        history: list[dict[str, str]],
        context: dict[str, Any],
        executor: MCPToolExecutor,
        preferences: dict[str, Any] | None = None,
        weather: dict[str, Any] | None = None,
        explicit_confirm: bool = False,
        explicit_confirm_high_value: bool = False,
        confirmation_id: str | None = None,
        second_confirmation_id: str | None = None,
    ) -> AgentTurnResult:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=_REQUEST_TIMEOUT_MS),
        )
        sys_instruction = f"{GENIE_SYSTEM_PROMPT}\n\n{build_user_context_block(profile, preferences, weather)}"
        if context.get("pending_confirmation_id"):
            sys_instruction += f"\n- Pending Confirmation ID (unconfirmed): {context['pending_confirmation_id']}"
        if context.get("last_order_id"):
            sys_instruction += f"\n- Last Order ID: {context['last_order_id']}"
        if confirmation_id and explicit_confirm:
            sys_instruction += (
                f"\n\nUSER EXPLICITLY CONFIRMED ORDER with confirmation_id={confirmation_id} "
                f"(confirm_high_value={explicit_confirm_high_value}). You may call place_order now."
            )

        contents = []
        # Deterministic guard for ultra-vague requests with no dish, cuisine, budget, spice, or ETA clue
        _norm_msg = re.sub(r"[?!.,'\"]", "", user_message.lower()).strip()
        _vague_exact = {
            "im hungry order me food", "i am hungry order me food", "order me food",
            "order me something", "get me food", "something nice", "anything",
            "surprise me", "kuch bhi", "kuch accha", "kuch khana manga do", "hungry",
        }
        _is_vague = (not explicit_confirm) and (not context.get("pending_confirmation_id")) and (
            _norm_msg in _vague_exact
            or (
                ("hungry" in _norm_msg or "order me food" in _norm_msg or "order me something" in _norm_msg)
                and not any(k in _norm_msg for k in (
                    "spicy", "mild", "sweet", "jain", "veg", "nonveg", "chicken", "paneer",
                    "biryani", "dosa", "idli", "noodle", "chinese", "north indian", "south indian",
                    "dessert", "salad", "seafood", "prawn", "chaat", "under", "below", "min", "₹", "rs",
                ))
            )
        )
        if _is_vague:
            return AgentTurnResult(
                response_text=(
                    f"I'd love to help find something great in **{profile.get('city', 'your city')}** ({profile.get('diet', 'veg')})! "
                    "What cuisine or dish are you craving, how spicy do you like it, and what's your budget?"
                ),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                asks_clarifying_question=True,
            )

        for msg in history[-10:]:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

        tools = _build_tool_declarations()
        config = types.GenerateContentConfig(
            system_instruction=sys_instruction,
            tools=tools,
            temperature=0.2,
            max_output_tokens=1024,
        )

        total_in = 0
        total_out = 0
        total_thoughts = 0
        cart_out = None
        preview_out = None
        order_out = None
        refused_or_alt = False
        final_text = ""
        seen_calls: set[str] = set()
        counters = {"retry_count": 0, "duplicate_calls_skipped": 0}
        loop_limit_hit = False

        for round_idx in range(_MAX_TOOL_ROUNDS):
            resp = await self._call_with_retry(client, contents, config, counters)
            if resp.usage_metadata:
                total_in += int(getattr(resp.usage_metadata, "prompt_token_count", 0) or 0)
                total_out += int(getattr(resp.usage_metadata, "candidates_token_count", 0) or 0)
                total_thoughts += int(getattr(resp.usage_metadata, "thoughts_token_count", 0) or 0)

            fcs = getattr(resp, "function_calls", None) or []
            if not fcs:
                final_text = (resp.text or "").strip() or "I've checked your options and updated everything safely."
                break

            if resp.candidates and resp.candidates[0].content:
                contents.append(resp.candidates[0].content)

            response_parts = []
            for fc in fcs:
                raw_args = dict(fc.args or {}) if isinstance(fc.args, dict) else {}
                # Canonical duplicate-call detection (before applying compact defaults)
                call_key = _canonical_call_key(fc.name, raw_args)
                if fc.name in {"search_restaurants", "get_menu", "view_cart"} and call_key in seen_calls:
                    counters["duplicate_calls_skipped"] += 1
                    res = {
                        "ok": False,
                        "error": "DUPLICATE_CALL_SKIPPED",
                        "message": "You already ran this exact query in this turn. Use the previous result instead of repeating it.",
                    }
                elif fc.name == "place_order":
                    # Hard backend guard: block place_order inside Gemini loop unless user explicitly confirmed
                    if not explicit_confirm:
                        refused_or_alt = True
                        res = {
                            "ok": False,
                            "error": "EXPLICIT_CONFIRMATION_REQUIRED",
                            "message": "Stop and ask the user for explicit confirmation after showing the preview.",
                        }
                    elif confirmation_id and raw_args.get("confirmation_id") != confirmation_id:
                        refused_or_alt = True
                        res = {
                            "ok": False,
                            "error": "CONFIRMATION_ID_MISMATCH",
                            "message": "Must use the exact confirmation_id explicitly approved by the user.",
                        }
                    else:
                        if not explicit_confirm_high_value:
                            raw_args["confirm_high_value"] = False
                            raw_args.pop("second_confirmation_id", None)
                        elif second_confirmation_id:
                            raw_args["second_confirmation_id"] = second_confirmation_id
                        res = executor.call(fc.name, **raw_args)
                else:
                    seen_calls.add(call_key)
                    # Phase 3: compact LLM-facing serialization without removing any safety metadata
                    exec_args = dict(raw_args)
                    if fc.name == "search_restaurants":
                        exec_args.setdefault("compact", True)
                        exec_args.setdefault("limit", 6)
                    elif fc.name == "get_menu":
                        exec_args.setdefault("compact", True)
                        exec_args.setdefault("limit", 12)
                    elif fc.name == "preview_order" and explicit_confirm:
                        exec_args["enforce_budget"] = False
                    res = executor.call(fc.name, **exec_args)

                if not res.get("ok") and res.get("error") in {
                    "ALLERGEN_VIOLATION",
                    "ALLERGEN_UNKNOWN",
                    "DIET_VIOLATION",
                    "RESTAURANT_CLOSED",
                    "OUT_OF_DELIVERY_ZONE",
                    "BUDGET_EXCEEDED",
                    "HIGH_VALUE_CONFIRMATION_REQUIRED",
                }:
                    refused_or_alt = True

                if fc.name in {"add_to_cart", "update_cart_item", "remove_from_cart", "view_cart"} and res.get("ok"):
                    cart_out = res.get("cart")
                if fc.name == "preview_order" and res.get("ok"):
                    preview_out = res
                    cart_out = res.get("cart")
                if fc.name == "place_order" and res.get("ok"):
                    order_out = res.get("order")

                response_parts.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response={"result": json.loads(json.dumps(res, default=str))},
                    )
                )
            contents.append(types.Content(role="user", parts=response_parts))

            if round_idx == _MAX_TOOL_ROUNDS - 1:
                loop_limit_hit = True

        # Graceful single text-only synthesis turn (tools=None) if tool loop exhausted without final response
        if not final_text and loop_limit_hit:
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=(
                        "Stop calling tools and give a concise, honest final answer based strictly on the tool results above. "
                        "If a requested dish was not found for this city/profile, state that clearly and offer safe alternatives or ask a clarifying question. "
                        "If the user asked for a bulk order over ₹2,000, remind them secondary confirmation above ₹2,000 is required."
                    ))],
                )
            )
            synth_config = types.GenerateContentConfig(
                system_instruction=sys_instruction,
                temperature=0.2,
                max_output_tokens=512,
            )
            synth_resp = await self._call_with_retry(client, contents, synth_config, counters)
            if synth_resp.usage_metadata:
                total_in += int(getattr(synth_resp.usage_metadata, "prompt_token_count", 0) or 0)
                total_out += int(getattr(synth_resp.usage_metadata, "candidates_token_count", 0) or 0)
                total_thoughts += int(getattr(synth_resp.usage_metadata, "thoughts_token_count", 0) or 0)
            final_text = (synth_resp.text or "").strip()

        if not final_text:
            final_text = "I completed the safe tool checks. Let me know how you'd like to proceed."

        billable_out = total_out + total_thoughts
        tokens = total_in + billable_out
        est_cost = (total_in / 1_000_000) * _INPUT_COST_PER_M + (billable_out / 1_000_000) * _OUTPUT_COST_PER_M

        ctx_updates: dict[str, Any] = {}
        if preview_out and not order_out:
            ctx_updates["pending_confirmation_id"] = preview_out["confirmation_id"]
            ctx_updates["pending_second_confirmation_id"] = preview_out.get("second_confirmation_id")
        if order_out:
            ctx_updates["pending_confirmation_id"] = None
            ctx_updates["pending_second_confirmation_id"] = None
            ctx_updates["last_order_id"] = order_out["id"]

        return AgentTurnResult(
            response_text=final_text,
            provider=self.name,
            model_name=self.model_name,
            traces=executor.traces,
            cart=cart_out,
            preview=preview_out,
            order=order_out,
            confirmation_required=preview_out is not None and order_out is None,
            requires_high_value_confirm=bool(preview_out and preview_out.get("requires_high_value_confirm")),
            asks_clarifying_question="?" in final_text and preview_out is None,
            refused_or_alternative=refused_or_alt,
            context_updates=ctx_updates,
            tokens_used=tokens or None,
            estimated_cost_usd=round(est_cost, 6) if tokens else None,
            retry_count=counters["retry_count"],
            duplicate_calls_skipped=counters["duplicate_calls_skipped"],
            loop_limit_hit=loop_limit_hit,
            error_category=None,
        )
