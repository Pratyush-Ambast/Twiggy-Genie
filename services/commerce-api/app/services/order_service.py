"""Transactional order service: preview_order, atomic place_order, tracking, cancellation, simulator, SSE hub."""
from __future__ import annotations

import asyncio
import json
import secrets
from collections import defaultdict
from datetime import timedelta
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from ..core.config import get_settings
from ..core.constants import HIGH_VALUE_ORDER_THRESHOLD_INR, ORDER_SEQUENCE, ORDER_TRANSITIONS
from ..core.errors import ConflictError, ForbiddenError, GuardrailError, NotFoundError
from ..core.security import ensure_utc, generate_confirmation_id, generate_order_number, utcnow
from ..models.entities import (
    Cart,
    CartItem,
    DeliveryTracking,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    UserProfile,
)
from .cart_service import get_or_create_cart, serialize_cart
from .guardrails import validate_budget, validate_delivery_zone, validate_dish_for_profile, validate_restaurant_open
from .preference_service import update_preferences_from_order

STATUS_PROGRESS = {
    "PLACED": 15,
    "ACCEPTED": 35,
    "PREPARING": 60,
    "OUT_FOR_DELIVERY": 85,
    "DELIVERED": 100,
    "CANCELLED": 0,
}

STATUS_DRIVERS = ["Rohan K.", "Priya S.", "Arjun M.", "Karthik R.", "Ananya N."]


class OrderEventHub:
    """In-process pub/sub hub for live order tracking SSE streams (Bonus G3)."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, order_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=50)
        self._subscribers[order_id].add(q)
        return q

    def unsubscribe(self, order_id: str, q: asyncio.Queue) -> None:
        subs = self._subscribers.get(order_id)
        if subs:
            subs.discard(q)
            if not subs:
                del self._subscribers[order_id]

    def publish(self, order_id: str, payload: dict[str, Any]) -> None:
        subs = list(self._subscribers.get(order_id, ()))
        for q in subs:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    pass


order_event_hub = OrderEventHub()


def _format_summary(
    cart_data: dict[str, Any],
    confirmation_id: str,
    expires_at_iso: str,
    requires_hv: bool,
    second_confirmation_id: str | None = None,
) -> str:
    rest = cart_data["restaurant"]
    lines = [f"Order Preview from {rest['name']} ({rest['city']})"]
    for item in cart_data["items"]:
        tag = "Jain" if item["jain_friendly"] else item["veg_type"]
        lines.append(f"- {item['quantity']}x {item['name']} [{tag}] = ₹{item['line_total']:.2f}")
    lines.append(f"Subtotal: ₹{cart_data['subtotal']:.2f}")
    lines.append(f"GST (5%): ₹{cart_data['tax_amount']:.2f}")
    lines.append(f"Delivery Fee: ₹{cart_data['delivery_fee']:.2f}")
    lines.append(f"Total: ₹{cart_data['total_amount']:.2f}")
    if cart_data.get("eta"):
        eta = cart_data["eta"]
        lines.append(
            f"Estimated Delivery: ~{eta['eta_minutes']} min (simulated: {eta['prep_minutes']}m prep + {eta['travel_minutes']}m travel, {eta['distance_km']} km)"
        )
    lines.append(f"Deliver to: {cart_data['delivery_address']['address_line']}")
    if requires_hv:
        lines.append(
            f"HIGH-VALUE CONFIRMATION REQUIRED: Total exceeds ₹{HIGH_VALUE_ORDER_THRESHOLD_INR:.0f}. "
            f"Single-use second_confirmation_id: {second_confirmation_id}"
        )
    lines.append(f"Confirmation ID: {confirmation_id} (expires {expires_at_iso})")
    return "\n".join(lines)


def preview_order(
    db: Session,
    user_id: str,
    profile: UserProfile,
    address_id: str | None = None,
    max_budget: float | None = None,
    enforce_budget: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    cart = get_or_create_cart(db, user_id)
    if not cart.items:
        raise ConflictError("Your cart is empty. Add at least one dish before previewing an order.", code="EMPTY_CART")

    cart_data = serialize_cart(db, user_id, profile, address_id=address_id)
    if not cart_data["restaurant"]:
        raise ConflictError("Cart restaurant is missing.", code="INVALID_CART")

    restaurant = db.query(Restaurant).filter(Restaurant.id == cart_data["restaurant"]["id"]).first()
    if not restaurant:
        raise NotFoundError("Restaurant not found.")
    validate_restaurant_open(restaurant)
    validate_delivery_zone(restaurant, cart_data["delivery_address"]["lat"], cart_data["delivery_address"]["lng"])

    # Re-validate every single dish for availability, diet, Jain, and allergens
    for ci in cart.items:
        dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == ci.dish_id).first()
        if not dish:
            raise NotFoundError(f"Dish '{ci.dish_id}' no longer exists.")
        validate_dish_for_profile(dish, profile, check_restaurant_open=True)

    budget_limit = max_budget if max_budget is not None else (float(profile.default_budget) if profile.default_budget is not None else None)
    budget_check = validate_budget(cart_data["total_amount"], budget_limit, enforce=enforce_budget)
    requires_hv = bool(budget_check["requires_high_value_confirm"])

    settings = get_settings()
    now = utcnow()
    expires_at = now + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
    conf_id = generate_confirmation_id()
    second_conf_id = f"cnf2_{secrets.token_hex(16)}" if requires_hv else None

    confirmation = OrderConfirmation(
        confirmation_id=conf_id,
        user_id=user_id,
        cart_id=cart.id,
        restaurant_id=restaurant.id,
        cart_snapshot_hash=cart_data["cart_snapshot_hash"],
        snapshot_json={
            "cart": cart_data,
            "notes": notes,
            "budget_check": budget_check,
            "second_confirmation_id": second_conf_id,
            "second_confirmation_consumed": False,
        },
        expected_total=cart_data["total_amount"],
        requires_high_value_confirm=requires_hv,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    summary = _format_summary(cart_data, conf_id, expires_at.isoformat(), requires_hv, second_conf_id)
    return {
        "confirmation_id": conf_id,
        "second_confirmation_id": second_conf_id,
        "expires_at": expires_at.isoformat(),
        "ttl_seconds": settings.CONFIRMATION_TTL_SECONDS,
        "requires_high_value_confirm": requires_hv,
        "high_value_threshold": HIGH_VALUE_ORDER_THRESHOLD_INR,
        "budget": budget_check,
        "summary": summary,
        "cart": cart_data,
        "notes": notes,
    }


def serialize_order(order: Order) -> dict[str, Any]:
    rest_name = order.restaurant.name if order.restaurant else order.restaurant_id
    rest_city = order.restaurant.city if order.restaurant else ""
    tracking_data = None
    if order.tracking:
        t = order.tracking
        tracking_data = {
            "current_status": t.current_status,
            "remaining_minutes": t.remaining_minutes,
            "driver_name": t.driver_name,
            "current_lat": t.current_lat,
            "current_lng": t.current_lng,
            "progress_percent": t.progress_percent,
            "estimated_delivery_at": t.estimated_delivery_at.isoformat() if t.estimated_delivery_at else None,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }
    return {
        "id": order.id,
        "order_number": order.order_number,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": rest_name,
        "restaurant_city": rest_city,
        "group_order_id": order.group_order_id,
        "confirmation_id": order.confirmation_id,
        "status": order.status,
        "subtotal": float(order.subtotal),
        "tax_amount": float(order.tax_amount),
        "delivery_fee": float(order.delivery_fee),
        "total_amount": float(order.total_amount),
        "eta_minutes": int(order.eta_minutes),
        "eta_is_simulated": bool(order.eta_is_simulated),
        "distance_km": float(order.distance_km),
        "delivery_address": order.delivery_address,
        "delivery_lat": float(order.delivery_lat),
        "delivery_lng": float(order.delivery_lng),
        "notes": order.notes,
        "cancellation_reason": order.cancellation_reason,
        "items": [
            {
                "id": it.id,
                "dish_id": it.dish_id,
                "dish_name": it.dish_name,
                "veg_type": it.veg_type,
                "jain_friendly": bool(it.jain_friendly),
                "allergens": it.allergens or [],
                "quantity": int(it.quantity),
                "unit_price": float(it.unit_price),
                "line_total": float(it.line_total),
            }
            for it in order.items
        ],
        "status_history": [
            {
                "status": h.status,
                "note": h.note,
                "actor": h.actor,
                "created_at": h.created_at.isoformat(),
            }
            for h in sorted(order.status_history, key=lambda x: x.created_at)
        ],
        "tracking": tracking_data,
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
    }


def place_order(
    db: Session,
    user_id: str,
    profile: UserProfile,
    confirmation_id: str,
    confirm_high_value: bool = False,
    second_confirmation_id: str | None = None,
    idempotency_key: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    if not confirmation_id or not confirmation_id.startswith("cnf_"):
        raise GuardrailError("A valid confirmation_id from preview_order is required.", code="INVALID_CONFIRMATION")

    # Idempotency check
    if idempotency_key:
        existing = (
            db.query(Order)
            .options(joinedload(Order.items), joinedload(Order.status_history), joinedload(Order.tracking), joinedload(Order.restaurant))
            .filter(Order.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            if existing.user_id != user_id:
                raise ForbiddenError("Idempotency key belongs to another user.")
            return serialize_order(existing)

    # Fetch confirmation and lock row on Postgres
    q = db.query(OrderConfirmation).filter(OrderConfirmation.confirmation_id == confirmation_id)
    if db.bind and db.bind.dialect.name == "postgresql":
        q = q.with_for_update()
    conf = q.first()

    if not conf:
        raise NotFoundError("Confirmation ID not found. Call preview_order first.", code="CONFIRMATION_NOT_FOUND")
    if conf.user_id != user_id:
        raise ForbiddenError("Confirmation ID does not belong to the authenticated user.", code="CONFIRMATION_USER_MISMATCH")
    if conf.consumed_at is not None:
        raise ConflictError("Confirmation ID has already been used (replay rejected).", code="CONFIRMATION_ALREADY_USED")

    now = utcnow()
    expires_at = ensure_utc(conf.expires_at)
    if expires_at and now > expires_at:
        raise ConflictError("Confirmation ID has expired. Call preview_order again.", code="CONFIRMATION_EXPIRED")

    if bool(conf.requires_high_value_confirm):
        snap = dict(conf.snapshot_json or {}) if isinstance(conf.snapshot_json, dict) else {}
        expected_second = snap.get("second_confirmation_id")
        already_used = bool(snap.get("second_confirmation_consumed"))
        if not second_confirmation_id:
            raise GuardrailError(
                f"Order exceeds ₹{HIGH_VALUE_ORDER_THRESHOLD_INR:.0f}. Pass the server-issued single-use second_confirmation_id from preview_order (confirm_high_value boolean alone is not accepted).",
                code="HIGH_VALUE_CONFIRMATION_REQUIRED",
                details={"expected_total": float(conf.expected_total), "threshold": HIGH_VALUE_ORDER_THRESHOLD_INR, "requires_second_token": True},
            )
        if not expected_second or already_used or not secrets.compare_digest(str(second_confirmation_id), str(expected_second)):
            raise GuardrailError(
                "Invalid or already-consumed second_confirmation_id for high-value order.",
                code="INVALID_SECOND_CONFIRMATION",
                details={"expected_total": float(conf.expected_total), "threshold": HIGH_VALUE_ORDER_THRESHOLD_INR},
            )

    # Re-validate live cart state against confirmation snapshot
    cart = get_or_create_cart(db, user_id)
    if not cart.items:
        raise ConflictError("Cart is empty; confirmation cannot be applied.", code="EMPTY_CART")

    saved_addr_id = (
        conf.snapshot_json.get("cart", {}).get("delivery_address", {}).get("address_id")
        if isinstance(conf.snapshot_json, dict)
        else None
    )
    live_cart = serialize_cart(db, user_id, profile, address_id=saved_addr_id)
    if live_cart["cart_snapshot_hash"] != conf.cart_snapshot_hash:
        raise ConflictError(
            "Your cart or delivery details changed after preview. Call preview_order to generate a fresh confirmation ID.",
            code="CART_MODIFIED_AFTER_PREVIEW",
        )
    if abs(float(live_cart["total_amount"]) - float(conf.expected_total)) > 0.01:
        raise ConflictError("Price changed after preview. Call preview_order again.", code="PRICE_CHANGED")

    restaurant = db.query(Restaurant).filter(Restaurant.id == live_cart["restaurant"]["id"]).first()
    if not restaurant:
        raise NotFoundError("Restaurant not found.")
    validate_restaurant_open(restaurant)
    validate_delivery_zone(restaurant, live_cart["delivery_address"]["lat"], live_cart["delivery_address"]["lng"])

    # Re-validate every dish for diet, Jain, allergen, availability
    dish_map: dict[str, Dish] = {}
    for ci in cart.items:
        dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == ci.dish_id).first()
        if not dish:
            raise NotFoundError(f"Dish '{ci.dish_id}' is no longer available.")
        validate_dish_for_profile(dish, profile, check_restaurant_open=True)
        dish_map[dish.id] = dish

    # Atomic conditional UPDATE to guarantee single-use even under concurrent SQLite/Postgres requests
    updated_snap = dict(conf.snapshot_json or {}) if isinstance(conf.snapshot_json, dict) else {}
    if bool(conf.requires_high_value_confirm):
        updated_snap["second_confirmation_consumed"] = True
    res = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_id == confirmation_id,
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.consumed_at.is_(None),
        )
        .values(consumed_at=now, snapshot_json=updated_snap)
    )
    if res.rowcount != 1:
        db.rollback()
        raise ConflictError("Confirmation ID was already consumed by another request.", code="CONFIRMATION_ALREADY_USED")

    eta_info = live_cart.get("eta") or {"eta_minutes": 25, "distance_km": 2.0, "eta_is_simulated": True}
    addr = live_cart["delivery_address"]
    order_number = generate_order_number()

    order = Order(
        order_number=order_number,
        user_id=user_id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation_id,
        idempotency_key=idempotency_key,
        status="PLACED",
        subtotal=live_cart["subtotal"],
        tax_amount=live_cart["tax_amount"],
        delivery_fee=live_cart["delivery_fee"],
        total_amount=live_cart["total_amount"],
        eta_minutes=int(eta_info["eta_minutes"]),
        eta_is_simulated=True,
        distance_km=float(eta_info["distance_km"]),
        delivery_address=addr["address_line"],
        delivery_lat=float(addr["lat"]),
        delivery_lng=float(addr["lng"]),
        notes=notes or conf.snapshot_json.get("notes", ""),
    )
    db.add(order)
    db.flush()

    for item in live_cart["items"]:
        dish = dish_map[item["dish_id"]]
        db.add(OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            dish_name=dish.name,
            veg_type=dish.veg_type,
            jain_friendly=bool(dish.jain_friendly),
            allergens=dish.allergens or [],
            quantity=item["quantity"],
            unit_price=float(dish.price),
            line_total=float(item["line_total"]),
        ))

    db.add(OrderStatusHistory(
        order_id=order.id,
        status="PLACED",
        note=f"Order placed with confirmed token {confirmation_id[:12]}...",
        actor=user_id,
    ))

    driver = STATUS_DRIVERS[hash(order.id) % len(STATUS_DRIVERS)]
    db.add(DeliveryTracking(
        order_id=order.id,
        current_status="PLACED",
        remaining_minutes=int(eta_info["eta_minutes"]),
        driver_name=driver,
        current_lat=restaurant.lat,
        current_lng=restaurant.lng,
        progress_percent=STATUS_PROGRESS["PLACED"],
        estimated_delivery_at=now + timedelta(minutes=int(eta_info["eta_minutes"])),
    ))

    # Link confirmation to order & clear cart
    conf.order_id = order.id
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    cart.updated_at = now

    db.commit()

    # Update preference memory (Bonus G2) best-effort
    try:
        update_preferences_from_order(db, user_id, order.id)
    except Exception:
        pass

    fresh = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.status_history), joinedload(Order.tracking), joinedload(Order.restaurant))
        .filter(Order.id == order.id)
        .first()
    )
    serialized = serialize_order(fresh)
    order_event_hub.publish(order.id, {"event": "status_update", "order": serialized})
    return serialized


def list_user_orders(db: Session, user_id: str) -> list[dict[str, Any]]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.status_history), joinedload(Order.tracking), joinedload(Order.restaurant))
        .filter(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [serialize_order(o) for o in orders]


def get_order_for_user(db: Session, user_id: str, order_id: str) -> Order:
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.status_history), joinedload(Order.tracking), joinedload(Order.restaurant))
        .filter((Order.id == order_id) | (Order.order_number == order_id))
        .first()
    )
    if not order:
        raise NotFoundError(f"Order '{order_id}' not found.", code="ORDER_NOT_FOUND")
    if order.user_id != user_id:
        raise ForbiddenError("You are not authorized to access this order.", code="ORDER_FORBIDDEN")
    return order


def track_order(db: Session, user_id: str, order_id: str) -> dict[str, Any]:
    return serialize_order(get_order_for_user(db, user_id, order_id))


def cancel_order(db: Session, user_id: str, order_id: str, reason: str = "Cancelled by user") -> dict[str, Any]:
    order = get_order_for_user(db, user_id, order_id)
    allowed = ORDER_TRANSITIONS.get(order.status, [])
    if "CANCELLED" not in allowed:
        raise ConflictError(
            f"Order in status '{order.status}' can no longer be cancelled.",
            code="INVALID_STATE_TRANSITION",
        )
    now = utcnow()
    order.status = "CANCELLED"
    order.cancellation_reason = reason
    order.updated_at = now
    db.add(OrderStatusHistory(order_id=order.id, status="CANCELLED", note=reason, actor=user_id))
    if order.tracking:
        order.tracking.current_status = "CANCELLED"
        order.tracking.remaining_minutes = 0
        order.tracking.progress_percent = 0
        order.tracking.updated_at = now
    db.commit()
    db.expire_all()
    refreshed = serialize_order(get_order_for_user(db, user_id, order.id))
    order_event_hub.publish(order.id, {"event": "status_update", "order": refreshed})
    return refreshed


def advance_order_status(
    db: Session,
    user_id: str,
    order_id: str,
    target_status: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    """Order simulator advancing PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    order = get_order_for_user(db, user_id, order_id)
    if order.status in {"DELIVERED", "CANCELLED"}:
        raise ConflictError(f"Order is already in terminal state '{order.status}'.", code="ORDER_TERMINAL")

    if target_status:
        next_status = target_status.upper()
        if next_status not in ORDER_TRANSITIONS.get(order.status, []):
            raise ConflictError(
                f"Cannot transition from '{order.status}' to '{next_status}'. Allowed: {ORDER_TRANSITIONS.get(order.status, [])}",
                code="INVALID_STATE_TRANSITION",
            )
    else:
        idx = ORDER_SEQUENCE.index(order.status)
        next_status = ORDER_SEQUENCE[idx + 1]

    now = utcnow()
    order.status = next_status
    order.updated_at = now
    db.add(OrderStatusHistory(
        order_id=order.id,
        status=next_status,
        note=note or f"Status updated to {next_status.replace('_', ' ').title()}",
        actor="simulator",
    ))

    if order.tracking:
        pct = STATUS_PROGRESS.get(next_status, 0)
        rem = max(0, round(order.eta_minutes * (1 - pct / 100)))
        if next_status == "DELIVERED":
            rem = 0
        # Interpolate simulated rider coordinates between restaurant & delivery
        ratio = pct / 100.0
        rest = order.restaurant
        order.tracking.current_status = next_status
        order.tracking.progress_percent = pct
        order.tracking.remaining_minutes = rem
        if rest:
            order.tracking.current_lat = rest.lat + (order.delivery_lat - rest.lat) * ratio
            order.tracking.current_lng = rest.lng + (order.delivery_lng - rest.lng) * ratio
        order.tracking.updated_at = now

    db.commit()
    db.expire_all()
    refreshed = serialize_order(get_order_for_user(db, user_id, order.id))
    order_event_hub.publish(order.id, {"event": "status_update", "order": refreshed})
    return refreshed
