"""Genie Agent Orchestrator with conversation persistence and SSE streaming tool traces (Bonus G1)."""
from __future__ import annotations

import asyncio
import json
import re
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "services" / "commerce-api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.security import redact_secrets, utcnow  # noqa: E402
from app.models.entities import Conversation, ConversationMessage, User, UserProfile  # noqa: E402
from app.services.context_service import fetch_weather  # noqa: E402
from app.services.preference_service import get_or_create_preferences, serialize_preferences  # noqa: E402
from .providers.base import AIProvider  # noqa: E402
from .providers.gemini_provider import GeminiProvider  # noqa: E402
from .providers.mock_provider import MockDeterministicProvider  # noqa: E402
from .tools.mcp_adapter import MCPToolExecutor  # noqa: E402


def get_ai_provider() -> AIProvider:
    settings = get_settings()
    if settings.effective_ai_provider == "gemini":
        return GeminiProvider(api_key=settings.GEMINI_API_KEY, model_name=settings.GEMINI_MODEL)
    return MockDeterministicProvider()


def get_or_create_conversation(db: Session, user_id: str, conversation_id: str | None = None, title: str = "New order chat") -> Conversation:
    if conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user_id).first()
        if conv:
            return conv
    conv = Conversation(user_id=user_id, title=title[:120], context_json={})
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


_PLAIN_AFFIRMATIVES = {
    "yes", "yep", "yeah", "sure", "ok", "okay", "confirm", "confirmed",
    "haan", "ha", "go ahead", "place order", "place it", "proceed",
    "ok order", "kar do order", "confirm order", "yes confirm", "yes please",
}
_HIGH_VALUE_AFFIRMATIVES = ("high value", "high-value", "above 2000", "over 2000", "yes confirm high")


def _normalize_confirm_phrase(text: str) -> str:
    return re.sub(r"[^a-z0-9\s-]", "", text.strip().lower()).strip()


def _detect_implicit_confirmation(message: str, ctx: dict[str, Any]) -> tuple[bool, bool, str | None]:
    pending_id = ctx.get("pending_confirmation_id")
    if not pending_id:
        return False, False, None
    norm = _normalize_confirm_phrase(message)
    if norm in _PLAIN_AFFIRMATIVES:
        return True, False, pending_id
    if any(k in norm for k in _HIGH_VALUE_AFFIRMATIVES):
        return True, True, pending_id
    return False, False, None


async def run_agent_turn(
    *,
    db: Session,
    user: User,
    profile: UserProfile,
    bearer_token: str,
    message: str,
    conversation_id: str | None = None,
    explicit_confirm: bool = False,
    explicit_confirm_high_value: bool = False,
    confirmation_id: str | None = None,
    second_confirmation_id: str | None = None,
    provider_override: AIProvider | None = None,
) -> dict[str, Any]:
    conv = get_or_create_conversation(db, user.id, conversation_id, title=message[:60])

    # Persist user message
    db.add(ConversationMessage(conversation_id=conv.id, role="user", content=message, metadata_json={}))
    db.commit()

    history_rows = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.created_at.asc())
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in history_rows[:-1]]

    prefs = serialize_preferences(get_or_create_preferences(db, user.id))
    weather = await fetch_weather(profile.city)
    executor = MCPToolExecutor(bearer_token=bearer_token, db=db)
    provider = provider_override or get_ai_provider()

    profile_dict = {
        "diet": profile.diet,
        "allergens": profile.allergens or [],
        "city": profile.city,
        "default_budget": float(profile.default_budget) if profile.default_budget is not None else None,
        "language": profile.language,
    }

    conv_ctx = dict(conv.context_json or {})
    if not explicit_confirm:
        auto_confirm, auto_hv, auto_cid = _detect_implicit_confirmation(message, conv_ctx)
        if auto_confirm:
            explicit_confirm = True
            confirmation_id = confirmation_id or auto_cid
            if auto_hv:
                explicit_confirm_high_value = True
                second_confirmation_id = second_confirmation_id or conv_ctx.get("pending_second_confirmation_id")

    result = await provider.run_turn(
        user_message=message,
        profile=profile_dict,
        history=history,
        context=conv_ctx,
        executor=executor,
        preferences=prefs,
        weather=weather,
        explicit_confirm=explicit_confirm,
        explicit_confirm_high_value=explicit_confirm_high_value,
        confirmation_id=confirmation_id,
        second_confirmation_id=second_confirmation_id,
    )

    safe_text = redact_secrets(result.response_text)
    merged_ctx = dict(conv.context_json or {})
    merged_ctx.update(result.context_updates or {})
    conv.context_json = merged_ctx
    conv.updated_at = utcnow()

    db.add(ConversationMessage(
        conversation_id=conv.id,
        role="assistant",
        content=safe_text,
        metadata_json={
            "provider": result.provider,
            "model": result.model_name,
            "traces": result.traces,
            "confirmation_required": result.confirmation_required,
        },
    ))
    db.commit()

    return {
        "conversation_id": conv.id,
        "response": safe_text,
        "provider": result.provider,
        "model_name": result.model_name,
        "traces": result.traces,
        "cart": result.cart,
        "preview": result.preview,
        "order": result.order,
        "confirmation_required": result.confirmation_required,
        "requires_high_value_confirm": result.requires_high_value_confirm,
        "asks_clarifying_question": result.asks_clarifying_question,
        "refused_or_alternative": result.refused_or_alternative,
        "weather": weather,
        "tokens_used": result.tokens_used,
        "estimated_cost_usd": result.estimated_cost_usd,
        "retry_count": result.retry_count,
        "duplicate_calls_skipped": result.duplicate_calls_skipped,
        "loop_limit_hit": result.loop_limit_hit,
        "error_category": result.error_category,
    }


async def stream_agent_turn_sse(**kwargs: Any) -> AsyncGenerator[str, None]:
    """Stream tool traces, response chunks, cart updates, preview cards, and completion event."""
    try:
        outcome = await run_agent_turn(**kwargs)
        for trace in outcome["traces"]:
            yield f"event: tool_trace\ndata: {json.dumps(trace)}\n\n"
        if outcome.get("cart"):
            yield f"event: cart_update\ndata: {json.dumps(outcome['cart'])}\n\n"
        if outcome.get("preview"):
            yield f"event: preview\ndata: {json.dumps(outcome['preview'])}\n\n"
        if outcome.get("order"):
            yield f"event: order_update\ndata: {json.dumps(outcome['order'])}\n\n"

        # Stream assistant text in smooth incremental word chunks for live SSE UX
        words = outcome["response"].split(" ")
        chunk_size = 4
        for i in range(0, len(words), chunk_size):
            piece = " ".join(words[i : i + chunk_size])
            if i + chunk_size < len(words):
                piece += " "
            yield f"event: token\ndata: {json.dumps({'text': piece})}\n\n"
            await asyncio.sleep(0.015)

        yield f"event: done\ndata: {json.dumps({k: v for k, v in outcome.items() if k != 'response'})}\n\n"
    except Exception as exc:
        yield f"event: error\ndata: {json.dumps({'message': redact_secrets(str(exc))})}\n\n"
