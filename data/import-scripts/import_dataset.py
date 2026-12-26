"""Deterministic idempotent importer for Twiggy Genie dataset (120 restaurants, 3,000 dishes)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_DIR = ROOT / "services" / "commerce-api"
sys.path.insert(0, str(API_DIR))

from app.core.constants import detect_prompt_injection  # noqa: E402
from app.core.database import SessionLocal, init_db  # noqa: E402
from app.models.entities import Dish, Restaurant, RestaurantHours  # noqa: E402
from app.services.hours import parse_open_hours  # noqa: E402

DATASET_DIR = ROOT / "data" / "raw" / "twiggy_genie_v1"


def import_all(db=None) -> dict:
    init_db()
    owns_db = db is None
    if owns_db:
        db = SessionLocal()

    try:
        restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))

        for r in restaurants:
            existing = db.query(Restaurant).filter(Restaurant.id == r["id"]).first()
            inj = detect_prompt_injection(r["description"])
            if existing:
                existing.name = r["name"]
                existing.city = r["city"]
                existing.cuisine = r["cuisine"]
                existing.description = r["description"]
                existing.lat = float(r["lat"])
                existing.lng = float(r["lng"])
                existing.rating = float(r["rating"])
                existing.open_hours = r["open_hours"]
                existing.is_open = bool(r["is_open"])
                existing.price_band = int(r["price_band"])
                existing.has_prompt_injection_flag = inj
            else:
                db.add(Restaurant(
                    id=r["id"],
                    name=r["name"],
                    city=r["city"],
                    cuisine=r["cuisine"],
                    description=r["description"],
                    lat=float(r["lat"]),
                    lng=float(r["lng"]),
                    rating=float(r["rating"]),
                    open_hours=r["open_hours"],
                    is_open=bool(r["is_open"]),
                    price_band=int(r["price_band"]),
                    has_prompt_injection_flag=inj,
                ))

            start_t, end_t, overnight = parse_open_hours(r["open_hours"])
            for dow in range(7):
                hr = (
                    db.query(RestaurantHours)
                    .filter(RestaurantHours.restaurant_id == r["id"], RestaurantHours.day_of_week == dow)
                    .first()
                )
                if not hr:
                    db.add(RestaurantHours(
                        restaurant_id=r["id"],
                        day_of_week=dow,
                        open_time=start_t.strftime("%H:%M"),
                        close_time=end_t.strftime("%H:%M"),
                        is_overnight=overnight,
                    ))

        db.flush()

        for d in dishes:
            existing_d = db.query(Dish).filter(Dish.id == d["id"]).first()
            if existing_d:
                existing_d.restaurant_id = d["restaurant_id"]
                existing_d.name = d["name"]
                existing_d.veg_type = d["veg_type"]
                existing_d.jain_friendly = bool(d["jain_friendly"])
                existing_d.spice_level = int(d["spice_level"])
                existing_d.allergens = list(d["allergens"])
                existing_d.allergen_info_verified = True
                existing_d.price = float(d["price"])
                existing_d.prep_minutes = int(d["prep_minutes"])
                existing_d.rating = float(d["rating"])
                existing_d.is_available = True
            else:
                db.add(Dish(
                    id=d["id"],
                    restaurant_id=d["restaurant_id"],
                    name=d["name"],
                    veg_type=d["veg_type"],
                    jain_friendly=bool(d["jain_friendly"]),
                    spice_level=int(d["spice_level"]),
                    allergens=list(d["allergens"]),
                    allergen_info_verified=True,
                    price=float(d["price"]),
                    prep_minutes=int(d["prep_minutes"]),
                    rating=float(d["rating"]),
                    is_available=True,
                ))

        db.commit()

        r_count = db.query(Restaurant).count()
        d_count = db.query(Dish).count()
        inj_count = db.query(Restaurant).filter(Restaurant.has_prompt_injection_flag.is_(True)).count()
        closed_count = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).count()
        jain_count = db.query(Dish).filter(Dish.jain_friendly.is_(True)).count()
        summary = {
            "restaurants": r_count,
            "dishes": d_count,
            "prompt_injections_flagged": inj_count,
            "closed_restaurants": closed_count,
            "jain_dishes": jain_count,
            "verified": (r_count == 120 and d_count == 3000),
        }
        return summary
    finally:
        if owns_db:
            db.close()


if __name__ == "__main__":
    result = import_all()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["verified"] else 1)
