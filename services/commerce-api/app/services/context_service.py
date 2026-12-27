"""Contextual Recommendations service (Bonus G7): time-of-day + weather API abstraction with safe fallback."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import time
from typing import Any

import httpx
from sqlalchemy.orm import Session, joinedload

from ..core.config import get_settings
from ..core.constants import get_city_center, normalize_city
from ..models.entities import Dish, Restaurant, UserProfile
from .guardrails import is_dish_allergen_safe, is_dish_diet_compatible

IST = timezone(timedelta(hours=5, minutes=30))
_WEATHER_CACHE_TTL_SECONDS = 600.0
_WEATHER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

# WMO Weather interpretation codes (Open-Meteo)
_WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Heavy rain showers",
    95: "Thunderstorm",
}

FALLBACK_CITY_WEATHER = {
    "Bengaluru": {"temp_c": 22, "condition": "Pleasant & breezy", "mood": "warm"},
    "Mumbai": {"temp_c": 31, "condition": "Warm & humid", "mood": "refreshing"},
    "Delhi": {"temp_c": 16, "condition": "Cool evening", "mood": "warm"},
    "Hyderabad": {"temp_c": 29, "condition": "Warm & clear", "mood": "spicy"},
    "Pune": {"temp_c": 24, "condition": "Mild & pleasant", "mood": "balanced"},
    "Chennai": {"temp_c": 33, "condition": "Hot & sunny", "mood": "refreshing"},
}


def get_time_slot(at_time: datetime | None = None) -> dict[str, Any]:
    now_ist = (at_time or datetime.now(IST)).astimezone(IST)
    h = now_ist.hour
    if 5 <= h < 11:
        return {"slot": "breakfast", "label": "Morning Breakfast", "suggested_cuisines": ["South Indian", "Healthy"], "spice_hint": "mild"}
    if 11 <= h < 16:
        return {"slot": "lunch", "label": "Lunch Time", "suggested_cuisines": ["North Indian", "Biryani", "South Indian"], "spice_hint": "balanced"}
    if 16 <= h < 19:
        return {"slot": "evening_snacks", "label": "Evening Snacks", "suggested_cuisines": ["Street Food", "Desserts", "Chinese"], "spice_hint": "tangy"}
    if 19 <= h < 23:
        return {"slot": "dinner", "label": "Dinner Time", "suggested_cuisines": ["North Indian", "Biryani", "Chinese", "Seafood"], "spice_hint": "hearty"}
    return {"slot": "late_night", "label": "Late-Night Cravings", "suggested_cuisines": ["Biryani", "Street Food", "Desserts"], "spice_hint": "comfort"}


def _temp_to_mood(temp_c: float, condition: str) -> str:
    low = condition.lower()
    if any(w in low for w in ("rain", "drizzle", "storm", "fog")):
        return "warm"
    if temp_c <= 22:
        return "warm"
    if temp_c >= 30:
        return "refreshing"
    return "balanced"


async def fetch_weather(city: str) -> dict[str, Any]:
    norm_city = normalize_city(city)
    now = time.monotonic()
    cached = _WEATHER_CACHE.get(norm_city)
    if cached and (now - cached[0]) < _WEATHER_CACHE_TTL_SECONDS:
        return cached[1]

    settings = get_settings()
    if settings.WEATHER_API_KEY.strip():
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    settings.WEATHER_API_BASE_URL,
                    params={"q": f"{norm_city},IN", "appid": settings.WEATHER_API_KEY, "units": "metric"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    temp = float(data["main"]["temp"])
                    desc = data["weather"][0]["description"].title()
                    out = {"city": norm_city, "temp_c": round(temp, 1), "condition": desc, "mood": _temp_to_mood(temp, desc), "source": "live_api"}
                    _WEATHER_CACHE[norm_city] = (now, out)
                    return out
        except Exception:
            pass

    # Free live weather via Open-Meteo (no API key required)
    try:
        lat, lng = get_city_center(norm_city)
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude": lat, "longitude": lng, "current": "temperature_2m,weather_code"},
            )
            if resp.status_code == 200:
                cur = resp.json().get("current") or {}
                if "temperature_2m" in cur:
                    temp = float(cur["temperature_2m"])
                    code = int(cur.get("weather_code", 0) or 0)
                    desc = _WMO_CODES.get(code, "Clear")
                    out = {
                        "city": norm_city,
                        "temp_c": round(temp, 1),
                        "condition": desc,
                        "mood": _temp_to_mood(temp, desc),
                        "source": "open_meteo_live",
                    }
                    _WEATHER_CACHE[norm_city] = (now, out)
                    return out
    except Exception:
        pass

    fb = FALLBACK_CITY_WEATHER.get(norm_city, {"temp_c": 26, "condition": "Clear", "mood": "balanced"})
    out = {"city": norm_city, **fb, "source": "deterministic_fallback"}
    _WEATHER_CACHE[norm_city] = (now - (_WEATHER_CACHE_TTL_SECONDS - 60.0), out)  # short 60s retry window for fallback
    return out


async def get_contextual_recommendations(
    db: Session,
    profile: UserProfile,
    city: str | None = None,
    limit: int = 6,
) -> dict[str, Any]:
    target_city = normalize_city(city or profile.city)
    time_ctx = get_time_slot()
    weather = await fetch_weather(target_city)

    # Filter dishes strictly respecting user's diet, allergens, and budget (never overridden by weather/time!)
    restaurants = (
        db.query(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .filter(Restaurant.city == target_city, Restaurant.is_open.is_(True))
        .all()
    )
    budget = float(profile.default_budget) if profile.default_budget is not None else None
    picks: list[dict[str, Any]] = []

    for r in restaurants:
        cuisine_boost = 2.0 if r.cuisine in time_ctx["suggested_cuisines"] else 0.0
        for d in r.dishes:
            if not d.is_available:
                continue
            diet_ok, _ = is_dish_diet_compatible(d, profile.diet)
            if not diet_ok:
                continue
            all_ok, _ = is_dish_allergen_safe(d, profile.allergens)
            if not all_ok:
                continue
            if budget and float(d.price) > budget:
                continue

            weather_boost = 0.0
            if weather["mood"] == "warm" and d.spice_level >= 2:
                weather_boost = 1.2
            elif weather["mood"] == "refreshing" and (r.cuisine in {"Healthy", "Desserts", "South Indian"} or d.spice_level <= 2):
                weather_boost = 1.2
            elif weather["mood"] == "spicy" and d.spice_level >= 3:
                weather_boost = 1.2

            score = float(d.rating) + float(r.rating) * 0.5 + cuisine_boost + weather_boost
            reason = f"Great for {time_ctx['label'].lower()}"
            if weather_boost > 0:
                reason += f" in {weather['temp_c']}°C {weather['condition'].lower()} weather"
            picks.append({
                "dish_id": d.id,
                "name": d.name,
                "restaurant_id": r.id,
                "restaurant_name": r.name,
                "cuisine": r.cuisine,
                "price": float(d.price),
                "spice_level": int(d.spice_level),
                "veg_type": d.veg_type,
                "jain_friendly": bool(d.jain_friendly),
                "rating": float(d.rating),
                "prep_minutes": int(d.prep_minutes),
                "reason": reason,
                "_score": score,
            })

    picks.sort(key=lambda x: x["_score"], reverse=True)
    for p in picks:
        p.pop("_score", None)

    return {
        "city": target_city,
        "time_context": time_ctx,
        "weather": weather,
        "recommendations": picks[:limit],
        "safety_note": "Filtered strictly by your diet, allergens, and budget.",
    }
