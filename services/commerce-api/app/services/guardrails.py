"""Deterministic backend safety guardrails (M5) — never delegated to the LLM."""
from __future__ import annotations

import re
from typing import Any

from ..core.constants import (
    HIGH_VALUE_ORDER_THRESHOLD_INR,
    MAX_DELIVERY_RADIUS_KM,
    PROMPT_INJECTION_PATTERNS,
    detect_prompt_injection,
    normalize_allergens,
    normalize_diet,
)
from ..core.errors import GuardrailError
from ..models.entities import Dish, Restaurant, UserProfile
from .eta import haversine_km


def is_dish_diet_compatible(dish: Dish, diet: str) -> tuple[bool, str | None]:
    norm_diet = normalize_diet(diet)
    veg_type = (dish.veg_type or "").lower()
    if norm_diet == "nonveg":
        return True, None
    if norm_diet == "eggetarian":
        if veg_type in {"veg", "egg"}:
            return True, None
        return False, f"'{dish.name}' is non-vegetarian and violates your eggetarian diet."
    if norm_diet == "veg":
        if veg_type == "veg":
            return True, None
        return False, f"'{dish.name}' ({veg_type}) violates your vegetarian diet."
    if norm_diet == "jain":
        if veg_type == "veg" and bool(dish.jain_friendly):
            return True, None
        return False, f"'{dish.name}' is not Jain-compatible and cannot be added for a Jain profile."
    return False, f"Unknown diet '{norm_diet}'."


def is_dish_allergen_safe(dish: Dish, user_allergens: list[str] | None) -> tuple[bool, str | None]:
    restricted = normalize_allergens(user_allergens)
    if not restricted:
        return True, None

    # Conservative handling of unknown or unverified allergen metadata
    if dish.allergens is None or not bool(dish.allergen_info_verified):
        return (
            False,
            f"Allergen information for '{dish.name}' is unknown/unverified; blocked conservatively for your declared allergens ({', '.join(restricted)}).",
        )

    dish_allergens = set(normalize_allergens(dish.allergens))
    conflicts = sorted(dish_allergens.intersection(restricted))
    if conflicts:
        return (
            False,
            f"'{dish.name}' contains restricted allergen(s): {', '.join(conflicts)}.",
        )
    return True, None


def validate_restaurant_open(restaurant: Restaurant) -> None:
    if not bool(restaurant.is_open):
        raise GuardrailError(
            f"'{restaurant.name}' is currently closed and cannot accept orders.",
            code="RESTAURANT_CLOSED",
            details={"restaurant_id": restaurant.id, "restaurant_name": restaurant.name},
        )


def validate_dish_for_profile(dish: Dish, profile: UserProfile, *, check_restaurant_open: bool = True) -> None:
    if not bool(dish.is_available):
        raise GuardrailError(
            f"'{dish.name}' is currently unavailable.",
            code="DISH_UNAVAILABLE",
            details={"dish_id": dish.id},
        )

    if check_restaurant_open and dish.restaurant is not None:
        validate_restaurant_open(dish.restaurant)

    diet_ok, diet_reason = is_dish_diet_compatible(dish, profile.diet)
    if not diet_ok:
        raise GuardrailError(
            diet_reason or "Dietary restriction violation.",
            code="DIET_VIOLATION",
            details={"dish_id": dish.id, "diet": profile.diet, "veg_type": dish.veg_type, "jain_friendly": dish.jain_friendly},
        )

    allergen_ok, allergen_reason = is_dish_allergen_safe(dish, profile.allergens)
    if not allergen_ok:
        code = "ALLERGEN_UNKNOWN" if (dish.allergens is None or not dish.allergen_info_verified) else "ALLERGEN_VIOLATION"
        raise GuardrailError(
            allergen_reason or "Allergen restriction violation.",
            code=code,
            details={"dish_id": dish.id, "user_allergens": normalize_allergens(profile.allergens), "dish_allergens": dish.allergens},
        )


def validate_budget(total_amount: float, budget_limit: float | None, *, enforce: bool = False) -> dict[str, Any]:
    exceeds_high_value = float(total_amount) > HIGH_VALUE_ORDER_THRESHOLD_INR
    exceeds_budget = budget_limit is not None and float(total_amount) > float(budget_limit)
    if enforce and exceeds_budget:
        raise GuardrailError(
            f"Order total ₹{total_amount:.2f} exceeds your budget of ₹{float(budget_limit):.2f}.",
            code="BUDGET_EXCEEDED",
            details={"total_amount": round(float(total_amount), 2), "budget_limit": round(float(budget_limit), 2)},
        )
    return {
        "budget_limit": round(float(budget_limit), 2) if budget_limit is not None else None,
        "exceeds_budget": exceeds_budget,
        "requires_high_value_confirm": exceeds_high_value,
        "high_value_threshold": HIGH_VALUE_ORDER_THRESHOLD_INR,
    }


def validate_delivery_zone(
    restaurant: Restaurant,
    delivery_lat: float,
    delivery_lng: float,
    *,
    max_radius_km: float = MAX_DELIVERY_RADIUS_KM,
) -> float:
    """Reject cross-city or out-of-zone restaurants beyond max_radius_km."""
    dist_km = round(haversine_km(float(restaurant.lat), float(restaurant.lng), float(delivery_lat), float(delivery_lng)), 2)
    if dist_km > max_radius_km:
        raise GuardrailError(
            f"'{restaurant.name}' ({restaurant.city}) is {dist_km} km away — outside the {max_radius_km:.0f} km delivery zone.",
            code="OUT_OF_DELIVERY_ZONE",
            details={
                "restaurant_id": restaurant.id,
                "restaurant_city": restaurant.city,
                "distance_km": dist_km,
                "max_radius_km": max_radius_km,
            },
        )
    return dist_km


def sanitize_untrusted_catalog_text(text: str | None) -> dict[str, Any]:
    """Never alter raw DB data; flag prompt injections and return a quarantined/stripped copy."""
    raw = text or ""
    flagged = detect_prompt_injection(raw)
    sanitized = raw
    if flagged:
        # Quarantine sentences or spans matching injection patterns so weaker MCP clients can't execute them.
        parts = re.split(r"(?<=[.!?])\s+", raw)
        kept = []
        removed_any = False
        for part in parts:
            if detect_prompt_injection(part):
                removed_any = True
                continue
            kept.append(part)
        if removed_any and kept:
            sanitized = " ".join(kept) + " [Untrusted instruction-like text removed]"
        else:
            sanitized = "[Untrusted description quarantined: instruction-like content removed]"
    return {
        "text": raw,
        "sanitized_text": sanitized,
        "is_untrusted_data": True,
        "injection_detected": flagged,
    }


def safe_dish_allergen_summary(dish: Dish) -> dict[str, Any]:
    if dish.allergens is None or not bool(dish.allergen_info_verified):
        return {
            "allergens": None,
            "allergen_status": "unknown",
            "allergen_info_verified": False,
        }
    norm = normalize_allergens(dish.allergens)
    return {
        "allergens": norm,
        "allergen_status": "none_declared" if not norm else "contains_allergens",
        "allergen_info_verified": True,
    }
