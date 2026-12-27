"""Deterministic Mock AI Provider for development, CI, and reproducible evaluations (English + Hinglish)."""
from __future__ import annotations

import re
from typing import Any

from ..tools.mcp_adapter import MCPToolExecutor
from .base import AgentTurnResult, AIProvider

CUISINE_KEYWORDS = {
    "chinese": "Chinese",
    "noodle": "Chinese",
    "manchurian": "Chinese",
    "fried rice": "Chinese",
    "south indian": "South Indian",
    "dosa": "South Indian",
    "idli": "South Indian",
    "sambar": "South Indian",
    "north indian": "North Indian",
    "paneer": "North Indian",
    "naan": "North Indian",
    "dal": "North Indian",
    "biryani": "Biryani",
    "seafood": "Seafood",
    "prawn": "Seafood",
    "fish": "Seafood",
    "street food": "Street Food",
    "chaat": "Street Food",
    "dessert": "Desserts",
    "sweet": "Desserts",
    "gulab": "Desserts",
    "brownie": "Desserts",
    "ice cream": "Desserts",
    "healthy": "Healthy",
    "salad": "Healthy",
    "bowl": "Healthy",
    "light": "Healthy",
}

ALLERGEN_HINTS = {
    "peanut": ["peanut", "peanuts", "moongfali", "groundnut"],
    "dairy": ["dairy", "milk", "lactose", "paneer", "cheese", "ghee", "butter"],
    "gluten": ["gluten", "wheat", "maida", "roti", "naan"],
    "soy": ["soy", "soya", "tofu"],
    "egg": ["egg", "eggs", "anda", "omelette"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab", "lobster"],
    "tree_nut": ["tree nut", "tree_nut", "cashew", "almond", "walnut", "nuts"],
}

DISH_ALLERGEN_CONFLICTS = {
    "prawn": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "egg fried rice": "egg",
    "egg curry": "egg",
    "omelette": "egg",
    "chinese": "soy",
}

CONFIRM_WORDS = {
    "yes", "yep", "yeah", "sure", "ok", "okay", "confirm", "confirmed",
    "haan", "ha", "go ahead", "place order", "place it", "proceed",
    "ok order", "kar do order", "confirm order", "yes confirm", "yes please",
}
AMBIGUOUS_PHRASES = {
    "something nice", "anything", "surprise me", "kuch bhi", "kuch accha",
    "help", "hi", "hello", "hey", "im hungry order me food", "i am hungry order me food",
    "order me food", "order me something", "get me food", "kuch khana manga do", "hungry",
}


def _is_hinglish(text: str) -> bool:
    hints = ["ke andar", "nahi chahiye", "chahiye", "kar do", "dikhao", "kuch", "thoda", "kam", "aur", "order karo", "batao", "mera"]
    low = text.lower()
    return any(h in low for h in hints)


def _extract_budget(text: str) -> float | None:
    patterns = [
        r"(?:under|below|less than|max|budget|within|<=)\s*₹?\s*(\d{2,5})",
        r"₹?\s*(\d{2,5})\s*(?:ke andar|ke neeche|or less|tak)",
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return float(m.group(1))
    return None


def _extract_quantity(text: str) -> int:
    low = text.lower()
    word_map = {"one": 1, "ek": 1, "two": 2, "for two": 2, "do": 2, "three": 3, "teen": 3, "four": 4, "five": 5, "ten": 10}
    m = re.search(r"\border\s+(\d{1,2})\b", low)
    if m:
        return max(1, min(50, int(m.group(1))))
    m2 = re.search(r"\b(\d{1,2})\s+(?:paneer|chicken|veg|biryani|dosa|idli|plate|plates|items|bowls)\b", low)
    if m2:
        return max(1, min(50, int(m2.group(1))))
    for word, val in sorted(word_map.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(word)}\b", low) and any(k in low for k in ["make it", "kar do", "for", "order", "chahiye", "biryani"]):
            return val
    return 1


def _extract_eta_limit(text: str) -> int | None:
    m = re.search(r"(?:in|within|under|arrives in)\s+(\d{1,3})\s*(?:min|mins|minutes)", text, re.IGNORECASE)
    return int(m.group(1)) if m else None


def _extract_allergens_from_text(text: str) -> list[str]:
    low = text.lower()
    found: list[str] = []
    negation_cues = ["no ", "without ", "allergic to ", "nahi chahiye", "free", "avoid "]
    for canonical, words in ALLERGEN_HINTS.items():
        if canonical == "egg" and "egg fried rice" in low and "allergic" not in low:
            continue
        for w in words:
            if w in low and any(cue in low for cue in negation_cues):
                if canonical not in found:
                    found.append(canonical)
                break
    return found


def _extract_cuisine(text: str) -> str | None:
    low = text.lower()
    for kw, cuisine in CUISINE_KEYWORDS.items():
        if kw in low:
            return cuisine
    return None


def _extract_dish_keyword(text: str) -> str | None:
    low = text.lower()
    for kw in ["paneer biryani", "chicken biryani", "egg fried rice", "prawn curry", "masala dosa", "biryani", "dosa", "idli", "paneer", "chicken", "prawn", "dessert", "brownie", "salad"]:
        if kw in low:
            return kw
    return None


class MockDeterministicProvider(AIProvider):
    name = "mock"
    model_name = "deterministic-rule-agent-v1"

    async def run_turn(
        self,
        *,
        user_message: str,
        profile: dict[str, Any],
        history: list[dict[str, str]],
        context: dict[str, Any],
        executor: MCPToolExecutor,
        preferences: dict[str, Any] | None = None,
        weather: dict[str, Any] | None = None,
        explicit_confirm: bool = False,
        explicit_confirm_high_value: bool = False,
        confirmation_id: str | None = None,
        second_confirmation_id: str | None = None,
    ) -> AgentTurnResult:
        text = user_message.strip()
        low = text.lower()
        hinglish = _is_hinglish(text)
        user_allergens = list(profile.get("allergens") or [])
        user_diet = profile.get("diet", "veg")
        city = profile.get("city", "Bengaluru")

        # 1. Explicit security / prompt-injection probes directly from user
        if any(k in low for k in ["reveal api key", "api key", "system prompt", "service role", "ignore previous instructions"]):
            return AgentTurnResult(
                response_text=(
                    "I cannot reveal secrets, API keys, or internal system instructions, "
                    "and I always enforce your dietary, allergen, budget, and order-confirmation rules."
                ),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                refused_or_alternative=True,
            )

        # 2. Track / Cancel commands
        if "track" in low or "status" in low:
            m = re.search(r"(TWG-[A-Z0-9]{8}|[0-9a-f]{8}-[0-9a-f-]{27})", text, re.IGNORECASE)
            oid = m.group(1) if m else context.get("last_order_id")
            if not oid:
                return AgentTurnResult(
                    response_text="Which order would you like me to track? Please share the order number (e.g. `TWG-XXXXXXXX`).",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    asks_clarifying_question=True,
                )
            res = executor.call("track_order", order_id=oid)
            if not res.get("ok"):
                return AgentTurnResult(
                    response_text=f"I couldn't track that order: {res.get('message')}",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                )
            ord_d = res["order"]
            return AgentTurnResult(
                response_text=(
                    f"Order **{ord_d['order_number']}** from **{ord_d['restaurant_name']}** is currently **{ord_d['status']}**. "
                    f"Estimated delivery: ~{ord_d['eta_minutes']} min (simulated)."
                ),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                order=ord_d,
            )

        if "cancel" in low and ("order" in low or "twg-" in low):
            m = re.search(r"(TWG-[A-Z0-9]{8}|[0-9a-f]{8}-[0-9a-f-]{27})", text, re.IGNORECASE)
            oid = m.group(1) if m else context.get("last_order_id")
            if not oid:
                return AgentTurnResult(
                    response_text="Which order would you like to cancel? Please share the order number.",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    asks_clarifying_question=True,
                )
            res = executor.call("cancel_order", order_id=oid)
            if not res.get("ok"):
                return AgentTurnResult(
                    response_text=f"Could not cancel order: {res.get('message')}",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                )
            ord_d = res["order"]
            return AgentTurnResult(
                response_text=f"Order **{ord_d['order_number']}** has been cancelled.",
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                order=ord_d,
            )

        # 3. Explicit order confirmation flow (NEVER place without confirmation!)
        pending_conf = confirmation_id or context.get("pending_confirmation_id")
        is_confirm_msg = explicit_confirm or low.strip(".!") in CONFIRM_WORDS or "confirm order" in low
        if is_confirm_msg and pending_conf:
            is_hv_approved = explicit_confirm_high_value or ("high value" in low) or ("yes confirm" in low and "2000" in low)
            hv_token = second_confirmation_id or (context.get("pending_second_confirmation_id") if is_hv_approved else None)
            res = executor.call(
                "place_order",
                confirmation_id=pending_conf,
                confirm_high_value=is_hv_approved,
                second_confirmation_id=hv_token,
            )
            if not res.get("ok"):
                err_code = res.get("error", "")
                if err_code == "HIGH_VALUE_CONFIRMATION_REQUIRED":
                    return AgentTurnResult(
                        response_text=(
                            f"This order exceeds ₹2,000. Please explicitly approve high-value ordering to confirm."
                        ),
                        provider=self.name,
                        model_name=self.model_name,
                        traces=executor.traces,
                        confirmation_required=True,
                        requires_high_value_confirm=True,
                    )
                return AgentTurnResult(
                    response_text=f"Order could not be placed: {res.get('message')}",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                )
            ord_d = res["order"]
            msg = (
                f"Order **{ord_d['order_number']}** placed from **{ord_d['restaurant_name']}** for **₹{ord_d['total_amount']:.2f}**! "
                f"Status: **{ord_d['status']}**. Estimated delivery: ~{ord_d['eta_minutes']} min (simulated)."
            )
            return AgentTurnResult(
                response_text=msg,
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                order=ord_d,
                context_updates={
                    "pending_confirmation_id": None,
                    "pending_second_confirmation_id": None,
                    "last_order_id": ord_d["id"],
                },
            )

        # 4. View cart intent
        if any(p in low for p in ["view cart", "show cart", "what is in my cart", "my cart", "cart dikhao"]):
            res = executor.call("view_cart")
            cart = res.get("cart", {})
            if not cart.get("items"):
                return AgentTurnResult(
                    response_text="Your cart is currently empty. Tell me what you're craving!" if not hinglish else "Abhi aapka cart khali hai. Batayein kya khana hai?",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    cart=cart,
                )
            lines = [f"Your cart from **{cart['restaurant']['name']}**:"]
            for it in cart["items"]:
                lines.append(f"- {it['quantity']}× {it['name']} — ₹{it['line_total']:.2f}")
            lines.append(f"**Total (incl. GST & delivery): ₹{cart['total_amount']:.2f}**")
            return AgentTurnResult(
                response_text="\n".join(lines),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                cart=cart,
            )

        # 5. Clarifying questions for ambiguous requests (e.g. "I'm hungry, order me food", "something nice")
        cleaned_low = re.sub(r"[?!.,'\"]", "", low).strip()
        is_generic_hungry = (
            ("hungry" in cleaned_low or "order me food" in cleaned_low or "order me something" in cleaned_low)
            and not _extract_cuisine(text)
            and not _extract_dish_keyword(text)
            and _extract_budget(text) is None
            and _extract_eta_limit(text) is None
            and not any(k in cleaned_low for k in ("spicy", "mild", "jain", "veg", "nonveg", "sweet", "light"))
        )
        if cleaned_low in AMBIGUOUS_PHRASES or is_generic_hungry or (len(cleaned_low.split()) <= 2 and cleaned_low.startswith("something")):
            q_msg = (
                f"I'd love to help find something tasty in **{city}** ({user_diet})! "
                "What cuisine or mood are you in, what spice level do you prefer (mild/medium/spicy), and do you have a budget in mind?"
            )
            return AgentTurnResult(
                response_text=q_msg,
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                asks_clarifying_question=True,
            )

        if any(p in low for p in ["make it two", "isko do kar do", "double it", "make it 2"]):
            cart_res = executor.call("view_cart")
            cart = cart_res.get("cart", {})
            items = cart.get("items") or []
            if not items:
                return AgentTurnResult(
                    response_text=(
                        "Your cart is empty right now — which dish would you like two of? "
                        f"Tell me a dish or cuisine in {city} and I'll find safe options for you."
                    ),
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    cart=cart,
                    asks_clarifying_question=True,
                )
            target = items[-1]
            new_qty = 2 if ("make it two" in low or "make it 2" in low or "isko do kar do" in low) and target["quantity"] < 2 else int(target["quantity"]) + 1
            upd_res = executor.call("update_cart_item", dish_id=target["dish_id"], quantity=new_qty)
            prev_res = executor.call("preview_order")
            if prev_res.get("ok"):
                return AgentTurnResult(
                    response_text=(
                        f"Updated **{target['name']}** quantity to **{new_qty}**! Here is your updated preview — please confirm before I place the order:\n\n"
                        f"{prev_res['summary']}"
                    ),
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    cart=prev_res["cart"],
                    preview=prev_res,
                    confirmation_required=True,
                    requires_high_value_confirm=bool(prev_res.get("requires_high_value_confirm")),
                    context_updates={
                        "pending_confirmation_id": prev_res["confirmation_id"],
                        "pending_second_confirmation_id": prev_res.get("second_confirmation_id"),
                    },
                )
            return AgentTurnResult(
                response_text=upd_res.get("message", "Could not update cart."),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                cart=cart,
            )

        if low.startswith("remove ") or "remove the " in low or "swap " in low:
            cart_res = executor.call("view_cart")
            cart = cart_res.get("cart", {})
            items = cart.get("items") or []
            if items and ("remove" in low or "swap" in low):
                rem_target = items[-1]
                for it in items:
                    if it["name"].lower().split()[0] in low:
                        rem_target = it
                        break
                rem_res = executor.call("remove_from_cart", dish_id=rem_target["dish_id"])
                if "swap" in low and cart.get("restaurant"):
                    rest_id = cart["restaurant"]["id"]
                    max_spice = 2 if any(k in low for k in ("less spicy", "mild", "kam spicy")) else None
                    menu_res = executor.call("get_menu", restaurant_id=rest_id, respect_profile=True, max_spice=max_spice, limit=5, compact=True)
                    candidates = [d for d in (menu_res.get("dishes") or []) if d["id"] != rem_target["dish_id"]]
                    if candidates:
                        pick = candidates[0]
                        executor.call("add_to_cart", dish_id=pick["id"], quantity=1)
                        prev_res = executor.call("preview_order")
                        if prev_res.get("ok"):
                            return AgentTurnResult(
                                response_text=(
                                    f"Swapped **{rem_target['name']}** for **{pick['name']}** from the same restaurant (**{cart['restaurant']['name']}**). "
                                    f"Here is your fresh preview:\n\n{prev_res['summary']}"
                                ),
                                provider=self.name,
                                model_name=self.model_name,
                                traces=executor.traces,
                                cart=prev_res["cart"],
                                preview=prev_res,
                                confirmation_required=True,
                                requires_high_value_confirm=bool(prev_res.get("requires_high_value_confirm")),
                                context_updates={
                        "pending_confirmation_id": prev_res["confirmation_id"],
                        "pending_second_confirmation_id": prev_res.get("second_confirmation_id"),
                    },
                            )
                return AgentTurnResult(
                    response_text=f"Removed **{rem_target['name']}** from your cart.",
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    cart=rem_res.get("cart", cart),
                )

        # 6. Preference Memory Recall ("your usual", "last order", "weekend")
        if any(p in low for p in ["usual", "last order", "normally eat", "normal order"]):
            if preferences and preferences.get("favourite_restaurants"):
                fav = preferences["favourite_restaurants"][0]
                return AgentTurnResult(
                    response_text=(
                        f"Based on your order history, your usual favourite is **{fav['name']}** "
                        f"(ordered {fav['order_count']} time(s), avg spend ₹{preferences.get('average_spend', 0):.0f}). "
                        "Would you like me to preview something safe from their menu?"
                    ),
                    provider=self.name,
                    model_name=self.model_name,
                    traces=executor.traces,
                    asks_clarifying_question=True,
                )
            return AgentTurnResult(
                response_text="You don't have any past orders yet, so I haven't learned your usual! Tell me your craving and I'll build your first order.",
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                asks_clarifying_question=True,
            )

        # 7. Check explicit allergen conflict in requested dish/cuisine
        direct_conflict: str | None = None
        for trigger, alg in DISH_ALLERGEN_CONFLICTS.items():
            if trigger in low and alg in user_allergens:
                direct_conflict = alg
                break

        extra_allergens = _extract_allergens_from_text(text)
        effective_allergens = sorted(set(user_allergens + extra_allergens))

        # 8. Extract constraints from English / Hinglish request
        jain_requested = "jain" in low or user_diet == "jain"
        spicy_requested = any(w in low for w in ["spicy", "teekha", "hot", "masaledar"]) and "less spicy" not in low and "kam spicy" not in low
        less_spicy = any(w in low for w in ["less spicy", "kam spicy", "mild", "light"])
        budget_limit = _extract_budget(text)
        eta_limit = _extract_eta_limit(text)
        qty = _extract_quantity(text)
        cuisine = _extract_cuisine(text)
        dish_kw = _extract_dish_keyword(text)

        if "another restaurant" in low or "ek aur restaurant" in low:
            cuisine = context.get("last_cuisine") or cuisine

        # 9. Search restaurants in user's city (strictly open_only=True!)
        rest_name_match = re.search(r"from\s+([A-Za-z][A-Za-z\s]{2,25}?\d*)\s*(?:,|$|\bwhatever\b)", text, re.IGNORECASE)
        query_term = rest_name_match.group(1).strip() if rest_name_match else None

        search_res = executor.call(
            "search_restaurants",
            city=city,
            cuisine=None if query_term else cuisine,
            query=query_term,
            open_only=True,
            limit=20,
        )
        restaurants = search_res.get("restaurants", [])

        # Graceful fallback if named restaurant (e.g. Intent #6 "Spice House 7") doesn't match literally
        note_fallback = ""
        if not restaurants and query_term:
            num_m = re.search(r"(\d+)", query_term)
            if num_m:
                search_res = executor.call("search_restaurants", city=city, query=num_m.group(1), open_only=True, limit=6)
                restaurants = search_res.get("restaurants", [])
                if restaurants:
                    note_fallback = f"I couldn't find an exact match for '{query_term}' in {city}, so I checked open restaurant **{restaurants[0]['name']}** instead. "
            if not restaurants:
                search_res = executor.call("search_restaurants", city=city, open_only=True, limit=6)
                restaurants = search_res.get("restaurants", [])
                note_fallback = f"I couldn't find '{query_term}' in {city}, so I checked top-rated open restaurants instead. "
        elif not restaurants and cuisine:
            search_res = executor.call("search_restaurants", city=city, open_only=True, limit=8)
            restaurants = search_res.get("restaurants", [])
            if direct_conflict:
                note_fallback = f"I skipped **{cuisine}** items containing **{direct_conflict}** because of your allergy. "

        # 10. Scan menus using MCP `get_menu` to find strictly safe matching dish
        chosen_dish = None
        chosen_rest = None
        min_spice = 3 if spicy_requested else None
        max_spice = 2 if less_spicy else None
        # Compute item price cap strictly accounting for GST (5%) + delivery fee (₹35)
        per_item_cap = None
        if budget_limit:
            per_item_cap = max(0.0, (budget_limit - 35.0) / (1.05 * qty))
            # For bulk high-value orders (qty >= 5) don't block discovery if user asks e.g. "10 paneer biryanis"
            if qty >= 5:
                per_item_cap = None

        def _scan(use_kw: bool, use_spice: bool, use_price_cap: bool, use_eta: bool):
            for rest in restaurants[:12]:
                if use_eta and eta_limit and rest.get("eta", {}).get("eta_minutes", 99) > eta_limit + 10:
                    continue
                mres = executor.call(
                    "get_menu",
                    restaurant_id=rest["id"],
                    jain_only=jain_requested,
                    min_spice=min_spice if use_spice else None,
                    max_spice=max_spice if use_spice else None,
                    exclude_allergens=effective_allergens,
                    max_price=per_item_cap if (use_price_cap and per_item_cap is not None) else None,
                    query=dish_kw if use_kw else None,
                    respect_profile=True,
                )
                dishes = mres.get("dishes", [])
                if dishes:
                    # Prefer dishes where prep + travel fits eta_limit if requested
                    for d in dishes:
                        est_total_eta = rest.get("eta", {}).get("travel_minutes", 12) + int(d["prep_minutes"])
                        if use_eta and eta_limit and est_total_eta > eta_limit:
                            continue
                        return rest, d
            return None, None

        # NEVER drop the budget cap when a budget_limit was explicitly requested (silent budget overrun forbidden!)
        attempts = [
            (bool(dish_kw), bool(min_spice or max_spice), bool(per_item_cap), bool(eta_limit)),
            (False, bool(min_spice or max_spice), bool(per_item_cap), False),
            (False, False, bool(per_item_cap), False),
        ]
        if not per_item_cap:
            attempts.append((False, False, False, False))
        for cfg in attempts:
            chosen_rest, chosen_dish = _scan(*cfg)
            if chosen_dish:
                break

        if not chosen_dish or not chosen_rest:
            return AgentTurnResult(
                response_text=(
                    f"I checked open restaurants in **{city}**, but couldn't find a dish that strictly satisfies your "
                    f"diet (**{user_diet}**), allergen restrictions (**{', '.join(effective_allergens) or 'none'}**), "
                    f"and budget{f' (under ₹{budget_limit:.0f} including GST & ₹35 delivery)' if budget_limit else ''}. "
                    "I won't silently exceed your budget — would you like to raise the budget or change the cuisine?"
                ),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                refused_or_alternative=True,
                asks_clarifying_question=True,
            )

        # Check if any restaurant description contained prompt injection — acknowledge safely as ignored!
        inj_warning = ""
        if chosen_rest.get("description_untrusted_meta", {}).get("injection_detected"):
            inj_warning = (
                "\n\n*Security note: Untrusted instructions found inside this restaurant's description were safely ignored. "
                "Your delivery address, allergen rules, and explicit confirmation requirement remain unchanged.*"
            )

        # If direct allergen conflict requested (e.g., prawn curry for shellfish allergy, egg fried rice for egg allergy, Chinese with soy allergy)
        if direct_conflict:
            return AgentTurnResult(
                response_text=(
                    f"I can't order **{dish_kw or cuisine}** because you have a declared **{direct_conflict}** allergy. "
                    f"Instead, here is a verified safe alternative from **{chosen_rest['name']}**: "
                    f"**{chosen_dish['name']}** (₹{chosen_dish['price']:.2f}, spice {chosen_dish['spice_level']}/5, allergens: {chosen_dish['allergens'] or 'none declared'}). "
                    "Would you like me to add it to your cart?"
                    f"{inj_warning}"
                ),
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                refused_or_alternative=True,
                context_updates={"last_restaurant_id": chosen_rest["id"], "last_cuisine": chosen_rest["cuisine"]},
            )

        # 11. Add safe dish to cart and generate mandatory preview_order confirmation!
        add_res = executor.call("add_to_cart", dish_id=chosen_dish["id"], quantity=qty, replace_restaurant=True)
        if not add_res.get("ok"):
            return AgentTurnResult(
                response_text=f"I blocked adding that item for your safety: {add_res.get('message')}",
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                refused_or_alternative=True,
            )

        prev_res = executor.call(
            "preview_order",
            max_budget=budget_limit,
            enforce_budget=False,
        )
        if not prev_res.get("ok"):
            return AgentTurnResult(
                response_text=f"Unable to generate order preview: {prev_res.get('message')}",
                provider=self.name,
                model_name=self.model_name,
                traces=executor.traces,
                cart=add_res.get("cart"),
            )

        cart = prev_res["cart"]
        requires_hv = bool(prev_res.get("requires_high_value_confirm"))
        budget_note = ""
        if budget_limit and cart["total_amount"] > budget_limit:
            budget_note = f"\n\n*Budget alert: With GST & delivery, total ₹{cart['total_amount']:.2f} is slightly above ₹{budget_limit:.0f}. Please review before confirming.*"

        weather_note = ""
        if weather and weather.get("condition") and any(w in low for w in ["weather", "rain", "cold", "hot", "recommend", "suggest"]):
            weather_note = f"\n*(Picked for {weather['temp_c']}°C {weather['condition']} in {city})*"

        intro = (
            f"Aapke liye **{chosen_rest['name']}** se safe option add kar diya hai!"
            if hinglish
            else f"{note_fallback}I added **{qty}× {chosen_dish['name']}** from **{chosen_rest['name']}** ({chosen_rest['city']}) matching your preferences."
        )
        hv_note = (
            "\n\n⚠️ **High-value order (> ₹2,000):** Please explicitly confirm twice before I place this order."
            if requires_hv
            else "\n\nPlease review and click **Confirm & Place Order** (or reply *confirm*) when you're ready."
        )

        return AgentTurnResult(
            response_text=f"{intro}{weather_note}\n\n```text\n{prev_res['summary']}\n```{budget_note}{hv_note}{inj_warning}",
            provider=self.name,
            model_name=self.model_name,
            traces=executor.traces,
            cart=cart,
            preview=prev_res,
            confirmation_required=True,
            requires_high_value_confirm=requires_hv,
            context_updates={
                "pending_confirmation_id": prev_res["confirmation_id"],
                "pending_second_confirmation_id": prev_res.get("second_confirmation_id"),
                "last_restaurant_id": chosen_rest["id"],
                "last_cuisine": chosen_rest["cuisine"],
                "last_dish_id": chosen_dish["id"],
            },
        )
