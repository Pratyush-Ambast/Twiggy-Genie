"""Shared canonical contracts, normalization helpers, and constants for Twiggy + Genie."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

_CONSTANTS_PATH = Path(__file__).with_name("constants.json")
with _CONSTANTS_PATH.open("r", encoding="utf-8") as _f:
    CONSTANTS = json.load(_f)

VALID_DIETS: tuple[str, ...] = tuple(CONSTANTS["diets"])
VALID_VEG_TYPES: tuple[str, ...] = tuple(CONSTANTS["dish_veg_types"])
VALID_ALLERGENS: tuple[str, ...] = tuple(CONSTANTS["allergens"])
VALID_CITIES: tuple[str, ...] = tuple(CONSTANTS["cities"])
VALID_CUISINES: tuple[str, ...] = tuple(CONSTANTS["cuisines"])
ORDER_STATUSES: tuple[str, ...] = tuple(CONSTANTS["order_statuses"])
ORDER_TRANSITIONS: dict[str, list[str]] = CONSTANTS["order_transitions"]
CITY_CENTERS: dict[str, dict[str, float]] = CONSTANTS["city_centers"]
ALLERGEN_ALIASES: dict[str, str] = CONSTANTS["allergen_aliases"]
CITY_ALIASES: dict[str, str] = CONSTANTS["city_aliases"]

HIGH_VALUE_ORDER_THRESHOLD_INR = 2000.0
GST_RATE = 0.05
BASE_DELIVERY_FEE_INR = 35.0
FREE_DELIVERY_THRESHOLD_INR = 499.0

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


def normalize_city(city: str | None) -> str:
    if not city:
        return "Bengaluru"
    key = city.strip().lower()
    return CITY_ALIASES.get(key, city.strip())


def normalize_allergen(allergen: str) -> str:
    cleaned = allergen.strip().lower().replace("-", "_")
    return ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_"))


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    if not allergens:
        return []
    seen: list[str] = []
    for item in allergens:
        if not item or not str(item).strip():
            continue
        norm = normalize_allergen(str(item))
        if norm not in seen:
            seen.append(norm)
    return seen


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    d = diet.strip().lower().replace("-", "").replace(" ", "")
    if d in {"veg", "vegetarian"}:
        return "veg"
    if d in {"jain", "jainfriendly"}:
        return "jain"
    if d in {"egg", "eggetarian", "eggitarian"}:
        return "eggetarian"
    if d in {"nonveg", "nonvegetarian", "all", "omnivore"}:
        return "nonveg"
    raise ValueError(f"Unsupported diet '{diet}'. Allowed: {', '.join(VALID_DIETS)}")


def detect_prompt_injection(text: str | None) -> bool:
    if not text:
        return False
    return any(pattern.search(text) for pattern in PROMPT_INJECTION_PATTERNS)


def get_city_center(city: str | None) -> tuple[float, float]:
    norm = normalize_city(city)
    center = CITY_CENTERS.get(norm, CITY_CENTERS["Bengaluru"])
    return float(center["lat"]), float(center["lng"])
