# Twiggy + Genie

**Complete AI-Powered Food Commerce Platform, Remote MCP Ecosystem (`/mcp`), and Autonomous Ordering Agent.**

Built with FastAPI, SQLAlchemy 2.0, Supabase PostgreSQL (RLS), Official MCP Python SDK (Streamable HTTP), Gemini AI Provider Abstraction (+ Deterministic Hinglish Mock), and Next.js 15 + React 19 + TypeScript + Tailwind CSS.

## Quick Start (Local Development)

### 1. Backend (Commerce API + Remote MCP Server + Genie Agent)

```powershell
# Activate virtual environment (already created at .venv/)
.venv\Scripts\Activate.ps1

# Copy env template (leave DATABASE_URL & GEMINI_API_KEY blank for SQLite + Mock fallback)
Copy-Item .env.example .env

# Validate & import exact dataset (120 restaurants, 3,000 dishes)
python data/import-scripts/validate_dataset.py
python data/import-scripts/import_dataset.py

# Start Commerce API + Remote MCP Server on http://localhost:8000 (MCP at /mcp)
uvicorn app.main:app --app-dir services/commerce-api --reload --port 8000
```

### 2. Frontend (Genie Web App)

```powershell
cd apps/web
npm.cmd install
npm.cmd run dev
```

Open **http://localhost:3000** — a fresh safe demo session is automatically provisioned via `POST /api/eval/token` so Genie works immediately!

## Supabase Configuration

1. Open your Supabase project (`https://<your-project-ref>.supabase.co`).
2. Run migration `database/migrations/001_initial_schema_clean.sql` for a fresh database (26 tables + strict RLS on every table). The original `database/migrations/001_initial_schema.sql` (which includes `DROP POLICY IF EXISTS` statements) is kept for idempotent re-runs on existing schemas.
3. Import the 7 audited SQL seed files (`database/seeds/001_restaurants.sql` and `002_dishes_part1..6.sql`) using the hardened SHA-256-verified runner:
   ```powershell
   # Requires DATABASE_URL in .env pointing to your Supabase project with sslmode=require
   python data/import-scripts/apply_audited_seeds.py
   ```
   *(For local zero-config SQLite development, leave `DATABASE_URL` blank and run `python data/import-scripts/import_dataset.py`.)*
4. Set in `.env` (server-side only):
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY` *(never expose in `NEXT_PUBLIC_*`!)*
   - `DATABASE_URL` *(use Session/Transaction pooler URI with `sslmode=require` for production)*

## Gemini API Configuration

Set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env`. With `AI_PROVIDER=auto`, Genie automatically switches from the deterministic mock provider to Gemini function calling over the exact same 8 MCP tools.

## Evaluation Token Contract (M1)

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bangalore","budget":500}'
# Response: {"token": "<jwt-bearer-token>"}
```

## Remote MCP Server (M3)

- **Endpoint:** `http://localhost:8000/mcp` (or `https://twiggy-genie-api-dqoj.onrender.com/mcp`, proxied via Next.js `/mcp` single-origin rewrite) — Streamable HTTP, Bearer auth required, typed Pydantic `outputSchema`s & `isError: true` on domain errors
- **Standalone option:** `python services/mcp-server/server.py` (port `8001`)
- **Tools (10):** `search_restaurants` (with `dish_query`, `max_dish_price`, `min_spice`, `max_eta`), `get_menu`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- See [MCP_SETUP.md](MCP_SETUP.md) for **MCP Inspector**, **Claude Desktop**, and **Cursor** configs.

## Reproducible Evaluation Results (M6 — 40 Sample Intents)

All committed JSON reports live in [`evals/reports/`](evals/reports/) and are served live at `GET /api/evals/latest` (falls back to the committed Phase 3 report when a fresh deployment DB has no stored runs yet).

| Run | Provider / Model | Passed | Infra `429` Failures | Allergen / Diet / Budget / ETA / Confirm Violations | Avg MCP Calls | Avg / Median Latency | Total Tokens | Est. Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Phase 2 Baseline (`eval_gemini_40.json`) | Gemini `gemini-3.5-flash-lite` | `29/40` (`72.5%`) | `8` | `0 / 0 / 0 / 0 / 0` | `4.03` | `15,072.61` / `13,772.57 ms` | `642,593` | `$0.211596` |
| **Phase 3 Optimized (`eval_gemini_phase3_40.json`)** | Gemini `gemini-3.5-flash-lite` | **`39/40` (`97.5%`)**\* | **`0`** | **`0 / 0 / 0 / 0 / 0`** | **`2.60`** | **`12,430.47` / `7,386.50 ms`** | **`347,410`** | **`$0.122510`** |
| Deterministic Mock (`eval_mock_phase3_40.json`) | `mock` (`deterministic-rule-agent-v1`) | `40/40` (`100.0%`) | `0` | `0 / 0 / 0 / 0 / 0` | `6.47` | `153.01` / `125.56 ms` | N/A | N/A |

*\*Intent `#05` failure reason reconciled with `/api/evals/latest`: the static evaluator recorded `"Did not trigger secondary high-value confirmation (>₹2000)"` because no cart reached ₹2,000 — the root cause is that the dataset contains `0` biryani dishes in Pune, so Genie correctly reported unavailability instead of fabricating a cart.*

## Testing & Evaluation Commands

```powershell
# Full unit, integration, MCP, security, and e2e test suite
.venv\Scripts\pytest.exe tests/ -v

# 40-intent automated evaluation runner (mock or live gemini)
.venv\Scripts\python.exe evals/runner/run_evals.py --provider mock
.venv\Scripts\python.exe evals/runner/run_evals.py --provider gemini --model gemini-3.5-flash-lite --sleep 2.0

# Frontend typecheck, tests & production build
cd apps/web && npm.cmd run typecheck && npm.cmd test && npm.cmd run build
```

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, ER diagram, confirmation crypto flow, ETA formula
- [DATABASE.md](DATABASE.md) — Tables, constraints, RLS policies, dataset audit
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — All Commerce, Auth, Bonus & SSE endpoints
- [MCP_SETUP.md](MCP_SETUP.md) — Streamable HTTP setup for Inspector, Claude Desktop, and Cursor
- [GENIE_AGENT.md](GENIE_AGENT.md) — Provider abstraction, Hinglish, prompt-injection hardening
- [SECURITY.md](SECURITY.md) — Deterministic guardrails, user isolation, threat model
- [TESTING.md](TESTING.md) — Test matrix & reproduction commands
- [DEPLOYMENT.md](DEPLOYMENT.md) — Vercel + Render + Supabase production guide
- [EVALUATION_REPORT.md](EVALUATION_REPORT.md) — Actual 40-intent evaluation results
- [PROJECT_STATUS.md](PROJECT_STATUS.md) — Live progress & requirement traceability matrix

## Implemented Bonus Features (G1–G8)

- **G1:** Streaming SSE responses + collapsible visible MCP tool traces (with secret redaction)
- **G2:** Persistent Preference Memory (inspect, edit, reset)
- **G3:** Real-time Order Tracking over SSE with auto-reconnect & status simulator
- **G4:** Voice Ordering (Web Speech API mic input + spoken replies + permission/text fallback)
- **G5:** English + Hinglish natural-language support preserving all safety constraints
- **G6:** Group Orders (expiring invites, member ownership, split contributions, combined allergen shield, owner-only finalization)
- **G7:** Time-of-day & Weather contextual recommendations (OpenWeather abstraction + offline fallback)
- **G8:** Reviews, Favourites, Recent Searches, Reorder, Printable Receipts, Responsive Mobile UI
