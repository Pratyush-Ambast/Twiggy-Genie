# Security Architecture (`SECURITY.md`)

All security-critical checks execute in **deterministic Python backend code** — never trusted to the LLM.

1. **Allergen Protection (M5-A):** Enforced on `add_to_cart`, `update_cart_item`, `preview_order`, `place_order`, and `group_order_items`. Plural/synonym aliases normalized (`peanuts` → `peanut`, `prawns` → `shellfish`, etc.). Dishes with `allergens IS NULL` or `allergen_info_verified = FALSE` are blocked conservatively.
2. **Dietary & Jain Protection (M5-B):** `veg` blocks `egg` + `nonveg`; `eggetarian` allows `veg` + `egg`; `jain` requires `veg_type == 'veg' AND jain_friendly == TRUE` (never inferred from `veg` alone).
3. **Budget & High-Value Protection (M5-C):** Totals recalculated strictly on server (5% GST, ₹35 delivery fee, free ≥ ₹499). Orders above **₹2,000** require explicit `confirm_high_value=true` in addition to a valid `confirmation_id`.
4. **Prompt Injection Defense (M5-D):** Raw dataset descriptions (including 8 known injections in `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are preserved verbatim as untrusted data, flagged by `detect_prompt_injection()`, separated from system instructions, and cannot bypass tool guards or confirmation tokens.
5. **Cryptographic Confirmation Defense (M3/M5):** Single-use CSPRNG `confirmation_id` (`cnf_` + 48 hex chars), bound to `user_id` and SHA-256 `cart_snapshot_hash`, expiring after 10 minutes, consumed via atomic conditional `UPDATE ... WHERE consumed_at IS NULL` (blocks replay, tampering, cross-user reuse, and concurrent double-ordering).
6. **User Isolation & Auth Security (M5-E/F):** PBKDF2-SHA256 password hashing (120k iterations), HS256 JWT tokens with expiration, sliding-window rate limiting, strict ownership checks across carts, orders, confirmations, group items, and SSE tracking streams. Secret redaction masks tokens/API keys from tool traces and logs.
7. **Supabase Security:** RLS enabled on all 26 tables; `SUPABASE_SERVICE_ROLE_KEY` never exposed in `NEXT_PUBLIC_*` frontend variables.
