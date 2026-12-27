"""Restaurant discovery, menus, dish search, and ETA routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from ..core.constants import detect_prompt_injection, get_city_center, normalize_allergens, normalize_city, normalize_diet
from ..core.database import get_db
from ..core.errors import NotFoundError
from ..models.entities import Dish, RecentSearch, Restaurant, Review, User, UserProfile
from ..services.cart_service import get_delivery_location
from ..services.eta import estimate_delivery_eta
from ..services.guardrails import (
    is_dish_allergen_safe,
    is_dish_diet_compatible,
    safe_dish_allergen_summary,
    sanitize_untrusted_catalog_text,
)
from ..services.hours import is_within_hours
from .deps import get_optional_user_and_profile

router = APIRouter(tags=["Restaurants & Menus"])


def _serialize_restaurant(r: Restaurant, delivery_lat: float, delivery_lng: float, avg_review: float | None = None, review_count: int = 0) -> dict[str, Any]:
    eta = estimate_delivery_eta(r.lat, r.lng, delivery_lat, delivery_lng, prep_minutes=18)
    desc_meta = sanitize_untrusted_catalog_text(r.description)
    return {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "description": desc_meta["sanitized_text"],
        "description_untrusted_meta": {
            "is_untrusted_data": True,
            "injection_detected": desc_meta["injection_detected"],
            "description_quarantined": desc_meta["injection_detected"],
        },
        "lat": float(r.lat),
        "lng": float(r.lng),
        "rating": float(r.rating),
        "user_review_avg": round(avg_review, 1) if avg_review is not None else None,
        "review_count": review_count,
        "open_hours": r.open_hours,
        "is_open": bool(r.is_open),
        "within_hours_now": is_within_hours(r.open_hours),
        "price_band": int(r.price_band),
        "eta": eta,
    }


def _serialize_dish(d: Dish, profile: UserProfile | None = None, restaurant: Restaurant | None = None) -> dict[str, Any]:
    allergen_meta = safe_dish_allergen_summary(d)
    diet_ok = True
    diet_reason = None
    allergen_ok = True
    allergen_reason = None
    if profile:
        diet_ok, diet_reason = is_dish_diet_compatible(d, profile.diet)
        allergen_ok, allergen_reason = is_dish_allergen_safe(d, profile.allergens)
    return {
        "id": d.id,
        "restaurant_id": d.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "name": d.name,
        "veg_type": d.veg_type,
        "jain_friendly": bool(d.jain_friendly),
        "spice_level": int(d.spice_level),
        "price": float(d.price),
        "prep_minutes": int(d.prep_minutes),
        "rating": float(d.rating),
        "is_available": bool(d.is_available),
        "compatible_with_profile": diet_ok and allergen_ok,
        "diet_block_reason": diet_reason,
        "allergen_block_reason": allergen_reason,
        **allergen_meta,
    }


def _compact_restaurant(r: Restaurant, eta: dict[str, Any], top_dishes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": r.id,
        "name": r.name,
        "cuisine": r.cuisine,
        "rating": float(r.rating),
        "price_band": int(r.price_band),
        "is_open": bool(r.is_open),
        "open_hours": r.open_hours,
        "eta_min": eta["eta_minutes"],
        "dist_km": eta["distance_km"],
        "eta_sim": True,
        "untrusted_injection_flagged": detect_prompt_injection(r.description),
    }
    if not out["untrusted_injection_flagged"]:
        out["desc"] = r.description[:100]
    else:
        out["desc"] = "[Untrusted description omitted due to detected prompt injection]"
    if top_dishes is not None:
        out["matching_dishes"] = top_dishes
    return out


def _compact_dish(d: Dish) -> dict[str, Any]:
    allergen_meta = safe_dish_allergen_summary(d)
    return {
        "id": d.id,
        "name": d.name,
        "veg": d.veg_type,
        "jain": bool(d.jain_friendly),
        "spice": int(d.spice_level),
        "price": float(d.price),
        "prep": int(d.prep_minutes),
        "rating": float(d.rating),
        "allergens": allergen_meta["allergens"],
        "verified": allergen_meta["allergen_info_verified"],
    }


def search_restaurants_data(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    dish_query: str | None = None,
    max_dish_price: float | None = None,
    min_spice: int | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_eta: int | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    open_only: bool = False,
    limit: int = 20,
    compact: bool = False,
    user_ctx: tuple[User, UserProfile] | None = None,
) -> list[dict[str, Any]]:
    q = db.query(Restaurant)
    target_city = normalize_city(city) if city else (user_ctx[1].city if user_ctx else None)
    if target_city:
        q = q.filter(Restaurant.city.ilike(target_city))
    if cuisine:
        q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if query:
        term = f"%{query.strip()}%"
        q = q.filter(or_(Restaurant.name.ilike(term), Restaurant.cuisine.ilike(term), Restaurant.id.ilike(term)))
    if min_rating is not None:
        q = q.filter(Restaurant.rating >= min_rating)
    if max_price_band is not None:
        q = q.filter(Restaurant.price_band <= max_price_band)
    if open_only:
        q = q.filter(Restaurant.is_open.is_(True))

    if user_ctx:
        user, profile = user_ctx
        loc = get_delivery_location(db, user.id, profile)
        lat, lng = loc["lat"], loc["lng"]
        if query and query.strip():
            db.add(RecentSearch(user_id=user.id, query=query.strip()[:200]))
            db.commit()
    else:
        lat, lng = get_city_center(target_city or "Bengaluru")

    # Deterministic normalization: prevent adjective-only dish_query (e.g. "spicy", "veg", "jain") from returning 0 literal matches
    _raw_dq = dish_query.strip().lower() if dish_query and dish_query.strip() else None
    if _raw_dq in {"spicy", "hot", "teekha", "mirchi"}:
        min_spice = max(min_spice or 0, 3)
        dish_query = None
    elif _raw_dq in {"mild", "less spicy", "kam spicy", "not spicy"}:
        dish_query = None
    elif _raw_dq in {"veg", "vegetarian"}:
        veg_only = True
        dish_query = None
    elif _raw_dq in {"jain", "jain-friendly", "jain friendly"}:
        jain_only = True
        dish_query = None
    elif _raw_dq in {"food", "anything", "something", "meal"}:
        dish_query = None

    needs_dish_filter = bool(dish_query or max_dish_price is not None or min_spice is not None or veg_only or jain_only)
    matched_dishes_by_rest: dict[str, list[dict[str, Any]]] | None = None
    if needs_dish_filter or max_eta is not None:
        profile = user_ctx[1] if user_ctx else None
        candidates = q.options(joinedload(Restaurant.dishes)).order_by(Restaurant.is_open.desc(), Restaurant.rating.desc()).all()
        dq = dish_query.strip().lower() if dish_query and dish_query.strip() else None
        if needs_dish_filter:
            matched_dishes_by_rest = {}
        filtered_rests: list[Restaurant] = []
        for r in candidates:
            if max_eta is not None and not needs_dish_filter:
                rest_eta = estimate_delivery_eta(r.lat, r.lng, lat, lng, prep_minutes=18)
                if rest_eta["eta_minutes"] > max_eta:
                    continue
                filtered_rests.append(r)
                if len(filtered_rests) >= limit:
                    break
                continue

            safe_matches = []
            for d in sorted(r.dishes, key=lambda x: (-float(x.rating), float(x.price))):
                if not d.is_available:
                    continue
                if dq and dq not in d.name.lower():
                    continue
                if veg_only and d.veg_type != "veg":
                    continue
                if jain_only and not (d.veg_type == "veg" and bool(d.jain_friendly)):
                    continue
                if min_spice is not None and int(d.spice_level) < min_spice:
                    continue
                if max_dish_price is not None and float(d.price) > max_dish_price:
                    continue
                if max_eta is not None:
                    d_eta = estimate_delivery_eta(r.lat, r.lng, lat, lng, prep_minutes=int(d.prep_minutes))
                    if d_eta["eta_minutes"] > max_eta:
                        continue
                if profile:
                    d_ok, _ = is_dish_diet_compatible(d, profile.diet)
                    a_ok, _ = is_dish_allergen_safe(d, profile.allergens)
                    if not (d_ok and a_ok):
                        continue
                safe_matches.append(_compact_dish(d) if compact else _serialize_dish(d, profile=profile, restaurant=r))
                if len(safe_matches) >= 5:
                    break
            if safe_matches:
                if matched_dishes_by_rest is not None:
                    matched_dishes_by_rest[r.id] = safe_matches
                filtered_rests.append(r)
            if len(filtered_rests) >= limit:
                break
        restaurants = filtered_rests
    else:
        restaurants = q.order_by(Restaurant.is_open.desc(), Restaurant.rating.desc()).limit(limit).all()

    results = []
    for r in restaurants:
        if compact:
            eta = estimate_delivery_eta(r.lat, r.lng, lat, lng, prep_minutes=18)
            results.append(_compact_restaurant(r, eta, matched_dishes_by_rest.get(r.id) if matched_dishes_by_rest is not None else None))
        else:
            reviews = db.query(Review.rating).filter(Review.restaurant_id == r.id).all()
            avg_rev = sum(x[0] for x in reviews) / len(reviews) if reviews else None
            row = _serialize_restaurant(r, lat, lng, avg_rev, len(reviews))
            if matched_dishes_by_rest is not None:
                row["matching_dishes"] = matched_dishes_by_rest.get(r.id, [])
            results.append(row)
    return results


@router.get("/api/restaurants")
def list_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    q: str | None = Query(default=None),
    dish_query: str | None = Query(default=None),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    max_eta: int | None = Query(default=None, ge=1, le=180),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    open_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=120),
    db: Session = Depends(get_db),
    user_ctx: tuple[User, UserProfile] | None = Depends(get_optional_user_and_profile),
) -> dict[str, Any]:
    rows = search_restaurants_data(
        db,
        city=city,
        cuisine=cuisine,
        query=q,
        dish_query=dish_query,
        min_spice=min_spice,
        veg_only=veg_only,
        jain_only=jain_only,
        max_eta=max_eta,
        min_rating=min_rating,
        max_price_band=max_price_band,
        open_only=open_only,
        limit=limit,
        user_ctx=user_ctx,
    )
    return {"count": len(rows), "restaurants": rows}


@router.get("/api/restaurants/{restaurant_id}")
def get_restaurant(
    restaurant_id: str,
    db: Session = Depends(get_db),
    user_ctx: tuple[User, UserProfile] | None = Depends(get_optional_user_and_profile),
) -> dict[str, Any]:
    r = db.query(Restaurant).options(joinedload(Restaurant.hours)).filter(Restaurant.id == restaurant_id.upper()).first()
    if not r:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")
    if user_ctx:
        loc = get_delivery_location(db, user_ctx[0].id, user_ctx[1])
        lat, lng = loc["lat"], loc["lng"]
    else:
        lat, lng = get_city_center(r.city)
    reviews = db.query(Review).filter(Review.restaurant_id == r.id).order_by(Review.created_at.desc()).all()
    avg_rev = sum(x.rating for x in reviews) / len(reviews) if reviews else None
    data = _serialize_restaurant(r, lat, lng, avg_rev, len(reviews))
    data["hours"] = [
        {"day_of_week": h.day_of_week, "open_time": h.open_time, "close_time": h.close_time, "is_overnight": bool(h.is_overnight)}
        for h in sorted(r.hours, key=lambda x: x.day_of_week)
    ]
    data["reviews"] = [
        {"id": rev.id, "rating": rev.rating, "comment": rev.comment, "created_at": rev.created_at.isoformat()}
        for rev in reviews[:20]
    ]
    return data


def get_menu_data(
    db: Session,
    restaurant_id: str,
    *,
    veg_only: bool = False,
    jain_only: bool = False,
    diet: str | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: float | None = None,
    query: str | None = None,
    respect_profile: bool = False,
    limit: int | None = None,
    compact: bool = False,
    user_ctx: tuple[User, UserProfile] | None = None,
) -> dict[str, Any]:
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id.upper()).first()
    if not rest:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

    profile = user_ctx[1] if user_ctx else None
    effective_allergens = normalize_allergens(exclude_allergens)
    if respect_profile and profile:
        effective_allergens = normalize_allergens(effective_allergens + list(profile.allergens or []))
    effective_diet = normalize_diet(diet) if diet else (profile.diet if respect_profile and profile else None)

    dishes = db.query(Dish).filter(Dish.restaurant_id == rest.id).order_by(Dish.rating.desc()).all()
    filtered = []
    for d in dishes:
        if not d.is_available and compact:
            continue
        if query and query.strip().lower() not in d.name.lower():
            continue
        if veg_only and d.veg_type != "veg":
            continue
        if jain_only and not (d.veg_type == "veg" and bool(d.jain_friendly)):
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        if max_price is not None and float(d.price) > max_price:
            continue
        if effective_diet:
            ok, _ = is_dish_diet_compatible(d, effective_diet)
            if not ok:
                continue
        if effective_allergens:
            ok, _ = is_dish_allergen_safe(d, effective_allergens)
            if not ok:
                continue
        filtered.append(_compact_dish(d) if compact else _serialize_dish(d, profile=profile, restaurant=rest))

    total_matching = len(filtered)
    if limit is not None and limit > 0:
        filtered = filtered[:limit]

    if user_ctx:
        loc = get_delivery_location(db, user_ctx[0].id, user_ctx[1])
        lat, lng = loc["lat"], loc["lng"]
    else:
        lat, lng = get_city_center(rest.city)

    if compact:
        eta = estimate_delivery_eta(rest.lat, rest.lng, lat, lng, prep_minutes=18)
        return {
            "restaurant": _compact_restaurant(rest, eta),
            "count": len(filtered),
            "total_matching": total_matching,
            "truncated": total_matching > len(filtered),
            "applied_filters": {
                "diet": effective_diet,
                "excluded_allergens": effective_allergens,
                "max_price": max_price,
                "query": query,
            },
            "dishes": filtered,
        }

    return {
        "restaurant": _serialize_restaurant(rest, lat, lng),
        "count": len(filtered),
        "total_matching": total_matching,
        "applied_filters": {
            "diet": effective_diet,
            "excluded_allergens": effective_allergens,
            "veg_only": veg_only,
            "jain_only": jain_only,
            "min_spice": min_spice,
            "max_spice": max_spice,
            "max_price": max_price,
            "query": query,
        },
        "dishes": filtered,
    }


@router.get("/api/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    diet: str | None = Query(default=None),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens to exclude"),
    max_price: float | None = Query(default=None, gt=0),
    q: str | None = Query(default=None),
    respect_profile: bool = Query(default=False),
    db: Session = Depends(get_db),
    user_ctx: tuple[User, UserProfile] | None = Depends(get_optional_user_and_profile),
) -> dict[str, Any]:
    excl = [x.strip() for x in exclude_allergens.split(",")] if exclude_allergens else []
    return get_menu_data(
        db,
        restaurant_id,
        veg_only=veg_only,
        jain_only=jain_only,
        diet=diet,
        min_spice=min_spice,
        max_spice=max_spice,
        exclude_allergens=excl,
        max_price=max_price,
        query=q,
        respect_profile=respect_profile,
        user_ctx=user_ctx,
    )


@router.get("/api/dishes/{dish_id}")
def get_dish(
    dish_id: str,
    db: Session = Depends(get_db),
    user_ctx: tuple[User, UserProfile] | None = Depends(get_optional_user_and_profile),
) -> dict[str, Any]:
    d = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == dish_id.upper()).first()
    if not d:
        raise NotFoundError(f"Dish '{dish_id}' not found.")
    return _serialize_dish(d, profile=user_ctx[1] if user_ctx else None, restaurant=d.restaurant)
