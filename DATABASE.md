# Database Schema & Dataset Audit (`DATABASE.md`)

## Engine & Portability

- **Production:** Supabase PostgreSQL 17 (`<your-project-ref>`)
- **Migration:** [`database/migrations/001_initial_schema_clean.sql`](database/migrations/001_initial_schema_clean.sql) (fresh DB; original [`001_initial_schema.sql`](database/migrations/001_initial_schema.sql) retained for re-runs)
- **Seeds:** [`database/seeds/001_restaurants.sql`](database/seeds/001_restaurants.sql) + `002_dishes_part1..6.sql` (applied via `data/import-scripts/apply_audited_seeds.py`)
- **Local Dev / CI Fallback:** SQLite (`data/processed/twiggy_local.db`) using the identical SQLAlchemy 2.0 ORM schema (`services/commerce-api/app/models/entities.py`).

## Tables (26 Total)

- **Identity & Profile:** `users`, `user_profiles`, `user_addresses`
- **Catalog:** `restaurants`, `restaurant_hours`, `dishes` (exact IDs `R001`–`R120` & `D0001`–`D3000`)
- **Commerce:** `carts`, `cart_items`, `order_confirmations`, `orders`, `order_items`, `order_status_history`, `delivery_tracking`
- **Memory & AI:** `user_preferences`, `preference_history`, `conversations`, `conversation_messages`
- **Group Orders:** `group_orders`, `group_order_members`, `group_order_items`, `group_invitations`
- **Evals:** `evaluation_runs`, `evaluation_results`
- **Product Polish:** `reviews`, `favourites`, `recent_searches`

## RLS Strategy

- Row Level Security (`ENABLE ROW LEVEL SECURITY`) is enabled on **every table** in `public`.
- Catalog tables (`restaurants`, `restaurant_hours`, `dishes`, `reviews`) allow read-only `SELECT` to `anon` and `authenticated`.
- All user-owned tables enforce `(select auth.uid()) = user_id` with `TO authenticated` and `WITH CHECK` on updates.
- `group_order_members` policy avoids self-referential recursion by checking `user_id` or `group_orders.owner_user_id`.

## Dataset Verification Findings

- **120** restaurants (`20` per city across `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Pune`, `Chennai`).
- **3,000** dishes (`25` per restaurant), `0` nulls, `0` orphans, `0` JSON/CSV discrepancies.
- **9** closed restaurants (`R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`).
- **8** prompt-injection descriptions preserved verbatim (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`).
- **`spice_level`:** `0`–`5` (`CHECK` constraint adjusted from README text `1–5` to match actual data).
- **Allergen unknowns:** `dishes.allergens IS NULL` or `allergen_info_verified = FALSE` is conservatively blocked for users with declared allergens.
