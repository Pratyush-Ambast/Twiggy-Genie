# Twiggy + Genie — Architecture

## 1. System Overview

Twiggy + Genie is a three-tier AI-powered food commerce ecosystem with a shared zero-trust backend and deterministic safety enforcement:

```mermaid
flowchart LR
    User["User (Web / Voice / Hinglish)"] --> Web["apps/web (Next.js + Tailwind + SSE)"]
    ExtAI["External MCP Clients (Inspector / Claude Desktop / Cursor)"] --> MCP["/mcp Streamable HTTP Server"]
    Web --> API["services/commerce-api (FastAPI)"]
    Web --> Genie["agent/ (Genie Orchestrator)"]
    Genie --> MCP
    MCP --> Services["Domain Services & Deterministic Guardrails"]
    API --> Services
    Services --> DB["Supabase PostgreSQL (SQLAlchemy 2.0 + RLS)"]
    Services -.->|"Local Dev Fallback"| SQLite["SQLite (same schema)"]
    Genie --> AI["AI Provider Abstraction (Gemini / Deterministic Mock)"]
    Services --> Context["Context Service (Time + Weather API / Fallback)"]
    Services --> SSE["Live Order Tracking SSE Hub"]
    SSE --> Web
```

## 2. Core Components

| Component | Path | Responsibility |
| --- | --- | --- |
| **Commerce API** | `services/commerce-api/` | FastAPI REST + SSE backend: auth, `/api/eval/token`, profiles, addresses, restaurants, menus, ETA, cart, orders, cancellation, simulator, preferences, group orders, recommendations, reviews, favourites |
| **MCP Server** | `services/mcp-server/` | Official MCP Python SDK over Streamable HTTP (`/mcp`) with per-user Bearer authentication exposing all 8 mandatory tools |
| **Genie Agent** | `agent/` | Provider-abstracted AI agent (`gemini` / `mock`), multi-turn conversation state, Hinglish + English support, prompt-injection hardened system prompts, strict confirmation flow, streaming tool traces |
| **Web Frontend** | `apps/web/` | Next.js App Router + React + TypeScript + Tailwind CSS responsive UI: Genie chat with tool traces & voice, discovery, cart drawer, order preview & confirmation modal, live SSE tracking, group orders, profile & preference memory |
| **Database Layer** | `database/` | Versioned PostgreSQL/Supabase SQL migrations, RLS policies, indexes, and verification scripts |
| **Dataset Pipeline** | `data/import-scripts/` | Deterministic validator & importer for `data/raw/twiggy_genie_v1/` preserving exact IDs (`R001`-`R120`, `D0001`-`D3000`) and raw prompt-injection descriptions |
| **Evaluation Runner** | `evals/` | Executes all 40 intents end-to-end against real API/MCP tools and writes reproducible JSON + Markdown reports |
| **Shared Contracts** | `packages/shared-contracts/` | Shared canonical enums, city aliases, allergen aliases, and error codes |

## 3. Database Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--o{ user_addresses : owns
    users ||--o{ carts : owns
    users ||--o{ orders : places
    users ||--o{ order_confirmations : creates
    users ||--o{ user_preferences : has
    users ||--o{ preference_history : tracks
    users ||--o{ favourites : saves
    users ||--o{ recent_searches : logs
    users ||--o{ reviews : writes
    restaurants ||--o{ restaurant_hours : defines
    restaurants ||--o{ dishes : serves
    restaurants ||--o{ reviews : receives
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : referenced_by
    orders ||--o{ order_items : contains
    orders ||--o{ order_status_history : audits
    orders ||--|| delivery_tracking : tracks
    group_orders ||--o{ group_order_members : includes
    group_orders ||--o{ group_order_items : collects
    group_orders ||--o{ group_invitations : invites
    evaluation_runs ||--o{ evaluation_results : stores
```

## 4. Two-Step Cryptographic Confirmation Architecture

To guarantee no AI agent (Genie or external MCP client) or prompt injection can ever place an unconfirmed order:

1. `preview_order`:
   - Loads authenticated user's cart.
   - Re-validates restaurant `is_open`, dish availability, diet (`veg`/`jain`/`eggetarian`/`nonveg`), allergens (treating unknown allergen metadata conservatively), and user budget.
   - Computes server-side subtotal, GST (5%), delivery fee, and grand total.
   - Computes SHA-256 `cart_snapshot_hash` over `(restaurant_id, sorted(dish_id, qty, unit_price), address_id, grand_total)`.
   - Generates a CSPRNG `confirmation_id` (`cnf_` + 32 hex bytes) and persists it in `order_confirmations` bound to `user_id`, `cart_snapshot_hash`, `expected_total`, `requires_high_value_confirm` (`total > 2000`), and `expires_at` (10 min TTL).
2. `place_order(confirmation_id, confirm_high_value=false)`:
   - Runs inside a database transaction (`SELECT ... FOR UPDATE` on Postgres; atomic `UPDATE ... WHERE consumed_at IS NULL` check everywhere).
   - Verifies confirmation exists, belongs to authenticated `user_id`, is unconsumed, and is unexpired.
   - If `expected_total > 2000`, requires `confirm_high_value=True`.
   - Re-computes live cart hash and re-checks restaurant open status, dish availability, diet, allergens, and price consistency.
   - Atomically marks `consumed_at = now()`, inserts `orders`, `order_items`, `order_status_history`, and `delivery_tracking`, clears the cart, updates preference memory, and returns the created order.
   - Supports optional `idempotency_key` to prevent duplicate orders on network retries.

## 5. Key Architectural Decisions

- **Exact Dataset IDs Preserved**: `restaurants.id` (`R001`–`R120`) and `dishes.id` (`D0001`–`D3000`) use string primary keys matching the assignment specification so automated grading calls (`get_menu("R001")`, `add_to_cart("D0001")`) work verbatim.
- **Canonical Normalization**: `Bangalore` → `Bengaluru`; plural/synonym allergens (`peanuts` → `peanut`, `nuts`/`tree nuts` → `tree_nut`, `prawns`/`shrimp` → `shellfish`, `milk`/`lactose` → `dairy`, `wheat` → `gluten`, `eggs` → `egg`, `soya` → `soy`).
- **Spice Level Range**: Dataset contains `spice_level` values `0`–`5` (README stated `1`–`5`), so the database `CHECK` constraint enforces `0 <= spice_level <= 5`.
- **Single-Host + Standalone MCP**: The official MCP Streamable HTTP app is mounted at `/mcp` inside the FastAPI server for single-container deployment on Render, while `services/mcp-server/server.py` also runs independently.
- **Database Portability**: SQLAlchemy 2.0 models target Supabase PostgreSQL (`DATABASE_URL`) in production and seamlessly support SQLite for fast zero-config local development and CI tests.
- **Zero-Trust Prompt Injection Defense**: Restaurant descriptions (including the 8 known injections in `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are preserved verbatim in the database and strictly wrapped as untrusted JSON data when passed to the AI agent. Security rules run exclusively in backend Python code, never in prompts.
- **No `service_role` in Frontend**: Only `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MCP_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY` are exposed to Next.js.

## 6. Delivery ETA Assumptions

Since the dataset provides simulated `lat`/`lng` coordinates without a live road-routing API:

```text
distance_km = haversine_km(restaurant.lat, restaurant.lng, delivery.lat, delivery.lng)
road_distance_km = distance_km * 1.3  # urban winding factor
travel_minutes = max(5, round(road_distance_km / 22.0 * 60 + 4))  # 22 km/h avg + 4 min pickup/handoff
eta_minutes = max_dish_prep_minutes + travel_minutes
```

Every API response includes `eta_is_simulated: true` and `eta_breakdown` so the UI never presents simulated travel time as live GPS truth.
