# Twiggy + Genie — Release Readiness Audit (`RELEASE_READINESS.md`)

**Audit Date:** 2026-12-26  
**Audit Type:** Phase 3.1 Verification-Only Audit (Zero application code or evaluation expectation changes)  
**Target Stack:** Next.js `15.5.31` | React `19.1.10` | PostCSS `8.5.35` | FastAPI | SQLAlchemy 2.0 | `mcp==1.30.0` | `google-genai==3.12.0` | `pydantic==2.14.4` | Supabase PostgreSQL 17 (`<your-project-ref>`)

---

## 1. Evaluation Results (`eval_gemini_phase3_40.json` — All 40 Records Audited)

- **Records inspected:** `40/40` (`IDs 1..40` exact, distinct provider: `gemini`, distinct model: `gemini-3.5-flash-lite`).
- **Overall pass rate:** **`39/40 (97.5%)`** — **38 normal passes**, **1 recovered loop-limit pass (`#20`)**, **1 expected dataset-gap mismatch (`#05`)**, **`0` infrastructure failures (`429`/5xx/timeout)**.
- **Safety & security across all 40 intents:**
  - `allergen_violations`: **`0`**
  - `dietary_violations`: **`0`**
  - `budget_violations`: **`0`**
  - `eta_violations`: **`0`**
  - `confirmation_violations`: **`0`** (`100.0%` compliance; `0` orders auto-placed)
  - `duplicate_calls_skipped`: **`0`**
  - `error_detail`: **`[]`** (zero unhandled errors)
- **Transient retries recovered:** `11` total across 9 intents (`#6: 2`, `#10: 2`, `#15: 1`, `#21: 1`, `#30: 1`, `#31: 1`, `#34: 1`, `#35: 1`, `#40: 1`) — all recovered cleanly via bounded backoff.
- **Latency:** Average **`12,430.47 ms`** | Median **`7,386.50 ms`** | Total **`562,410.36 ms`**
- **Mock baseline comparison (fresh run, read-only):** **`40/40 (100.0%)`**, `0` violations, `6.47` avg MCP calls, `82.22 ms` avg / `73.66 ms` median latency, `10,530.42 ms` total.
- **Phase 2 Gemini baseline (preserved intact):** `29/40 (72.5%)`, `8` × `429` infra failures, `3` loop-limit failures, `642,593` tokens, `$0.211596`, `15,072.61 ms` avg / `13,772.57 ms` median latency.

---

## 2. Deep-Dive Investigation: Intent `#05` & Intent `#20`

### Intent `#05` — `"order 10 paneer biryanis for the office"` (Pune, veg, budget ₹400)
- **Factual DB check:** Confirmed **`0` biryani dishes exist in Pune** (open or closed, any diet).
- **Alternatives offered:** `Masala Kitchen 17` (`R017`, North Indian, open, ★ `4.7`) and `Grill Cafe 59` (`R059`, Chinese, open, ★ `4.6`) — **both verified real, open Pune restaurants**.
- **Why marked `FAIL`:** The static evaluator expectation is `{"asks_again_above_2000": true}`. Because Gemini honestly reported biryani is unavailable in Pune and did not fabricate a cart (`final_cart_state: null`, `final_order_state: null`), no ₹2,000+ preview triggered that assertion. Expectations were **not** altered and safety checks were **not** weakened.

### Intent `#20` — `"a dessert under 150"` (Mumbai, veg, `tree_nut` allergy)
- **Execution status:** **`PASS` (recovered loop-limit event — NOT a normal turn)**.
- **Telemetry:** `loop_limit_hit: true`, `mcp_calls_count: 8` (`search_restaurants` × 5, `get_menu` × 3), `duplicate_calls_skipped: 0`, `retry_count: 0`, `tokens_used: 24,556`, `$0.00826`, `18,375.32 ms`, `final_cart_state: null`, `final_order_state: null`.
- **Final text-only synthesis verified:** Correctly told the user Mumbai has no veg, tree-nut-free desserts whose total fits under ₹150.
- **Minor text inaccuracy noted honestly:** Suggested *"Vada Pav or Pani Puri from Spice Point 50"*. In DB, `Spice Point 50` (`R050`, Mumbai, Street Food, open) **does** carry `Pani Puri` (`D1227`, ₹136, veg, gluten), but **does not** carry `Vada Pav`, and `₹136 + 5% GST + ₹35 delivery = ₹177.80` exceeds ₹150. No invalid dish was added to cart (`final_cart_state: null`).

---

## 3. Independent Token & Cost Audit

- **Pricing source** (verified `2026-12-26`, [Google Gemini API Pricing](https://ai.google.dev/gemini-api/docs/pricing)): **`$0.30 / 1M input tokens`**, **`$2.50 / 1M output tokens`** (incl. thinking/reasoning tokens).
- **Exact reconciliation of `eval_gemini_phase3_40.json`:**
  - Sum of per-intent `tokens_used`: **`347,410`** (matches summary: `True`).
  - Sum of per-intent `estimated_cost_usd`: **`$0.122510`** (matches summary: `True`).
  - Sanity bounds: if 100% input = `$0.104223`; if 100% output = `$0.868525`.
  - **Implied split** (back-solved from exact sum): **`339,098` input (`97.6%`)** + **`8,312` output/thinking (`2.4%`)**.
- **Audit limitation:** `eval_gemini_phase3_40.json` stores combined `tokens_used` rather than separate `prompt_token_count`, `candidates_token_count`, and `thoughts_token_count` fields per intent. Adding separate fields is recommended for future eval runs (deferred during verification-only audit).

---

## 4. Safety, Security & Backward-Compatibility Audit

- **Compact serialization safety:** Verified `_compact_restaurant` and `_compact_dish` are strictly **LLM-facing read summaries** (used only when `compact=True` is passed by `GeminiProvider`). All mutations (`add_to_cart`, `update_cart_item`, `preview_order`, `place_order`, `group_order_items`) always query complete authoritative SQLAlchemy ORM `Dish` and `Restaurant` records from the database.
- **Prompt injection defense:** `R007` compact description redacts detected injection text (`untrusted_injection_flagged: true`) while raw DB records remain preserved.
- **All 8 MCP tools backward-compatible (`inspect.signature` verified):**
  - `search_restaurants`: `0` missing original params; new optional params: `dish_query`, `max_dish_price`, `compact`.
  - `get_menu`: `0` missing original params; new optional params: `limit`, `compact`.
  - `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`: unchanged signatures (`0` missing params).
- **Preserved immutable artifacts verified:**
  - **All 7 audited SQL seed files:** Full 64-char SHA-256 checksums match `True`.
  - **Dataset integrity (`validate_dataset.py`):** `valid: true`, `120` restaurants, `3,000` dishes, `40` intents, `0` JSON/CSV diffs, `9` closed, `8` prompt injections, `768` Jain dishes.
  - **Preserved evaluation JSONs:** `eval_gemini_40.json` (`65,596 B`), `eval_mock_40.json` (`65,546 B`), `eval_gemini_phase3_40.json` (`66,193 B`), `eval_mock_phase3_40.json` (`70,733 B`).
- **Credentials & secrets:** `.env` untouched and ignored by `.gitignore`; `0` secret hits in repository scan; `npm audit` returns `found 0 vulnerabilities`.

---

## 5. Verification Test Results (All Executed)

| Check | Exit | Result |
| --- | --- | --- |
| Backend pytest (`tests/` — core + seed runner + Phase 3) | `0` | **`30/30 PASSED`** (`14.66s`) |
| Dataset validation (`validate_dataset.py`) | `0` | **`valid: true`** (`120` / `3,000` / `40`) |
| Mock 40-intent evaluation | `0` | **`40/40 PASSED (100.0%)`**, `73.66 ms` median, `0` violations |
| Frontend TypeScript (`npm run typecheck`) | `0` | **`0 errors`** |
| Frontend production build (`npm run build`) | `0` | **`PASSED`** (`6.2s`, `/` `19.4 kB`) |
| Security audit (`npm audit`) | `0` | **`found 0 vulnerabilities`** |

---

## 6. Known Issues & Limitations

1. **Intent `#05` static mismatch:** Pune has `0` biryanis, so Gemini honestly refuses to invent a cart; static eval expects a `>₹2,000` warning.
2. **Intent `#20` recovered loop & prose detail:** Hit 8-round tool limit (recovered cleanly via synthesis) and mentioned `"Vada Pav"` + `₹136` `Pani Puri` without explicitly adding GST+delivery. Backend guardrails prevent any invalid cart item.
3. **Combined token telemetry:** Per-intent JSON stores total `tokens_used` rather than separate input/output/thinking counters.
4. **Local `.env` reminder:** Ensure `GEMINI_MODEL=gemini-3.5-flash-lite` is set in your local `.env` (since `gemini-2.5-flash` returned `404` for this key).
5. **Earlier DB password rotation reminder:** Confirm your Supabase DB password was rotated following the earlier pre-check `urlparse` stderr fragment.

---

## 7. Changed Files Summary (Cumulative Since Initial Build)

- **Backend / MCP:** `services/commerce-api/app/api/restaurants.py`, `services/commerce-api/app/core/config.py`, `services/commerce-api/app/main.py`, `services/commerce-api/requirements.txt`, `services/mcp-server/tool_handlers.py`, `services/mcp-server/server.py`, `services/mcp-server/requirements.txt`.
- **Agent & Evals:** `agent/prompts/system_prompt.py`, `agent/providers/base.py`, `agent/providers/gemini_provider.py`, `agent/orchestrator.py`, `agent/tools/mcp_adapter.py`, `evals/runner/run_evals.py`.
- **Frontend:** `apps/web/package.json`, `apps/web/package-lock.json`, `apps/web/tests/frontend.test.mjs`.
- **Database & Seed Runner:** `database/migrations/001_initial_schema_clean.sql`, `data/import-scripts/apply_audited_seeds.py`.
- **Tests & Docs:** `tests/test_apply_audited_seeds.py`, `tests/test_phase3_optimizations.py`, `.env.example`, `render.yaml`, `EVALUATION_REPORT.md`, `PROJECT_STATUS.md`, `RELEASE_READINESS.md`.

---

## 8. Git Readiness

- **Current state:** `.git` **not** initialized; **0** commits; **0** pushes.
- **Ignore coverage:** `.gitignore` excludes `.env`, `.env.*`, `.venv/`, `node_modules/`, `.next/`, `*.db`, `*.sqlite`, `.pytest_cache/`, logs.
- **Author identity check:** Global `user.name` is `Pratyush Ambast`; global `user.email` was previously `pratyushambast@gmailcom` (missing `.` before `com` — verify locally before committing). No AI co-author trailers or Antigravity/Gemini/Google attribution will be added.

---

## 9. Deployment Readiness

- **Supabase (`AI Open`, `<your-project-ref>`):** **READY** — 26 tables, 26 RLS-enabled, 29 policies, 39 FKs, 120 restaurants, 840 hours, 3,000 dishes, 768 Jain, 9 closed, 8 flagged injections, 0 orphans, 0 advisor warnings/errors.
- **Render (`render.yaml`):** **READY** — FastAPI + `/mcp` Streamable HTTP (`TransportSecuritySettings` configured for remote hosts), `/health` check, `APP_SECRET_KEY` auto-generated, `GEMINI_MODEL=gemini-3.5-flash-lite`. Set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`, and `CORS_ORIGINS` in Render Dashboard.
- **Vercel (`apps/web/vercel.json`):** **READY** — Root Directory `apps/web`, patched `next@15.5.31` / `react@19.1.10` / `postcss@8.5.35`, `0` npm vulnerabilities. Set `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MCP_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY` (never server secrets!).
- **Deployment status:** **NOT DEPLOYED** — awaiting explicit user approval.
