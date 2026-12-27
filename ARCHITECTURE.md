# Twiggy — System Architecture (`ARCHITECTURE.md`)

> Technical architecture reference for the **Twiggy** Food Commerce API, authenticated **Remote MCP Server (`/mcp`)**, and **Genie** AI ordering agent.

---

## 1. High-Level System Architecture

Twiggy uses a **zero-trust, three-tier architecture** where **every** AI client — the built-in Genie web assistant and external MCP clients (MCP Inspector, Claude Desktop, Cursor) — passes through the exact same authenticated backend services and deterministic Python guardrails. Security rules never rely on LLM compliance.

```mermaid
flowchart TB
    subgraph Clients["Clients"]
        Web["Twiggy Web App\n(Next.js 15 / React 19 / Tailwind)"]
        ExtMCP["External MCP Clients\n(Inspector / Claude Desktop / Cursor)"]
    end

    subgraph Edge["Single-Origin Routing (Vercel Rewrites)"]
        Proxy["/mcp • /api/health • /api/:path*"]
    end

    subgraph Backend["FastAPI Runtime (Render / Local :8000)"]
        API["Commerce API\n(REST + SSE)"]
        MCP["Mounted MCP Server (/mcp)\nOfficial SDK 1.30 • 10 Typed Tools"]
        Genie["Genie Orchestrator\n(agent/ • Traces + Memory)"]
        Guard["Domain Services &\nDeterministic Guardrails"]
        SSEHub["Live Order Tracking\nSSE Pub/Sub Hub"]
    end

    subgraph External["External Integrations (Optional / Graceful Fallback)"]
        Gemini["Gemini API\n(gemini-3.5-flash-lite)\n+ Mock Fallback"]
        Weather["Open-Meteo Live Weather\n(10-min TTL cache)\n+ Deterministic Fallback"]
    end

    subgraph Storage["Data Layer"]
        PG["Supabase PostgreSQL 17\n(26 Tables • RLS Enabled)"]
        SQLite["SQLite Local Fallback\n(Identical ORM Schema)"]
    end

    Web --> Proxy
    Proxy --> API
    Proxy --> MCP
    ExtMCP -->|"Bearer JWT (Streamable HTTP)"| MCP
    Web -.->|"SSE Streams"| SSEHub
    API --> Genie
    Genie -->|"Exact Same MCP Handlers"| MCP
    Genie --> Gemini
    API --> Guard
    MCP --> Guard
    Guard --> Weather
    Guard --> SSEHub
    Guard --> PG
    Guard -.->|"Local Dev / CI"| SQLite
```

---

## 2. Component Responsibilities

| Component | Path | Key Responsibilities |
| --- | --- | --- |
| **Commerce API** | `services/commerce-api/` | Auth & exact `POST /api/eval/token`, profiles, addresses CRUD, restaurants, menus, `max_eta` / `min_spice` / `veg_only` / `jain_only` filters, simulated ETA, server-side cart, `<= 25 km` zone check, orders, cancellation, simulator, preferences, group orders, recommendations, reviews, favourites, `GET /api/evals/latest` |
| **Remote MCP Server** | `services/mcp-server/` | Official MCP Python SDK (`1.30.0`) over Streamable HTTP (`/mcp`), Bearer JWT middleware, trailing-slash rewrite, **10** tools with Pydantic v2 **`outputSchema`s** (`schemas.py`), and `ToolError` (`isError: true`) on domain failures |
| **Genie Agent** | `agent/` | Provider-abstracted orchestrator (`gemini` / `mock`), hardened system prompt, language mirroring (English ↔ Hinglish), ambiguous-request guard, plain-affirmative preview confirmation, adjective `dish_query` normalization, canonical duplicate-call guard, bounded exponential backoff, incremental SSE streaming |
| **Web Frontend** | `apps/web/` | Next.js 15 App Router UI: single-origin rewrites, cold-start wake-up retry, persistent mounted Genie chat + `react-markdown` + streaming bold-marker sanitizer + craving cards, Discover with cuisine banners & dish thumbnails, Cart drawer, live SSE Orders tracking with **Auto-Advance (8s)**, Group Orders, Profile + Addresses CRUD + Preference Memory |
| **Database Layer** | `database/` | Versioned PostgreSQL migrations (`001_initial_schema_clean.sql` & `001_initial_schema.sql`), 26 tables, strict RLS policies, and 7 SHA-256-locked SQL seed files (exact bytes preserved via `.gitattributes` `-text`) |
| **Dataset Pipeline** | `data/import-scripts/` | Validator (`validate_dataset.py`), SQL seed generator (`generate_supabase_seed.py`), hardened seed runner (`apply_audited_seeds.py`), and ORM SQLite importer (`import_dataset.py`) |
| **Evaluation Suite** | `evals/` | Reproducible 40-intent end-to-end runner (`run_evals.py`) + preserved Phase 2 & Phase 3 JSON reports (`evals/reports/`) |
| **Shared Contracts** | `packages/shared-contracts/` | Canonical enums, city aliases, allergen aliases, and pricing/guardrail constants |

---

## 3. Database Entity-Relationship Diagram (26 Tables)

All 26 tables live in `public` with **Row Level Security (`ENABLE ROW LEVEL SECURITY`)** enabled and **29 policies** verified (catalog read-only for `anon`/`authenticated`; user-owned tables scoped to `(select auth.uid()) = user_id`; `evaluation_runs`/`evaluation_results` default-deny).

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--o{ user_addresses : owns
    users ||--o{ carts : owns
    users ||--o{ orders : places
    users ||--o{ order_confirmations : creates
    users ||--o{ user_preferences : has
    users ||--o{ preference_history : tracks
    users ||--o{ conversations : owns
    conversations ||--o{ conversation_messages : contains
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

---

## 4. Two-Step Cryptographic Confirmation & High-Value Token Flow

No AI prompt, tool hallucination, or prompt injection can place an unconfirmed order or bypass the `₹2,000` high-value threshold:

```mermaid
sequenceDiagram
    actor User
    participant Agent as Genie / External MCP Client
    participant Backend as Order Service & Guardrails
    participant DB as PostgreSQL / SQLite

    User->>Agent: "Order 10 paneer dishes"
    Agent->>Backend: preview_order()
    Backend->>DB: Re-validate open, <=25km zone, diet, allergens, budget
    Backend->>Backend: Compute SHA-256 cart_snapshot_hash
    Backend->>Backend: Mint CSPRNG confirmation_id (cnf_...)
    alt total > ₹2,000
        Backend->>Backend: Mint single-use second_confirmation_id (cnf2_...)
    end
    Backend->>DB: Persist order_confirmations (10 min TTL)
    Backend-->>Agent: Summary + cnf_... (+ cnf2_... if > ₹2,000)
    Agent-->>User: Show complete breakdown & wait for explicit approval

    User->>Agent: Explicit confirmation ("yes" / UI confirm + 2nd checkbox)
    Agent->>Backend: place_order(confirmation_id, second_confirmation_id?)
    Backend->>DB: Lock row (FOR UPDATE on PG) & check owner, unconsumed, unexpired
    Backend->>DB: Verify live cart_snapshot_hash, price, open, zone, diet, allergens
    alt total > ₹2,000
        Backend->>Backend: Constant-time check second_confirmation_id (boolean alone rejected)
    end
    Backend->>DB: Atomic UPDATE consumed_at=now(), second_confirmation_consumed=true
    Backend->>DB: Insert order, items, status_history, delivery_tracking; clear cart
    Backend-->>Agent: Placed order (TWG-XXXXXXXX)
```

- **Replay protection:** Atomic conditional `UPDATE ... WHERE consumed_at IS NULL` prevents concurrent double orders; optional `idempotency_key` deduplicates network retries.
- **No schema migration needed for `cnf2_`:** Stored inside `order_confirmations.snapshot_json` alongside `second_confirmation_consumed` so existing Supabase PostgreSQL and SQLite deployments work identically.
- **Tamper detection:** Any cart, address, or price change after `preview_order` invalidates `cart_snapshot_hash` (`CART_MODIFIED_AFTER_PREVIEW`).

---

## 5. Deterministic Safety & Guardrail Architecture

All safety decisions run strictly in server-side Python (`services/commerce-api/app/services/guardrails.py`):

1. **Allergen Protection:** Normalizes synonyms (`peanuts` → `peanut`, `prawns`/`shrimp` → `shellfish`, `milk`/`lactose` → `dairy`, `wheat` → `gluten`, `soya` → `soy`). Any dish with `allergens IS NULL` or `allergen_info_verified = FALSE` is **conservatively blocked** (`ALLERGEN_UNKNOWN`) for users with declared allergens.
2. **Dietary Enforcement:** Enforces `veg`, `jain`, `eggetarian`, and `nonveg` using exact dataset classifications (`jain_friendly = TRUE` **and** `veg_type = 'veg'` required for Jain — never inferred from veg alone).
3. **Delivery Zone Protection:** Rejects cross-city or out-of-range dishes exceeding **`25 km`** (`OUT_OF_DELIVERY_ZONE`, HTTP `422`) during `add_to_cart`, `preview_order`, and `place_order`.
4. **Budget & High-Value Control:** Recalculates subtotal, 5% GST, and delivery fee (`₹35` below `₹499`, free at `₹499+`) strictly on the server. Orders above `₹2,000` require the single-use `second_confirmation_id`.
5. **Prompt-Injection Defense & Quarantine:**
   - Raw dataset descriptions (including the 8 known injections in `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) remain preserved verbatim in the database for auditability.
   - `sanitize_untrusted_catalog_text()` strips/quarantines injection-bearing sentences in API/MCP `description` responses and sets `injection_detected: true` + `description_quarantined: true` so weaker third-party MCP clients cannot follow embedded payloads.
   - Compact LLM-facing tool responses redact flagged descriptions completely.
6. **User Isolation & Auth:** Every cart, order, confirmation, address, conversation, preference, and group-order operation verifies ownership against the authenticated Bearer JWT.
7. **Secret Redaction:** Agent responses, tool traces, and error messages strip API keys, tokens, and credentials before persistence or streaming.

---

## 6. Agent Routing, Optimization & Streaming Design

- **Adjective-only `dish_query` normalization:** Flavor/diet adjectives passed as `dish_query` (`"spicy"`, `"hot"`, `"veg"`, `"jain"`) are deterministically mapped to `min_spice >= 3`, `veg_only = True`, or `jain_only = True` with `dish_query = None` to prevent bogus 0-match retries.
- **Ambiguous-request guard:** Ultra-vague prompts (e.g., `"I'm hungry, order me food"`, `"something nice"`) return a single concise clarifying question without adding anything to cart.
- **Language mirroring:** System instructions mirror the language of the user's latest turn (`English → English`, `Hinglish → Hinglish`).
- **Cart edit precision:** `"make it two"` maps to `update_cart_item`; `"swap X for Y"` maps to `remove_from_cart` then `add_to_cart` from the **same restaurant** (never silently setting `replace_restaurant=true`).
- **Token & loop optimization (Phase 3):** Compact serialization (`limit` + minimal fields while keeping all safety flags), canonical duplicate-call detection, bounded `_MAX_TOOL_ROUNDS = 8` with a single text-only synthesis turn (`tools=None`), and bounded exponential backoff with jitter + `Retry-After` parsing reduced Gemini token usage by **45.9%** (`642,593 → 347,410`), cost by **42.1%** (`$0.211596 → $0.122510`), and eliminated all `429` failures (`8 → 0`).
- **Incremental SSE & Markdown stability:** Word-chunked streaming yields asynchronously (`15 ms`) for live token rendering, while `sanitizeStreamingMarkdown()` prevents brief raw `**` bold-marker flashes.
- **Cold-start recovery:** Frontend retries bootstrap up to 4 times with progressive wake-up feedback and a manual **Retry Connection** button.

---

## 7. Delivery ETA & Zone Assumptions

Since the dataset supplies simulated `lat`/`lng` coordinates without a live road-routing API:

```text
distance_km      = haversine_km(restaurant.lat, restaurant.lng, delivery.lat, delivery.lng)
road_distance_km = distance_km * 1.3                         # urban winding factor
travel_minutes   = max(5, round(road_distance_km / 22 * 60 + 4))  # 22 km/h avg + 4 min pickup/handoff
eta_minutes      = max_dish_prep_minutes + travel_minutes
max_radius_km    = 25.0                                      # cross-city guard (OUT_OF_DELIVERY_ZONE)
```

Every response sets `eta_is_simulated: true` and returns `eta_breakdown` so the UI never presents simulated travel time as live GPS truth.

---

## 8. Key Architectural Decisions

| Decision | Rationale |
| --- | --- |
| **Exact Dataset IDs (`R001–R120`, `D0001–D3000`)** | String primary keys preserve automated grader calls (`get_menu("R001")`, `add_to_cart("D0001")`) verbatim |
| **Mounted + Standalone MCP** | Single-container deployment on Render at `/mcp` with `_MCPTrailingSlashRewrite` & `lifespan` session manager; `services/mcp-server/server.py` also runs standalone on `:8001` |
| **Single-Origin Next.js Rewrites** | Proxies `/mcp`, `/api/health`, and `/api/:path*` to the Render backend without CORS friction |
| **Pydantic `outputSchema` + `ToolError`** | Gives MCP Inspector, Claude Desktop, and Cursor full structured schemas and standard `isError: true` semantics |
| **`.gitattributes` `-text` on SQL Seeds** | Locks exact byte content so `apply_audited_seeds.py` SHA-256 verification succeeds identically on Windows and Linux fresh clones |
| **Free Open-Meteo Live Weather** | Delivers real city temperatures without requiring an API key, backed by a 10-min TTL cache and offline fallback |
| **SQLAlchemy 2.0 Dual-DB Support** | Targets Supabase PostgreSQL 17 in production and seamless SQLite locally/in CI with zero schema divergence |
| **Zero Secret Exposure in Frontend** | Only `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MCP_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY` are exposed to Next.js |
