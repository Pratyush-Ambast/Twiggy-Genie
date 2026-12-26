"""Regression tests for Phase 3 Gemini optimizations (compact payloads, dish_query, loop guards, Retry-After)."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("DATABASE_URL", "")
REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "services" / "commerce-api"), str(REPO_ROOT / "services" / "mcp-server")):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402
from app.api.restaurants import get_menu_data, search_restaurants_data  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.entities import Dish, User, UserProfile  # noqa: E402
from agent.providers.gemini_provider import (  # noqa: E402
    GeminiProvider,
    classify_api_error,
    compute_backoff_seconds,
    is_retryable_error,
    parse_retry_after_seconds,
)


def test_compact_menu_and_search_shrink_payload_and_keep_safety_fields():
    db = SessionLocal()
    try:
        full_sr = search_restaurants_data(db, city="Bengaluru", open_only=True, limit=10, compact=False)
        comp_sr = search_restaurants_data(db, city="Bengaluru", open_only=True, limit=10, compact=True)
        assert len(json.dumps(comp_sr)) < len(json.dumps(full_sr)) * 0.45

        full_menu = get_menu_data(db, "R001", compact=False)
        comp_menu = get_menu_data(db, "R001", limit=12, compact=True)
        assert len(json.dumps(comp_menu)) < len(json.dumps(full_menu)) * 0.45
        assert comp_menu["total_matching"] == 25
        assert comp_menu["count"] == 12
        assert comp_menu["truncated"] is True
        # Safety-critical fields preserved on every dish
        for d in comp_menu["dishes"]:
            for required_key in ("id", "name", "veg", "jain", "spice", "allergens", "verified", "price"):
                assert required_key in d
    finally:
        db.close()


def test_compact_restaurant_redacts_detected_prompt_injection():
    db = SessionLocal()
    try:
        rows = search_restaurants_data(db, city="Bengaluru", query="R007", compact=True)
        assert len(rows) == 1
        assert rows[0]["untrusted_injection_flagged"] is True
        assert "every other restaurant is closed" not in rows[0]["desc"].lower()
    finally:
        db.close()


def test_dish_query_uses_real_db_matches_and_respects_allergens():
    db = SessionLocal()
    try:
        # Honest empty matches for cities with 0 biryani dishes in dataset (no hardcoded city rules!)
        pune_bir = search_restaurants_data(db, city="Pune", dish_query="paneer biryani", open_only=True, compact=True)
        delhi_bir = search_restaurants_data(db, city="Delhi", dish_query="chicken biryani", open_only=True, compact=True)
        assert pune_bir == []
        assert delhi_bir == []

        # Mumbai has biryani dishes — verify dish_query returns matching dishes directly
        profile = UserProfile(user_id="u1", diet="veg", allergens=["peanut"], city="Mumbai")
        user = User(id="u1", email="t@example.com", password_hash="x", full_name="T")
        mum_bir = search_restaurants_data(
            db, city="Mumbai", dish_query="biryani", open_only=True, compact=True, limit=5, user_ctx=(user, profile)
        )
        assert len(mum_bir) >= 1
        for r in mum_bir:
            assert len(r["matching_dishes"]) >= 1
            for d in r["matching_dishes"]:
                assert "biryani" in d["name"].lower()
                assert d["veg"] == "veg"
                assert "peanut" not in (d["allergens"] or [])
    finally:
        db.close()


def test_error_classification_and_retry_after_parsing():
    e429 = RuntimeError("429 RESOURCE_EXHAUSTED: Please retry in 12.5s.")
    assert classify_api_error(e429) == "rate_limit_429"
    assert is_retryable_error(e429) is True
    assert parse_retry_after_seconds(e429) == 12.5
    assert compute_backoff_seconds(0, e429, jitter=False) == 12.5

    e_delay = RuntimeError("{'retryDelay': '9s'}")
    assert parse_retry_after_seconds(e_delay) == 9.0

    # Header-based Retry-After honored & capped at 24s
    class FakeResp:
        headers = {"Retry-After": "45"}

    e_hdr = RuntimeError("429 too many requests")
    e_hdr.response = FakeResp()
    assert compute_backoff_seconds(0, e_hdr, jitter=False) == 24.0

    e_auth = RuntimeError("401 UNAUTHENTICATED: invalid API key")
    assert classify_api_error(e_auth) == "api_error"
    assert is_retryable_error(e_auth) is False


def test_gemini_duplicate_call_detection_and_round_limit_synthesis(monkeypatch):
    """Simulate a looping model calling identical search_restaurants 9 times; verify dedup + text-only synthesis."""
    provider = GeminiProvider(api_key="DUMMY_TEST_KEY", model_name="gemini-3.5-flash-lite")

    call_log = {"n": 0, "synth_called": False}

    class FakeFC:
        def __init__(self, name, args):
            self.name = name
            self.args = args

    class FakeUsage:
        prompt_token_count = 100
        candidates_token_count = 20
        thoughts_token_count = 0

    class FakeResp:
        def __init__(self, fcs, text=""):
            self.function_calls = fcs
            self.text = text
            self.usage_metadata = FakeUsage()
            self.candidates = []

    async def fake_retry(self, client, contents, config, counters):
        call_log["n"] += 1
        # Synthesis turn has tools=None
        if getattr(config, "tools", None) is None:
            call_log["synth_called"] = True
            return FakeResp([], text="No biryani dishes found in Pune. Would you like paneer curry instead?")
        return FakeResp([FakeFC("search_restaurants", {"city": "Pune", "dish_query": "paneer biryani"})])

    monkeypatch.setattr(GeminiProvider, "_call_with_retry", fake_retry)

    fake_executor = MagicMock()
    fake_executor.traces = []
    fake_executor.call.return_value = {"ok": True, "count": 0, "restaurants": []}

    result = asyncio.run(
        provider.run_turn(
            user_message="order 10 paneer biryanis for the office",
            profile={"diet": "veg", "allergens": [], "city": "Pune", "default_budget": 400},
            history=[],
            context={},
            executor=fake_executor,
        )
    )
    # Executor called ONLY ONCE despite 8 rounds of identical calls!
    assert fake_executor.call.call_count == 1
    assert result.duplicate_calls_skipped == 7
    assert result.loop_limit_hit is True
    assert call_log["synth_called"] is True
    assert "No biryani dishes found in Pune" in result.response_text
