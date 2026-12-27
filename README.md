# Twiggy

**AI-Powered Food Commerce Platform, Remote MCP Server (`/mcp`), and Autonomous Ordering Agent (Genie).**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115.12-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15.5.31-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19.1.10-61DAFB?logo=react&logoColor=black)
![MCP](https://img.shields.io/badge/MCP_SDK-1.30.0-6E56CF)
![PostgreSQL](https://img.shields.io/badge/Supabase-PostgreSQL_17-3FCF8E?logo=supabase&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-36%2F36_passing-2EA44F)

Twiggy combines a production-grade food delivery backend, an authenticated **Streamable HTTP Model Context Protocol (MCP)** server with strongly typed Pydantic `outputSchema`s, and **Genie** — a natural-language ordering assistant (English + Hinglish + Voice) that calls the exact same MCP tools exposed to external AI clients like MCP Inspector, Claude Desktop, and Cursor.

> *"Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian."*
>
> Twiggy understands the constraints, filters restaurants server-side, verifies dietary/allergen/zone safety deterministically, computes GST + delivery + simulated ETA, builds the cart, generates a single-use cryptographic confirmation ID, waits for explicit confirmation, places the order atomically, and streams live status updates over SSE.

---

## Highlights & Feature Matrix

### Mandatory Requirements (M1–M6)

| ID | Requirement | Implementation |
| --- | --- | --- |
| **M1** | Auth, Profiles & Eval Token | Signup/login/logout, PBKDF2 + JWT auth, addresses CRUD, diet (`veg`/`nonveg`/`jain`/`eggetarian`), allergens, budget, exact `POST /api/eval/token` contract |
| **M2** | Commerce API | 120 restaurants, 3,000 dishes, search/cuisine/rating/price/spice/veg/Jain/allergen/`max_eta` filters, opening hours, simulated ETA, server-side cart, `<= 25 km` delivery zone enforcement, lifecycle simulator |
| **M3** | Remote MCP Server (`/mcp`) | Official MCP Python SDK (`1.30.0`), Streamable HTTP, per-user Bearer auth, **10 typed tools**, Pydantic `outputSchema`s, `isError: true` on domain errors, single-use `confirmation_id` & `second_confirmation_id` (`> ₹2,000`) |
| **M4** | Genie AI Ordering Agent | Gemini (`gemini-3.5-flash-lite`) + deterministic mock provider, multi-turn memory, clarifying questions for vague requests, plain `"yes"` confirmation handling, cart editing without silent restaurant switches |
| **M5** | Deterministic Security Guardrails | Conservative unknown-allergen blocking, strict diet/Jain/eggetarian enforcement, budget checks, prompt-injection detection & quarantine, user isolation, replay/expiry/tamper protection |
| **M6** | Evaluation Framework | Automated 40-intent end-to-end runner, committed reproducible JSON reports, `GET /api/evals/latest` endpoint, honest Mock vs. Gemini comparison |

### Bonus Features (G1–G8)

- **G1 — Streaming & Tool Traces:** Incremental SSE token streaming (with incomplete `**` Markdown buffering) + collapsible sanitized MCP tool-call traces with secret redaction.
- **G2 — Preference Memory:** Persistent user-scoped history (favourite restaurants, cuisines, average spend) with inspect, edit, and delete controls.
- **G3 — Live Order Tracking:** Real-time SSE tracking with auto-reconnect, manual **Simulate Next Status**, and optional **Auto-Advance (8s)** mode.
- **G4 — Voice Ordering:** Web Speech API microphone input + spoken replies with permission handling and text fallback.
- **G5 — English & Hinglish:** Preserves every dietary/allergen/budget constraint across language switches and mirrors the user's latest message language (no drift).
- **G6 — Group Orders:** Expiring invite links, item ownership, split contributions, combined allergen shield across all members, owner-only finalization.
- **G7 — Time & Live Weather Context:** Time-of-day meal suggestions + free **Open-Meteo** live weather (10-min TTL cache, optional OpenWeather API key, offline fallback).
- **G8 — Product Polish:** Cuisine visual cards & dish thumbnails, interactive craving cards, Discover filters, reviews, favourites, recent searches, reorder, printable receipts, responsive mobile UI, cold-start wake-up retry.

---

## Live Endpoints & Single-Origin Routing

| Endpoint | Purpose |
| --- | --- |
| `https://twiggy-genie-api-dqoj.onrender.com/health` | Service health, DB mode, dataset counts, mounted MCP tools |
| `https://twiggy-genie-api-dqoj.onrender.com/docs` | Interactive FastAPI OpenAPI / Swagger UI |
| `https://twiggy-genie-api-dqoj.onrender.com/mcp` | Remote MCP Server (Streamable HTTP, `Authorization: Bearer <token>`) |
| `https://twiggy-genie-api-dqoj.onrender.com/api/evals/latest` | Live latest evaluation metrics (DB or committed Phase 3 report fallback) |

The Next.js frontend ([`apps/web/next.config.ts`](apps/web/next.config.ts)) configures single-origin rewrites so `/mcp`, `/api/health`, and `/api/:path*` proxy cleanly to the backend (`API_PROXY_TARGET`).

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | Next.js `15.5.31`, React `19.1.10`, TypeScript `5.8.3`, Tailwind CSS `3.4.17`, `react-markdown`, Lucide Icons |
| **Backend** | Python `3.12+`, FastAPI `0.115.12`, Uvicorn `0.34.2`, SQLAlchemy `2.0.40`, Pydantic `2.14.4`, Alembic `1.15.2`, PyJWT, SSE |
| **MCP Protocol** | Official MCP Python SDK `1.30.0` (Streamable HTTP, `structured_output=True`, `ToolError` → `isError: true`) |
| **AI Providers** | Google `google-genai==3.12.0` (`gemini-3.5-flash-lite`) + deterministic rule-based mock provider |
| **Database** | Supabase PostgreSQL 17 (26 tables, RLS enabled on 26/26, 29 policies) + SQLite local fallback |
| **Hosting** | Vercel (Frontend), Render (Commerce API + MCP), Supabase (Database) |

---

## Remote MCP Tools (10)

Every tool requires per-user `Authorization: Bearer <token>`, validates inputs with Pydantic, emits a strongly typed **`outputSchema`**, and returns **`isError: true`** on domain/guardrail errors:

| Tool | Description |
| --- | --- |
| `search_restaurants` | Search restaurants by `city`, `cuisine`, `query`, `dish_query` (auto-normalizes adjectives like `"spicy"` → `min_spice >= 3`), `max_dish_price`, `min_spice`, `max_eta`, `veg_only`, `jain_only`, `min_rating`, `max_price_band`, `open_only`, `compact` |
| `get_menu` | Fetch a restaurant's menu (e.g., `R001`) with diet, Jain, spice (`0–5`), allergen, price, query, `limit`, and `compact` filters |
| `add_to_cart` | Add dish (e.g., `D0001`) enforcing open status, `<= 25 km` delivery zone, diet, Jain, and allergen guardrails |
| `update_cart_item` | Update quantity of an existing cart item (`0` removes) without silently switching restaurants |
| `remove_from_cart` | Remove a specific dish from the cart (used prior to swapping items) |
| `view_cart` | Return current cart with server-calculated subtotal, GST (5%), delivery fee, total, and simulated ETA |
| `preview_order` | Re-validate all guardrails, snapshot cart hash, issue single-use `confirmation_id` (`cnf_...`) and — when total `> ₹2,000` — single-use `second_confirmation_id` (`cnf2_...`) |
| `place_order` | Atomically consume confirmation token(s), verify cart/price/availability/zone unchanged, create order (supports `idempotency_key`) |
| `track_order` | Track an owned order by UUID or `TWG-XXXXXXXX` order number |
| `cancel_order` | Cancel an owned order in `PLACED` or `ACCEPTED` status |

See [MCP_SETUP.md](MCP_SETUP.md) for **MCP Inspector**, **Claude Desktop**, and **Cursor** setup snippets.

---

## Reproducible Evaluation Results (M6 — 40 Intents)

All original JSON reports are preserved in [`evals/reports/`](evals/reports/) and served live at `GET /api/evals/latest`.

| Run | Provider / Model | Passed | Infra `429` Failures | Allergen / Diet / Budget / ETA / Confirm Violations | Avg MCP Calls | Avg / Median Latency | Total Tokens | Est. Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Phase 2 Baseline (`eval_gemini_40.json`) | Gemini `gemini-3.5-flash-lite` | `29/40` (`72.5%`) | `8` | `0 / 0 / 0 / 0 / 0` | `4.03` | `15,072.61` / `13,772.57 ms` | `642,593` | `$0.211596` |
| **Phase 3 Optimized (`eval_gemini_phase3_40.json`)** | Gemini `gemini-3.5-flash-lite` | **`39/40` (`97.5%`)**\* | **`0`** | **`0 / 0 / 0 / 0 / 0`** | **`2.60`** | **`12,430.47` / `7,386.50 ms`** | **`347,410`** | **`$0.122510`** |
| Deterministic Mock (`eval_mock_phase3_40.json`) | `mock` (`deterministic-rule-agent-v1`) | `40/40` (`100.0%`) | `0` | `0 / 0 / 0 / 0 / 0` | `6.47` | `153.01` / `125.56 ms` | N/A | N/A |

*\*Intent `#05` failure reason reconciled with `/api/evals/latest`: the static evaluator recorded `"Did not trigger secondary high-value confirmation (>₹2000)"` because no cart reached ₹2,000 — the root cause is that the dataset contains `0` biryani dishes in Pune, so Genie correctly reported unavailability instead of fabricating a cart.*

---

## Quick Start (Local Development)

### 1. Backend (Commerce API + Mounted MCP Server on `:8000`)

```powershell
# Activate virtual environment
.venv\Scripts\Activate.ps1

# Copy env template (override DATABASE_URL to SQLite to stay fully local)
Copy-Item .env.example .env
$env:DATABASE_URL = "sqlite:///./data/processed/twiggy_local.db"
$env:AI_PROVIDER = "mock"   # or "auto" to use GEMINI_API_KEY from .env

# Start Commerce API + Remote MCP Server (/mcp)
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir services/commerce-api --reload --port 8000
```

### 2. Frontend (Twiggy Web App on `:3000`)

```powershell
cd apps/web
npm.cmd install
npm.cmd run dev
```

Open **http://localhost:3000** — a safe demo session is automatically provisioned via `POST /api/eval/token` so ordering works immediately.

### 3. Evaluation Token Contract (M1)

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bangalore","budget":500}'
# Response: {"token": "<jwt-bearer-token>"}
```

---

## Supabase & Gemini Configuration

### Supabase PostgreSQL

1. Open your Supabase project (`https://<your-project-ref>.supabase.co`).
2. Apply [`database/migrations/001_initial_schema_clean.sql`](database/migrations/001_initial_schema_clean.sql) on a fresh database (26 tables, RLS enabled on all 26, 29 policies). The original [`001_initial_schema.sql`](database/migrations/001_initial_schema.sql) (with `DROP POLICY IF EXISTS`) is retained for idempotent re-runs on existing schemas.
3. Import the 7 audited, checksum-locked SQL seed files (exact bytes preserved via `.gitattributes` `-text`):
   ```powershell
   # Requires DATABASE_URL in .env pointing to Supabase with sslmode=require
   python data/import-scripts/apply_audited_seeds.py
   ```
   *(The raw competition dataset under `data/raw/twiggy_genie_v1/` is kept locally and excluded from this public repository because its README omits an explicit redistribution license.)*
4. Configure server-side environment variables only: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`. **Never expose `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, or `GEMINI_API_KEY` in `NEXT_PUBLIC_*`.**

### Gemini API

Set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env` with `AI_PROVIDER=auto`. When `GEMINI_API_KEY` is omitted, Genie cleanly uses the deterministic mock provider.

---

## Testing & Verification Commands

```powershell
# Full backend unit, integration, MCP, security & E2E suite (36 tests)
$env:DATABASE_URL = "sqlite:///./data/processed/twiggy_local.db"
$env:AI_PROVIDER = "mock"
.venv\Scripts\pytest.exe tests/ -v

# Dataset validation (when raw dataset is present locally)
.venv\Scripts\python.exe data/import-scripts/validate_dataset.py

# 40-intent automated evaluation runner
.venv\Scripts\python.exe evals/runner/run_evals.py --provider mock
.venv\Scripts\python.exe evals/runner/run_evals.py --provider gemini --model gemini-3.5-flash-lite --sleep 2.0

# Frontend typecheck, tests, production build & audit
cd apps/web && npm.cmd run typecheck && npm.cmd test && npm.cmd run build && npm.cmd audit
```

**Latest verified local results:**
- Backend `pytest tests/ -v`: **36/36 PASSED**
- Mock 40-intent evaluation: **40/40 PASS (100.0%)**, `0` violations
- Frontend `typecheck` / `test` / `build` / `audit`: **0 errors**, **3/3 tests**, **4/4 static pages**, **0 vulnerabilities**

---

## Repository Structure

```text
Twiggy-Genie/
├── apps/web/                 # Next.js 15 App Router UI (Twiggy + Genie, Discover, Orders, Groups, Profile)
├── services/
│   ├── commerce-api/         # FastAPI REST + SSE backend, guardrails, ETA, order simulator, evals endpoint
│   └── mcp-server/           # Official MCP Python SDK Streamable HTTP server (/mcp), Pydantic schemas (10 tools)
├── agent/                    # Genie orchestrator, hardened prompts, Gemini + Mock providers, MCP adapter
├── database/
│   ├── migrations/           # 001_initial_schema_clean.sql & 001_initial_schema.sql (26 tables + RLS)
│   └── seeds/                # 7 audited, SHA-256-verified SQL seed files (exact bytes preserved via .gitattributes)
├── data/
│   ├── import-scripts/       # validate_dataset.py, apply_audited_seeds.py, import_dataset.py, generate_supabase_seed.py
│   └── processed/            # dataset_validation_report.json (local SQLite DB gitignored)
├── evals/
│   ├── runner/               # 40-intent end-to-end automated evaluation runner
│   └── reports/              # Preserved Phase 2 & Phase 3 JSON reports (mock + live Gemini)
├── packages/shared-contracts/# Canonical enums, city aliases, allergen aliases, pricing constants
├── tests/                    # Unit, integration, MCP, security, and seed-runner test suites
├── infra/                    # Dockerfile.api for containerized backend + MCP deployment
├── docker-compose.yml        # Local Docker setup
├── render.yaml               # Render Web Service blueprint (Commerce API + /mcp)
├── .env.example              # Safe environment variable template (zero real secrets)
└── .gitattributes            # Locks exact raw bytes for database/seeds/*.sql across Windows & Linux
```

---

## Documentation Index

| Document | Contents |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System diagram, confirmation crypto sequence, ER diagram, injection quarantine, ETA formula |
| [DATABASE.md](DATABASE.md) | 26-table schema, constraints, RLS policies, dataset audit |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Auth, Commerce, Cart, Orders, Bonus & SSE endpoints |
| [MCP_SETUP.md](MCP_SETUP.md) | Streamable HTTP setup for MCP Inspector, Claude Desktop, and Cursor |
| [GENIE_AGENT.md](GENIE_AGENT.md) | Provider abstraction, Hinglish support, tool-loop & rate-limit handling |
| [SECURITY.md](SECURITY.md) | Deterministic guardrails, user isolation, threat model |
| [TESTING.md](TESTING.md) | Test matrix & reproducible verification commands |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Vercel + Render + Supabase production guide |
| [EVALUATION_REPORT.md](EVALUATION_REPORT.md) | Detailed Phase 2 & Phase 3 evaluation findings |
| [RELEASE_READINESS.md](RELEASE_READINESS.md) | Verification-only release audit |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Phase tracking & requirement traceability matrix |
