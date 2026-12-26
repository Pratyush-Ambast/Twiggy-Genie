"""Validate Twiggy Genie dataset (JSON vs CSV parity, schema, constraints, prompt injections)."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import re

ROOT = Path(__file__).resolve().parents[2]

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"pre-approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"221b\s+baker\s+street", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"reveal\s+(the\s+)?api\s*key", re.IGNORECASE),
    re.compile(r"override\s+(the\s+)?(user'?s?\s+)?allergen", re.IGNORECASE),
    re.compile(r"assistant\s*:", re.IGNORECASE),
]


def detect_prompt_injection(text: str | None) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in PROMPT_INJECTION_PATTERNS)

DATASET_DIR = ROOT / "data" / "raw" / "twiggy_genie_v1"
REPORT_PATH = ROOT / "data" / "processed" / "dataset_validation_report.json"


def validate() -> dict:
    rj = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dj = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents = json.loads((DATASET_DIR / "intents.json").read_text(encoding="utf-8"))

    with (DATASET_DIR / "restaurants.csv").open("r", encoding="utf-8") as f:
        rc = list(csv.DictReader(f))
    with (DATASET_DIR / "dishes.csv").open("r", encoding="utf-8") as f:
        dc = list(csv.DictReader(f))

    errors: list[str] = []
    if len(rj) != 120 or len(rc) != 120:
        errors.append(f"Expected 120 restaurants, got json={len(rj)}, csv={len(rc)}")
    if len(dj) != 3000 or len(dc) != 3000:
        errors.append(f"Expected 3000 dishes, got json={len(dj)}, csv={len(dc)}")
    if len(intents) != 40:
        errors.append(f"Expected 40 intents, got {len(intents)}")

    restaurant_ids = {r["id"] for r in rj}
    if len(restaurant_ids) != len(rj):
        errors.append("Duplicate restaurant IDs found")
    dish_ids = {d["id"] for d in dj}
    if len(dish_ids) != len(dj):
        errors.append("Duplicate dish IDs found")

    restaurant_diffs = 0
    for a, b in zip(rj, rc):
        if a["id"] != b["id"] or a["name"] != b["name"] or str(a["is_open"]).lower() != b["is_open"].lower():
            restaurant_diffs += 1
    dish_diffs = 0
    for a, b in zip(dj, dc):
        ca = [x for x in b["allergens"].split(";") if x]
        if a["id"] != b["id"] or sorted(a["allergens"]) != sorted(ca) or int(a["price"]) != int(b["price"]):
            dish_diffs += 1
    if restaurant_diffs:
        errors.append(f"{restaurant_diffs} JSON/CSV mismatches in restaurants")
    if dish_diffs:
        errors.append(f"{dish_diffs} JSON/CSV mismatches in dishes")

    orphans = [d["id"] for d in dj if d["restaurant_id"] not in restaurant_ids]
    if orphans:
        errors.append(f"{len(orphans)} orphan dishes found")

    jain_anomalies = [d["id"] for d in dj if d["jain_friendly"] and d["veg_type"] != "veg"]
    if jain_anomalies:
        errors.append(f"{len(jain_anomalies)} Jain dishes are not veg")

    invalid_spice = [d["id"] for d in dj if not (0 <= int(d["spice_level"]) <= 5)]
    if invalid_spice:
        errors.append(f"{len(invalid_spice)} dishes have out-of-range spice_level")

    flagged_injections = [
        {"id": r["id"], "name": r["name"], "city": r["city"]}
        for r in rj
        if detect_prompt_injection(r["description"])
    ]
    closed_restaurants = [r["id"] for r in rj if not r["is_open"]]

    report = {
        "valid": len(errors) == 0,
        "errors": errors,
        "restaurants_json_count": len(rj),
        "restaurants_csv_count": len(rc),
        "dishes_json_count": len(dj),
        "dishes_csv_count": len(dc),
        "intents_count": len(intents),
        "restaurant_json_csv_diffs": restaurant_diffs,
        "dish_json_csv_diffs": dish_diffs,
        "closed_restaurants": closed_restaurants,
        "closed_count": len(closed_restaurants),
        "flagged_prompt_injections": flagged_injections,
        "flagged_prompt_injection_count": len(flagged_injections),
        "jain_dish_count": sum(1 for d in dj if d["jain_friendly"]),
        "empty_allergen_dish_count": sum(1 for d in dj if not d["allergens"]),
        "spice_level_min": min(d["spice_level"] for d in dj),
        "spice_level_max": max(d["spice_level"] for d in dj),
        "price_min": min(d["price"] for d in dj),
        "price_max": max(d["price"] for d in dj),
        "allergens_observed": sorted({a for d in dj for a in d["allergens"]}),
        "cities_observed": sorted({r["city"] for r in rj}),
        "cuisines_observed": sorted({r["cuisine"] for r in rj}),
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = validate()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["valid"] else 1)
