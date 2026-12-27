"""Genie AI Agent routes: chat, streaming SSE with visible tool traces, and conversation history."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent.orchestrator import get_ai_provider, run_agent_turn, stream_agent_turn_sse  # noqa: E402
from ..core.database import get_db  # noqa: E402
from ..core.errors import NotFoundError  # noqa: E402
from ..models.entities import Conversation, ConversationMessage, User, UserProfile  # noqa: E402
from ..schemas.contracts import AgentChatRequest  # noqa: E402
from .deps import extract_bearer_token, get_current_user_and_profile  # noqa: E402

router = APIRouter(prefix="/api/agent", tags=["Genie AI Agent"])


@router.get("/info")
def agent_info() -> dict:
    p = get_ai_provider()
    return {"provider": p.name, "model_name": p.model_name, "streaming": True, "voice_supported": True, "hinglish_supported": True}


@router.post("/chat")
async def chat_sync(
    body: AgentChatRequest,
    authorization: str | None = Header(default=None),
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    token = extract_bearer_token(authorization)
    return await run_agent_turn(
        db=db,
        user=user,
        profile=profile,
        bearer_token=token,
        message=body.message,
        conversation_id=body.conversation_id,
        explicit_confirm=body.confirm_order,
        explicit_confirm_high_value=body.confirm_high_value,
        confirmation_id=body.confirmation_id,
        second_confirmation_id=body.second_confirmation_id,
    )


@router.post("/chat/stream")
async def chat_stream(
    body: AgentChatRequest,
    authorization: str | None = Header(default=None),
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
):
    user, profile = ctx
    token = extract_bearer_token(authorization)
    return StreamingResponse(
        stream_agent_turn_sse(
            db=db,
            user=user,
            profile=profile,
            bearer_token=token,
            message=body.message,
            conversation_id=body.conversation_id,
            explicit_confirm=body.confirm_order,
            explicit_confirm_high_value=body.confirm_high_value,
            confirmation_id=body.confirmation_id,
            second_confirmation_id=body.second_confirmation_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations")
def list_conversations(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    rows = db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(25).all()
    return {
        "conversations": [
            {"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()}
            for c in rows
        ]
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    conv = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conv:
        raise NotFoundError("Conversation not found.")
    msgs = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.created_at.asc())
        .all()
    )
    return {
        "id": conv.id,
        "title": conv.title,
        "messages": [
            {"id": m.id, "role": m.role, "content": m.content, "metadata": m.metadata_json, "created_at": m.created_at.isoformat()}
            for m in msgs
        ],
    }
