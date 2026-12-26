# Twiggy + Genie — Project Status & Requirement Traceability

**Last Updated:** 2026-12-26  
**Current Phase:** Phase 3 Complete — Gemini Optimized to **39/40 (97.5%)**, **0 Infra Failures**, **0 Safety Violations**, **-45.9% Tokens**, **-42.1% Cost**  
**Overall Status:** Supabase `AI Open` migrated & seeded (`120`/`840`/`3,000`). Mock `40/40`, Gemini P2 `29/40` (preserved), Gemini P3 **`39/40` (`$0.122510`)**. `30/30` pytest, `3/3` frontend tests, `0` npm vulns. Awaiting approval for Git init / deploy.

## Locked Decisions & Execution Results

- **PostCSS Remediation (`COMPLETED & VERIFIED`):**
  - Updated direct devDep `postcss` `8.5.3` → **`8.5.35`** and added `"overrides": { "postcss": "8.5.35" }` in `apps/web/package.json` (kept `next@15.5.31` and `react@19.1.10`).
  - `npm ls postcss` verified **every copy deduped to `postcss@8.5.35`**, including `next@15.5.31 -> postcss@8.5.35 deduped`.
  - `npm audit`: **`found 0 vulnerabilities`** (zero critical, high, moderate, or low — no remaining registry-level advisories!).
  - Verified: `npm test` (**3/3 passed**), `tsc --noEmit` (**0 errors**), `next build` (**passed in 4.3s**, `/` `19.4 kB`).
- **Supabase Schema Migration (`COMPLETED & VERIFIED`):**
  - Executed `database/migrations/001_initial_schema_clean.sql` (`sha256:ddc2ad0417b80e8e`, 24 redundant `DROP POLICY IF EXISTS` lines removed) via `supabase_mcp` `apply_migration` on **`AI Open` (`<your-project-ref>`)** → `{"success":true}`.
  - Verified live counts: **`26` tables**, **`26` RLS-enabled**, **`29` policies**, **`39` foreign keys**.
  - Advisors: **0 warnings, 0 errors.** Security: 2 `INFO` (`rls_enabled_no_policy` on `evaluation_runs` & `evaluation_results` — intentional default-deny). Performance: 19 `INFO` (`unindexed_foreign_keys`) + 16 `INFO` (`unused_index`, expected on empty tables).
- **Phase 3 Gemini Optimization & Live Evaluation (`COMPLETED & VERIFIED`):**
  - Implemented compact LLM-facing serialization (`compact=True`, `limit`), DB-backed `dish_query` + `max_dish_price` discovery on `search_restaurants` (backward-compatible, zero hardcoded city exceptions), canonical duplicate-call guard, bounded `_MAX_TOOL_ROUNDS = 8` with final text-only synthesis (`tools=None`), bounded exponential backoff with jitter + `Retry-After`/`retryDelay` parsing, and full retry/dup/loop telemetry.
  - **Phase 3 Live Gemini (`evals/reports/eval_gemini_phase3_40.json`):** **`39/40 (97.5%)`**, `0` infra `429` failures (down from `8`; `11` retries all recovered), `1` agent-behavior mismatch (`#05` honestly reported `0` biryanis in Pune without triggering `>₹2,000` cart assertion), `0` allergen/diet/budget/ETA/confirmation violations (`100%` compliance), `2.60` avg MCP calls (`-35.5%`), `12,430.47 ms` avg / **`7,386.50 ms` median latency (`-46.4%`)**, `347,410` tokens (`-45.9%`), **`$0.122510`** est. cost (`-42.1%`).
  - Phase 2 baseline (`evals/reports/eval_gemini_40.json`) preserved untouched; 3-way comparison written to `EVALUATION_REPORT.md`.
  - Regression: **`30/30` pytest passed (`14.17s`)**, mock **`40/40 (100%)`**, `npm audit` **`0` vulnerabilities**.
- **Live Gemini API Integration & Evaluation (`COMPLETED — HONEST RESULTS`):**
  - Switched default model from deprecated `gemini-2.5-flash` (404 for new keys) to **`gemini-3.5-flash-lite`**, upgraded `google-genai` `1.14.0` → **`3.12.0`** (preserves `thought_signature` on Gemini 3.x function calls), `pydantic` → **`2.14.4`**, and `mcp` `1.9.4` → **`1.30.0`** (plus `TransportSecuritySettings(enable_dns_rebinding_protection=False)` for remote Render hosting).
  - Live smoke tests passed: auth, tool calling (`search_restaurants`/`get_menu`/`add_to_cart`/`preview_order`), `R007` prompt-injection resistance, streaming SSE (`cart_update`, `done`, `token`, `tool_trace`), mock provider intact.
  - **Live Gemini 40-intent eval (`evals/reports/eval_gemini_40.json`):** **29/40 (72.5%)** — **29/32 (90.6%)** excluding 8 HTTP `429 RESOURCE_EXHAUSTED` quota hits. `0` allergen, `0` dietary, `0` budget, `0` ETA, `0` confirmation violations (`100%` confirmation compliance). `642,593` tokens, **`$0.211596`** est. cost (`$0.30/1M in`, `$2.50/1M out` incl. thinking). Avg MCP calls: `4.03`; avg latency: `15,072.61 ms`.
  - **Mock 40-intent eval (`evals/reports/eval_mock_40.json`):** **40/40 (100.0%)**, `0` violations, `6.47` avg MCP calls, `87.87 ms` avg latency.
  - Known defects to note: (1) 8 intents hit Gemini `429` quota under current backoff (`1.5s/3s`); (2) 3 intents (`#5`, `#15`, `#29`) hit `_MAX_TOOL_ROUNDS = 8` before `preview_order`.
  - Regression: **`25/25` pytest passed (`15.29s`)**, **`3/3` frontend tests passed**, `tsc --noEmit` 0 errors, `next build` passed (`6.3s`), `npm audit` **`0` vulnerabilities**, secret leak scan **`0` hits**.
- **Supabase Seed Import (`COMPLETED & VERIFIED`):**
  - Executed all 7 audited `.sql` files in exact order via `data/import-scripts/apply_audited_seeds.py` (`pooler`, `sslmode=require`, `project_ref=<your-project-ref>`, full SHA-256 verified before execution).
  - Every file committed cleanly: `001_restaurants.sql` + `002_dishes_part1..6.sql` (`7/7 committed`, `0` rollbacks).
  - Live read-only verification passed with **0 mismatches**: `restaurants = 120`, `restaurant_hours = 840`, `dishes = 3000`, `jain_dishes = 768`, `closed_restaurants = 9`, `prompt_injection_flagged = 8`, `orphan_dishes = 0`, `orphan_restaurant_hours = 0`.
  - Original seed files and `import_dataset.py` untouched.
  - Note: recommend rotating the Supabase database password if it hasn't been rotated yet after the earlier parser stderr echo.
- **Gemini (`DEFERRED`):** Mock provider active; waiting for user's `GEMINI_API_KEY` before live evaluation.
- **GitHub (`HOLD — NO INIT/COMMIT/PUSH`):** User will fix global git email locally (`pratyushambast@gmailcom` → corrected address). Author identity preserved as `Pratyush Ambast`; no AI co-author trailers or Antigravity/Gemini/Google attribution.
- **Deployment (`HOLD — NOT DEPLOYED`):** No Render or Vercel deployment executed; no `.env` or credentials exposed.

## Production Preparation Tasks (Tasks 1–6)

- [x] **Task 1 — Security Patch:** Upgraded `next` `15.3.2` → `15.5.31` and `react`/`react-dom` `19.1.0` → `19.1.10` (**CVE-2025-66478 / CVE-2025-55182 patched**, `sharp` patched via `npm audit fix`). Zero critical vulnerabilities remain; `postcss <= 8.5.22` transitive advisory noted (`next@16.5.3` would be a breaking major upgrade). Verified `npm test` (3/3), `tsc --noEmit` (0 errors), `next build` (passed in `13.5s`).
- [ ] **Task 2 — Supabase Cloud Readiness (Audit Done — Awaiting Approval):** Audited `001_initial_schema.sql` (26/26 tables, RLS enabled on 26/26, 29 policies, 39 FKs, 0 destructive statements; `evaluation_runs`/`evaluation_results` default-deny) and all 7 SQL seed files (`ON CONFLICT`, `BEGIN/COMMIT`). Target project `AI Open` (`<your-project-ref>`) verified empty. **No changes made to Supabase yet.**
- [x] **Task 3 — Gemini Readiness (Mock Verified — Live Key Deferred):** Verified all 8 `google-genai` tool declarations match `TOOL_REGISTRY`, hardened `gemini_provider.py` to enforce exact `confirmation_id` matching and `confirm_high_value` flag + post-order context updates, confirmed automatic fallback to `MockDeterministicProvider`. Real Gemini run awaiting `GEMINI_API_KEY`.
- [x] **Task 4 — Final QA:** `validate_dataset.py` (`valid: true`, 120/3,000), `pytest` (**15/15 passed in 7.91s**), `npm test` (**3/3 passed**), `tsc --noEmit` (0 errors), `next build` (passed), 40-intent mock eval (**40/40 passed, 0 violations, 54.38 ms avg latency, 7,358.37 ms total, real tokens/cost N/A**).
- [x] **Task 5 — Deployment Readiness Audit:** Audited `render.yaml`, `apps/web/vercel.json`, `infra/Dockerfile.api`, `docker-compose.yml`, CORS (`expose_headers=["Mcp-Session-Id"]`), `/mcp` trailing-slash rewrite, `/health` check, SSE `X-Accel-Buffering: no`, and Postgres URL normalization (`postgres://` → `postgresql://`). Not deployed yet.
- [ ] **Task 6 — GitHub Preparation (Audit Done — Awaiting Approval):** `.git` not initialized yet; no secrets found; `.gitignore` covers `.env`, `.venv`, `node_modules`, `.next`, `*.db`, logs. Global git email has typo `pratyushambast@gmailcom` (missing `.` before `com`). No commits, AI co-authors, or pushes created.

## Phase Progress

- [x] Phase 1: Architecture, ER diagram, `.gitignore`, `.env.example`, monorepo structure
- [x] Phase 2: Database schema (26 tables + RLS), SQL migrations/seeds, auth, `/api/eval/token`, dataset imported (120 restaurants, 3,000 dishes)
- [x] Phase 3: Commerce API (restaurants, menus, filters, ETA, cart, orders, cancellation, simulator, SSE)
- [x] Phase 4: Remote MCP Server (`/mcp` Streamable HTTP, Bearer auth, all 8 tools, single-use confirmation ID)
- [x] Phase 5: Genie AI Agent (Gemini provider + deterministic English/Hinglish mock provider)
- [x] Phase 6: Next.js 15 + React 19 + Tailwind CSS web interface (responsive desktop & mobile)
- [x] Phase 7: Deterministic security guardrails & adversarial tests (allergen, unknown allergen, diet/Jain/egg, budget, >₹2,000, prompt injection, replay/expiry/tamper/cross-user)
- [x] Phase 8: All bonus features G1–G8 (streaming tool traces, preference memory, live SSE tracking, voice ordering, Hinglish, group orders, time/weather recs, reviews/favourites/recent searches/reorder/receipts)
- [x] Phase 9: 40-intent end-to-end evaluation executed (**40/40 passed, 0 violations, mock provider labeled**)
- [x] Phase 10: Complete documentation (11 docs) & deployment configs (`render.yaml`, `docker-compose.yml`, `infra/Dockerfile.api`, `apps/web/vercel.json`)

## Actual Test & Evaluation Results

- **Dataset validation:** `valid: true`, `120` restaurants, `3,000` dishes, `0` JSON/CSV diffs, `0` orphans, `8` prompt injections flagged, `9` closed restaurants.
- **Pytest suite (`tests/test_twiggy_suite.py`):** **15/15 PASSED** (unit, integration, security, MCP Streamable HTTP, e2e).
- **40-Intent Evaluation (`evals/runner/run_evals.py` — `mock` provider):**
  - **40 / 40 PASSED (100.0%)**
  - Allergen violations: **0**
  - Dietary violations: **0**
  - Budget violations: **0** (fixed initial 3 dessert-under-₹150 bugs so agent never silently overruns budget incl. GST + delivery!)
  - ETA violations: **0**
  - Confirmation compliance: **100.0%**
  - Avg MCP calls: **6.47**, Avg latency: **86.91 ms**, Total duration: **12,455.71 ms**
  - Real LLM token usage / cost: **N/A (mock provider)** — re-run once `GEMINI_API_KEY` is supplied.
- **Next.js 15 Frontend (`apps/web`):** `tsc --noEmit` **0 errors**, `next build` **PASSED** (static `/` bundle `19.4 kB`).

## Remaining Manual / External Steps (Awaiting User)

1. **Supabase Cloud Sync:** Project `AI Open` (`<your-project-ref>`) is healthy and empty. Run `database/migrations/001_initial_schema.sql` + `database/seeds/001_restaurants.sql` & `002_dishes_part1..6.sql`, and add `DATABASE_URL` + `SUPABASE_ANON_KEY` + `SUPABASE_SERVICE_ROLE_KEY` to `.env`.
2. **Gemini API Key:** Supply `GEMINI_API_KEY` in `.env` and re-run `evals/runner/run_evals.py` for real Gemini evaluation metrics.
3. **Next.js Patch Notice:** `npm install` flagged `next@15.3.2` for `CVE-2025-66478`; upgrade to latest patched 15.x before public production launch.
4. **Git Config Typo:** Global git email is `pratyushambast@gmailcom` (missing `.` before `com`). Confirm corrected email before creating commits & pushing to your GitHub repo.
5. **Production Deployment:** Deploy backend/MCP to Render (`render.yaml`) and frontend to Vercel (`apps/web`), then verify `https://<backend>/mcp` with MCP Inspector.
6. **External Clients:** Live verification in Claude Desktop / Cursor / MCP Inspector after backend is running publicly (configs provided in `MCP_SETUP.md`).

## Requirement Traceability Matrix

| ID | Requirement | Implementation File(s) | API / Tool | Test / Eval | Status |
| --- | --- | --- | --- | --- | --- |
| DATA | 120 restaurants & 3,000 dishes | `data/import-scripts/import_dataset.py` | DB tables | `validate_dataset.py` | **Verified** |
| M1 | Auth, profiles, addresses, diets | `services/commerce-api/app/api/auth.py` | `/api/auth/*`, `/api/profile` | `test_signup_login_logout_flow` | **Verified** |
| M1-Eval | `POST /api/eval/token` exact contract | `services/commerce-api/app/api/auth.py` | `POST /api/eval/token` | `test_eval_token_creates_fresh_users_and_normalizes_aliases` | **Verified** |
| M2 | Restaurants, menus, filters, ETA, closed | `services/commerce-api/app/api/restaurants.py` | `/api/restaurants/*` | `test_closed_restaurant_cannot_accept_orders`, `test_eta_is_simulated_and_positive` | **Verified** |
| M2-Cart | Cart & server-side totals | `services/commerce-api/app/services/cart_service.py` | `/api/cart/*` | `test_totals_and_free_delivery_threshold` | **Verified** |
| M2-Ord | Orders, lifecycle, cancel, simulator | `services/commerce-api/app/services/order_service.py` | `/api/orders/*` | `test_order_simulator_lifecycle_and_preference_memory` | **Verified** |
| M3 | Remote MCP Streamable HTTP + 8 tools | `services/mcp-server/server.py` | `/mcp` | `test_mcp_auth_and_all_8_tools_over_streamable_http` | **Verified** |
| M3-Conf | Single-use `confirmation_id` | `services/commerce-api/app/services/order_service.py` | `preview_order`, `place_order` | `test_confirmation_replay_expiry_tamper_and_cross_user_isolation` | **Verified** |
| M4 | Genie AI agent | `agent/orchestrator.py` | `/api/agent/chat/stream` | `40/40 evals` | **Verified (Mock)** |
| M5 | Guardrails (allergen, diet, Jain, budget, >₹2000, injection, isolation) | `services/commerce-api/app/services/guardrails.py` | API & MCP | `tests/test_twiggy_suite.py` | **Verified** |
| M6 | Eval runner (≥25/40 intents) | `evals/runner/run_evals.py` | CLI + DB | `EVALUATION_REPORT.md` | **Verified (Mock 40/40)** |
| G1 | Streaming + visible tool traces | `agent/orchestrator.py`, `apps/web/components/GenieChatView.tsx` | SSE | UI build + smoke | **Implemented** |
| G2 | Preference memory | `services/commerce-api/app/services/preference_service.py` | `/api/preferences` | `test_order_simulator_lifecycle_and_preference_memory` | **Verified** |
| G3 | Live tracking SSE | `services/commerce-api/app/api/orders.py`, `OrdersView.tsx` | `/api/orders/{id}/stream` | UI build + backend hub | **Implemented** |
| G4 | Voice ordering | `apps/web/hooks/useVoice.ts` | Browser Web Speech | UI build | **Implemented** |
| G5 | Hinglish support | `agent/providers/mock_provider.py` | `/api/agent/chat` | `test_prompt_injection_and_hinglish_in_genie` | **Verified** |
| G6 | Group orders | `services/commerce-api/app/services/group_order_service.py` | `/api/groups/*` | `test_group_order_safety_and_ownership` | **Verified** |
| G7 | Time & weather recs | `services/commerce-api/app/services/context_service.py` | `/api/recommendations` | Built-in fallback | **Implemented** |
| G8 | Polish (reviews, favourites, recent searches, reorder, receipts) | `services/commerce-api/app/api/extras.py`, `apps/web/` | REST + UI | UI build | **Implemented** |
