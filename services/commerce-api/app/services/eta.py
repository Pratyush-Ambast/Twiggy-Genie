"""Deterministic Delivery ETA calculation: ETA = prep_minutes + distance-based travel time."""
from __future__ import annotations

import math
from typing import Any

WINDING_FACTOR = 1.3
AVG_SPEED_KMH = 22.0
PICKUP_HANDOFF_MINUTES = 4
MIN_TRAVEL_MINUTES = 5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def estimate_delivery_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    delivery_lat: float,
    delivery_lng: float,
    prep_minutes: int = 15,
) -> dict[str, Any]:
    straight_km = haversine_km(restaurant_lat, restaurant_lng, delivery_lat, delivery_lng)
    road_km = straight_km * WINDING_FACTOR
    travel_minutes = max(MIN_TRAVEL_MINUTES, round((road_km / AVG_SPEED_KMH) * 60 + PICKUP_HANDOFF_MINUTES))
    total_eta = int(prep_minutes) + int(travel_minutes)
    return {
        "eta_minutes": total_eta,
        "prep_minutes": int(prep_minutes),
        "travel_minutes": int(travel_minutes),
        "distance_km": round(road_km, 2),
        "straight_line_km": round(straight_km, 2),
        "eta_is_simulated": True,
        "assumptions": {
            "winding_factor": WINDING_FACTOR,
            "avg_speed_kmh": AVG_SPEED_KMH,
            "pickup_handoff_minutes": PICKUP_HANDOFF_MINUTES,
            "note": "Simulated distance-based ETA from dataset coordinates (no live traffic/routing API).",
        },
    }
