"""Orders, confirmation preview, tracking, simulator, cancellation, and live SSE streaming routes."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models.entities import User, UserProfile
from ..schemas.contracts import (
    AdvanceOrderRequest,
    CancelOrderRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
)
from ..services.cart_service import add_item_to_cart
from ..services.order_service import (
    advance_order_status,
    cancel_order,
    get_order_for_user,
    list_user_orders,
    order_event_hub,
    place_order,
    preview_order,
    serialize_order,
    track_order,
)
from .deps import get_current_user_and_profile, resolve_user_from_token

router = APIRouter(prefix="/api/orders", tags=["Orders & Tracking"])


@router.post("/preview")
def preview_current_order(
    body: PreviewOrderRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return preview_order(
        db,
        user.id,
        profile,
        address_id=body.address_id,
        max_budget=body.max_budget,
        enforce_budget=body.enforce_budget,
        notes=body.notes,
    )


@router.post("")
def create_order(
    body: PlaceOrderRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return place_order(
        db,
        user.id,
        profile,
        confirmation_id=body.confirmation_id,
        confirm_high_value=body.confirm_high_value,
        second_confirmation_id=body.second_confirmation_id,
        idempotency_key=body.idempotency_key,
        notes=body.notes,
    )


@router.get("")
def get_orders(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    orders = list_user_orders(db, user.id)
    return {"count": len(orders), "orders": orders}


@router.get("/{order_id}")
def get_order(
    order_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return track_order(db, user.id, order_id)


@router.post("/{order_id}/cancel")
def cancel_user_order(
    order_id: str,
    body: CancelOrderRequest = CancelOrderRequest(),
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return cancel_order(db, user.id, order_id, reason=body.reason)


@router.post("/{order_id}/simulate-next")
def simulate_next_step(
    order_id: str,
    body: AdvanceOrderRequest = AdvanceOrderRequest(),
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return advance_order_status(db, user.id, order_id, target_status=body.target_status, note=body.note)


@router.post("/{order_id}/reorder")
def reorder_previous_order(
    order_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    order = get_order_for_user(db, user.id, order_id)
    cart_result = None
    for idx, item in enumerate(order.items):
        cart_result = add_item_to_cart(
            db,
            user.id,
            profile,
            dish_id=item.dish_id,
            quantity=item.quantity,
            replace_restaurant=(idx == 0),
        )
    return {"reordered_from": order.order_number, "cart": cart_result}


@router.get("/{order_id}/stream")
async def stream_order_tracking(
    order_id: str,
    request: Request,
    token: str | None = Query(default=None, description="Optional query token for browser EventSource"),
    db: Session = Depends(get_db),
):
    """Live order tracking SSE endpoint with initial snapshot + reconnect support (Bonus G3)."""
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        raw_token = auth_header.split(" ", 1)[1].strip()
    elif token:
        raw_token = token
    else:
        raw_token = ""

    user, _ = resolve_user_from_token(db, raw_token)
    order = get_order_for_user(db, user.id, order_id)
    canonical_id = order.id
    initial_payload = {"event": "snapshot", "order": serialize_order(order)}

    async def event_gen():
        queue = order_event_hub.subscribe(canonical_id)
        try:
            yield f"event: snapshot\ndata: {json.dumps(initial_payload)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: status_update\ndata: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            order_event_hub.unsubscribe(canonical_id, queue)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
