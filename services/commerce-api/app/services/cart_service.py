"""Cart service with server-side price recalculation and strict guardrail validation."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, joinedload

from ..core.constants import (
    BASE_DELIVERY_FEE_INR,
    FREE_DELIVERY_THRESHOLD_INR,
    GST_RATE,
    HIGH_VALUE_ORDER_THRESHOLD_INR,
    get_city_center,
)
from ..core.errors import ConflictError, NotFoundError
from ..core.security import hash_snapshot, utcnow
from ..models.entities import Cart, CartItem, Dish, Restaurant, UserAddress, UserProfile
from .eta import estimate_delivery_eta
from .guardrails import safe_dish_allergen_summary, validate_budget, validate_delivery_zone, validate_dish_for_profile


def get_or_create_cart(db: Session, user_id: str) -> Cart:
    cart = (
        db.query(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant))
        .filter(Cart.user_id == user_id)
        .first()
    )
    if not cart:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def get_delivery_location(db: Session, user_id: str, profile: UserProfile, address_id: str | None = None) -> dict[str, Any]:
    addr: UserAddress | None = None
    if address_id:
        addr = db.query(UserAddress).filter(UserAddress.id == address_id, UserAddress.user_id == user_id).first()
    if not addr:
        addr = (
            db.query(UserAddress)
            .filter(UserAddress.user_id == user_id, UserAddress.is_default.is_(True))
            .first()
        )
    if not addr:
        addr = db.query(UserAddress).filter(UserAddress.user_id == user_id).first()
    if addr:
        return {
            "address_id": addr.id,
            "label": addr.label,
            "address_line": addr.address_line,
            "city": addr.city,
            "lat": float(addr.lat),
            "lng": float(addr.lng),
        }
    lat, lng = get_city_center(profile.city)
    return {
        "address_id": None,
        "label": f"{profile.city} Center",
        "address_line": f"Central {profile.city}, India",
        "city": profile.city,
        "lat": lat,
        "lng": lng,
    }


def calculate_totals(subtotal: float) -> dict[str, float]:
    subtotal_r = round(max(0.0, float(subtotal)), 2)
    tax_r = round(subtotal_r * GST_RATE, 2)
    delivery_r = 0.0 if subtotal_r == 0.0 or subtotal_r >= FREE_DELIVERY_THRESHOLD_INR else BASE_DELIVERY_FEE_INR
    total_r = round(subtotal_r + tax_r + delivery_r, 2)
    return {
        "subtotal": subtotal_r,
        "tax_amount": tax_r,
        "gst_rate": GST_RATE,
        "delivery_fee": delivery_r,
        "free_delivery_threshold": FREE_DELIVERY_THRESHOLD_INR,
        "total_amount": total_r,
    }


def serialize_cart(db: Session, user_id: str, profile: UserProfile, address_id: str | None = None) -> dict[str, Any]:
    cart = get_or_create_cart(db, user_id)
    restaurant: Restaurant | None = None
    if cart.restaurant_id:
        restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()

    items_out: list[dict[str, Any]] = []
    subtotal = 0.0
    max_prep = 15
    for ci in sorted(cart.items, key=lambda x: x.created_at):
        dish = ci.dish or db.query(Dish).filter(Dish.id == ci.dish_id).first()
        if not dish:
            continue
        unit_price = float(dish.price)  # always recalculate from live DB price
        line_total = round(unit_price * ci.quantity, 2)
        subtotal += line_total
        max_prep = max(max_prep, int(dish.prep_minutes))
        allergen_meta = safe_dish_allergen_summary(dish)
        items_out.append({
            "cart_item_id": ci.id,
            "dish_id": dish.id,
            "name": dish.name,
            "restaurant_id": dish.restaurant_id,
            "veg_type": dish.veg_type,
            "jain_friendly": bool(dish.jain_friendly),
            "spice_level": int(dish.spice_level),
            "prep_minutes": int(dish.prep_minutes),
            "quantity": int(ci.quantity),
            "unit_price": unit_price,
            "line_total": line_total,
            "is_available": bool(dish.is_available),
            **allergen_meta,
        })

    totals = calculate_totals(subtotal)
    location = get_delivery_location(db, user_id, profile, address_id or cart.delivery_address_id)
    eta_info = None
    if restaurant and items_out:
        eta_info = estimate_delivery_eta(
            restaurant.lat, restaurant.lng, location["lat"], location["lng"], prep_minutes=max_prep
        )

    budget_limit = float(profile.default_budget) if profile.default_budget is not None else None
    budget_info = validate_budget(totals["total_amount"], budget_limit, enforce=False)

    snapshot_parts = [
        restaurant.id if restaurant else "",
        str(location.get("address_id") or location.get("address_line")),
        f"{totals['total_amount']:.2f}",
        "|".join(f"{i['dish_id']}:{i['quantity']}:{i['unit_price']:.2f}" for i in sorted(items_out, key=lambda x: x["dish_id"])),
    ]
    cart_hash = hash_snapshot("::".join(snapshot_parts))

    return {
        "cart_id": cart.id,
        "user_id": user_id,
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "is_open": bool(restaurant.is_open),
            "open_hours": restaurant.open_hours,
            "rating": float(restaurant.rating),
        } if restaurant else None,
        "items": items_out,
        "item_count": sum(i["quantity"] for i in items_out),
        **totals,
        "eta": eta_info,
        "delivery_address": location,
        "budget": budget_info,
        "high_value_order": totals["total_amount"] > HIGH_VALUE_ORDER_THRESHOLD_INR,
        "cart_snapshot_hash": cart_hash,
    }


def add_item_to_cart(
    db: Session,
    user_id: str,
    profile: UserProfile,
    dish_id: str,
    quantity: int = 1,
    replace_restaurant: bool = False,
) -> dict[str, Any]:
    if quantity < 1 or quantity > 50:
        raise ConflictError("Quantity must be between 1 and 50.")

    dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == dish_id).first()
    if not dish:
        raise NotFoundError(f"Dish '{dish_id}' not found.", code="DISH_NOT_FOUND")

    # Enforce restaurant open, dish availability, diet, Jain, and allergen guardrails
    validate_dish_for_profile(dish, profile, check_restaurant_open=True)

    # Enforce delivery zone (block cross-city / > 25 km orders)
    if dish.restaurant is not None:
        loc = get_delivery_location(db, user_id, profile)
        validate_delivery_zone(dish.restaurant, loc["lat"], loc["lng"])

    cart = get_or_create_cart(db, user_id)
    if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id and cart.items:
        if not replace_restaurant:
            raise ConflictError(
                f"Your cart has items from {cart.restaurant_id}. Clear cart or set replace_restaurant=true to switch to {dish.restaurant_id}.",
                code="DIFFERENT_RESTAURANT",
                details={"current_restaurant_id": cart.restaurant_id, "requested_restaurant_id": dish.restaurant_id},
            )
        for existing in list(cart.items):
            db.delete(existing)
        db.flush()

    cart.restaurant_id = dish.restaurant_id
    cart.updated_at = utcnow()

    existing_item = next((ci for ci in cart.items if ci.dish_id == dish.id), None)
    if existing_item:
        new_qty = existing_item.quantity + quantity
        if new_qty > 50:
            raise ConflictError("Maximum quantity per dish in cart is 50.")
        existing_item.quantity = new_qty
        existing_item.unit_price_snapshot = float(dish.price)
        existing_item.updated_at = utcnow()
    else:
        ci = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=quantity,
            unit_price_snapshot=float(dish.price),
        )
        db.add(ci)

    db.commit()
    db.expire_all()
    return serialize_cart(db, user_id, profile)


def update_cart_item(db: Session, user_id: str, profile: UserProfile, dish_id: str, quantity: int) -> dict[str, Any]:
    cart = get_or_create_cart(db, user_id)
    item = next((ci for ci in cart.items if ci.dish_id == dish_id), None)
    if not item:
        raise NotFoundError(f"Dish '{dish_id}' is not in your cart.", code="CART_ITEM_NOT_FOUND")

    if quantity <= 0:
        db.delete(item)
        db.flush()
        remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
        if remaining == 0:
            cart.restaurant_id = None
    else:
        dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == dish_id).first()
        if not dish:
            raise NotFoundError(f"Dish '{dish_id}' not found.")
        validate_dish_for_profile(dish, profile, check_restaurant_open=True)
        item.quantity = quantity
        item.unit_price_snapshot = float(dish.price)
        item.updated_at = utcnow()

    cart.updated_at = utcnow()
    db.commit()
    db.expire_all()
    return serialize_cart(db, user_id, profile)


def remove_cart_item(db: Session, user_id: str, profile: UserProfile, dish_id: str) -> dict[str, Any]:
    return update_cart_item(db, user_id, profile, dish_id, quantity=0)


def clear_cart(db: Session, user_id: str, profile: UserProfile) -> dict[str, Any]:
    cart = get_or_create_cart(db, user_id)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.updated_at = utcnow()
    db.commit()
    db.expire_all()
    return serialize_cart(db, user_id, profile)
