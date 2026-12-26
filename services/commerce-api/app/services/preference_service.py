"""Preference Memory service (Bonus G2): learn from orders, inspect, edit, and delete."""
from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.orm import Session, joinedload

from ..core.security import utcnow
from ..models.entities import Dish, Order, PreferenceHistory, Restaurant, UserPreference


def get_or_create_preferences(db: Session, user_id: str) -> UserPreference:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if not pref:
        pref = UserPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def serialize_preferences(pref: UserPreference) -> dict[str, Any]:
    return {
        "user_id": pref.user_id,
        "favourite_restaurants": pref.favourite_restaurants or [],
        "frequent_dishes": pref.frequent_dishes or [],
        "preferred_cuisines": pref.preferred_cuisines or [],
        "spice_preference": pref.spice_preference,
        "average_spend": float(pref.average_spend or 0),
        "common_modifications": pref.common_modifications or [],
        "order_patterns": pref.order_patterns or {},
        "total_orders_analyzed": int(pref.total_orders_analyzed or 0),
        "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
    }


def update_preferences_from_order(db: Session, user_id: str, order_id: str) -> dict[str, Any]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.restaurant))
        .filter(Order.user_id == user_id, Order.status != "CANCELLED")
        .order_by(Order.created_at.desc())
        .all()
    )
    pref = get_or_create_preferences(db, user_id)
    if not orders:
        return serialize_preferences(pref)

    rest_counter: Counter[str] = Counter()
    rest_names: dict[str, str] = {}
    cuisine_counter: Counter[str] = Counter()
    dish_counter: Counter[str] = Counter()
    dish_names: dict[str, str] = {}
    spice_values: list[int] = []
    weekday_counter: Counter[str] = Counter()

    for o in orders:
        rest_counter[o.restaurant_id] += 1
        if o.restaurant:
            rest_names[o.restaurant_id] = o.restaurant.name
            cuisine_counter[o.restaurant.cuisine] += 1
        weekday = "weekend" if o.created_at.weekday() >= 5 else "weekday"
        weekday_counter[weekday] += 1
        for it in o.items:
            dish_counter[it.dish_id] += it.quantity
            dish_names[it.dish_id] = it.dish_name
            dish = db.query(Dish).filter(Dish.id == it.dish_id).first()
            if dish:
                spice_values.append(int(dish.spice_level))

    pref.favourite_restaurants = [
        {"restaurant_id": rid, "name": rest_names.get(rid, rid), "order_count": cnt}
        for rid, cnt in rest_counter.most_common(5)
    ]
    pref.frequent_dishes = [
        {"dish_id": did, "name": dish_names.get(did, did), "times_ordered": cnt}
        for did, cnt in dish_counter.most_common(8)
    ]
    pref.preferred_cuisines = [c for c, _ in cuisine_counter.most_common(4)]
    pref.spice_preference = round(sum(spice_values) / len(spice_values)) if spice_values else pref.spice_preference
    pref.average_spend = round(sum(float(o.total_amount) for o in orders) / len(orders), 2)
    pref.order_patterns = {
        "weekend_orders": weekday_counter.get("weekend", 0),
        "weekday_orders": weekday_counter.get("weekday", 0),
        "last_order_id": orders[0].id,
        "last_restaurant_id": orders[0].restaurant_id,
        "last_restaurant_name": rest_names.get(orders[0].restaurant_id, ""),
    }
    pref.total_orders_analyzed = len(orders)
    pref.updated_at = utcnow()

    db.add(PreferenceHistory(
        user_id=user_id,
        event_type="learned_from_order",
        payload={"order_id": order_id, "total_orders": len(orders)},
    ))
    db.commit()
    db.refresh(pref)
    return serialize_preferences(pref)


def edit_preferences(
    db: Session,
    user_id: str,
    preferred_cuisines: list[str] | None = None,
    spice_preference: int | None = None,
    common_modifications: list[str] | None = None,
) -> dict[str, Any]:
    pref = get_or_create_preferences(db, user_id)
    changes: dict[str, Any] = {}
    if preferred_cuisines is not None:
        pref.preferred_cuisines = preferred_cuisines[:8]
        changes["preferred_cuisines"] = pref.preferred_cuisines
    if spice_preference is not None:
        pref.spice_preference = spice_preference
        changes["spice_preference"] = spice_preference
    if common_modifications is not None:
        pref.common_modifications = common_modifications[:10]
        changes["common_modifications"] = pref.common_modifications
    pref.updated_at = utcnow()
    db.add(PreferenceHistory(user_id=user_id, event_type="manual_edit", payload=changes))
    db.commit()
    db.refresh(pref)
    return serialize_preferences(pref)


def delete_preferences(db: Session, user_id: str) -> dict[str, Any]:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if pref:
        db.delete(pref)
    db.query(PreferenceHistory).filter(PreferenceHistory.user_id == user_id).delete()
    db.commit()
    return {"deleted": True, "user_id": user_id}
