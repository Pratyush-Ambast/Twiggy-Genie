"""Generate idempotent SQL seed batches for Supabase PostgreSQL from data/raw/twiggy_genie_v1."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT / "data" / "raw" / "twiggy_genie_v1"
OUT_DIR = ROOT / "database" / "seeds"

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"pre-approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"221b\s+baker\s+street", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"assistant\s*:", re.IGNORECASE),
]


def sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def is_injection(text: str) -> bool:
    return any(p.search(text) for p in INJECTION_PATTERNS)


def parse_hours(open_hours: str) -> tuple[str, str, bool]:
    open_t, close_t = open_hours.strip().split("-")
    is_overnight = close_t < open_t
    return open_t, close_t, is_overnight


def generate() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))

    # Restaurants + hours seed
    lines = ["-- Auto-generated idempotent seed for 120 restaurants + opening hours\nBEGIN;"]
    for r in restaurants:
        inj = "TRUE" if is_injection(r["description"]) else "FALSE"
        is_open = "TRUE" if r["is_open"] else "FALSE"
        lines.append(
            f"INSERT INTO public.restaurants "
            f"(id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band, has_prompt_injection_flag) VALUES ("
            f"{sql_str(r['id'])}, {sql_str(r['name'])}, {sql_str(r['city'])}, {sql_str(r['cuisine'])}, "
            f"{sql_str(r['description'])}, {r['lat']}, {r['lng']}, {r['rating']}, "
            f"{sql_str(r['open_hours'])}, {is_open}, {r['price_band']}, {inj}) "
            f"ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, city=EXCLUDED.city, cuisine=EXCLUDED.cuisine, "
            f"description=EXCLUDED.description, lat=EXCLUDED.lat, lng=EXCLUDED.lng, rating=EXCLUDED.rating, "
            f"open_hours=EXCLUDED.open_hours, is_open=EXCLUDED.is_open, price_band=EXCLUDED.price_band, "
            f"has_prompt_injection_flag=EXCLUDED.has_prompt_injection_flag;"
        )
        open_t, close_t, overnight = parse_hours(r["open_hours"])
        ov_sql = "TRUE" if overnight else "FALSE"
        for dow in range(7):
            lines.append(
                f"INSERT INTO public.restaurant_hours (restaurant_id, day_of_week, open_time, close_time, is_overnight) VALUES ("
                f"{sql_str(r['id'])}, {dow}, {sql_str(open_t)}, {sql_str(close_t)}, {ov_sql}) "
                f"ON CONFLICT (restaurant_id, day_of_week) DO NOTHING;"
            )
    lines.append("COMMIT;")
    (OUT_DIR / "001_restaurants.sql").write_text("\n".join(lines), encoding="utf-8")

    # Dishes in 3 batches of 1000 so every batch stays well under MCP SQL size limits
    batch_size = 500
    for idx in range(0, len(dishes), batch_size):
        chunk = dishes[idx : idx + batch_size]
        part = idx // batch_size + 1
        dlines = [f"-- Auto-generated idempotent seed for dishes batch {part} ({chunk[0]['id']}..{chunk[-1]['id']})\nBEGIN;"]
        values_rows = []
        for d in chunk:
            jain = "TRUE" if d["jain_friendly"] else "FALSE"
            allergens_json = sql_str(json.dumps(d["allergens"])) + "::jsonb"
            values_rows.append(
                f"({sql_str(d['id'])}, {sql_str(d['restaurant_id'])}, {sql_str(d['name'])}, "
                f"{sql_str(d['veg_type'])}, {jain}, {d['spice_level']}, {allergens_json}, TRUE, "
                f"{d['price']}, {d['prep_minutes']}, {d['rating']}, TRUE)"
            )
        dlines.append(
            "INSERT INTO public.dishes "
            "(id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, allergen_info_verified, price, prep_minutes, rating, is_available) VALUES\n"
            + ",\n".join(values_rows)
            + "\nON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, veg_type=EXCLUDED.veg_type, "
            "jain_friendly=EXCLUDED.jain_friendly, spice_level=EXCLUDED.spice_level, allergens=EXCLUDED.allergens, "
            "price=EXCLUDED.price, prep_minutes=EXCLUDED.prep_minutes, rating=EXCLUDED.rating;"
        )
        dlines.append("COMMIT;")
        (OUT_DIR / f"002_dishes_part{part}.sql").write_text("\n".join(dlines), encoding="utf-8")

    print(f"Generated SQL seeds in {OUT_DIR}: 001_restaurants.sql + {(len(dishes)+batch_size-1)//batch_size} dish batches")


if __name__ == "__main__":
    generate()
