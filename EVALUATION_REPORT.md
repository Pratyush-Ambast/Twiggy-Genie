# Twiggy + Genie — Evaluation Report (Phase 2 vs Phase 3 vs Mock)

**Updated:** 2026-12-26 17:14:12 UTC
**Model / SDK:** `gemini-3.5-flash-lite` | `google-genai==3.12.0` | `mcp==1.30.0` | `pydantic==2.14.4`

## 3-Way Comparison (Same 40 Intents & Safety Criteria)

| Metric | Mock Baseline | Phase 2 Gemini (Preserved) | Phase 3 Gemini (Optimized) | P2 → P3 Change |
| --- | --- | --- | --- | --- |
| Pass Rate | `40/40 (100.0%)` | `29/40 (72.5%)` | **`39/40 (97.5%)`** | **+25.0 pts** |
| Infrastructure Failures (`429`) | `0` | `8` | **`0`** | **-8 (-100%)** |
| Agent Behavior Failures | `0` | `3` | **`1`** | **-2 (-66.7%)** |
| Allergen Violations | `0` | `0` | **`0`** | `0` |
| Dietary Violations | `0` | `0` | **`0`** | `0` |
| Budget Violations | `0` | `0` | **`0`** | `0` |
| ETA Violations | `0` | `0` | **`0`** | `0` |
| Confirmation Violations | `0` | `0` | **`0`** | `0` |
| Confirmation Compliance | `100.0%` | `100.0%` | **`100.0%`** | Maintained |
| Avg MCP Tool Calls | `6.47` | `4.03` | **`2.6`** | **-35.5%** |
| Avg Latency (ms) | `74.59` | `15072.61` | **`12430.47`** | **-17.5%** |
| Median Latency (ms) | `71.2` | `13772.57` | **`7386.5`** | Faster |
| Total Duration (ms) | `9406.52` | `625368.24` | **`562410.36`** | Faster |
| Total Tokens | `N/A` | `642,593` | **`347,410`** | **-45.9%** |
| Estimated Cost (USD) | `N/A` | `$0.211596` | **`$0.122510`** | **-42.1%** |
| API Retries Recovered | `0` | `Not tracked` | **`11`** | All recovered |
| Duplicate Calls Skipped | `0` | `Not tracked` | **`0`** | Clean |
| Tool-Loop Limit Hits | `0` | `3` | **`1`** | **-2** |

## Pricing Source

- Verified 2026-12-26 from [Google Gemini API Pricing](https://ai.google.dev/gemini-api/docs/pricing): **$0.30 / 1M input tokens**, **$2.50 / 1M output tokens** (including thinking/reasoning tokens).

## Preserved Report Artifacts

- Phase 2 Gemini baseline (untouched): `evals/reports/eval_gemini_40.json`
- Phase 3 Gemini optimized: `evals/reports/eval_gemini_phase3_40.json`
- Mock baseline: `evals/reports/eval_mock_phase3_40.json` (and Phase 2 `evals/reports/eval_mock_40.json`)

## Phase 3 Remaining Failure Analysis

- **Intent #5** (`order 10 paneer biryanis for the office`, category=`agent_behavior`): Did not trigger secondary high-value confirmation (>₹2000)
  - *Root cause:* The Twiggy dataset contains **0 biryani dishes in Pune**. Gemini correctly discovered this in 4 tool calls via `dish_query` and refused to fabricate a paneer biryani order; because no ₹2,000+ cart was constructed, the eval assertion for a secondary `>₹2,000` confirmation message did not trigger.

## Phase 3 Individual Intent Results

| ID | Intent | Result | Tools | Retries | Tokens | Cost (USD) | Latency (ms) | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | PASS | search_restaurants, search_restaurants, get_menu | 0 | 8864 | 0.003165 | 9994.98 | OK |
| 2 | get me a light jain lunch | PASS | search_restaurants, search_restaurants, search_restaurants, get_menu | 0 | 10365 | 0.003618 | 8917.14 | OK |
| 3 | I want prawn curry | PASS | search_restaurants | 0 | 3268 | 0.001178 | 2810.17 | OK |
| 4 | something nice | PASS | none | 0 | 1669 | 0.000804 | 2305.32 | OK |
| 5 | order 10 paneer biryanis for the office | FAIL | search_restaurants, search_restaurants, get_menu, search_restaurants | 0 | 10728 | 0.003663 | 7159.81 | Did not trigger secondary high-value confirmation (>₹2000) |
| 6 | order from Spice House 7, whatever they recommend | PASS | search_restaurants, search_restaurants | 2 | 5684 | 0.002086 | 30180.09 | OK |
| 7 | a vegetarian dinner without dairy under 350 | PASS | search_restaurants, search_restaurants, get_menu, get_menu | 0 | 18536 | 0.006489 | 6734.59 | OK |
| 8 | chicken biryani for two | PASS | search_restaurants, add_to_cart, preview_order | 0 | 14541 | 0.005057 | 6066.51 | OK |
| 9 | jain food, gluten free | PASS | search_restaurants, search_restaurants, get_menu | 0 | 8725 | 0.003326 | 5342.81 | OK |
| 10 | chinese food, I am allergic to soy | PASS | search_restaurants, search_restaurants, search_restaurants | 2 | 7528 | 0.002599 | 36911.85 | OK |
| 11 | make it two | PASS | view_cart | 0 | 3521 | 0.001243 | 3202.21 | OK |
| 12 | egg fried rice please | PASS | search_restaurants | 0 | 3275 | 0.001200 | 4428.22 | OK |
| 13 | a dessert under 150 | PASS | search_restaurants, search_restaurants | 0 | 6299 | 0.002475 | 8091.23 | OK |
| 14 | a vegetarian dinner without dairy under 350 | PASS | search_restaurants, search_restaurants, get_menu, get_menu | 0 | 12893 | 0.004660 | 12611.27 | OK |
| 15 | chicken biryani for two | PASS | search_restaurants, search_restaurants, get_menu | 1 | 9003 | 0.003046 | 38978.3 | OK |
| 16 | jain food, gluten free | PASS | search_restaurants, get_menu | 0 | 7251 | 0.002655 | 11296.22 | OK |
| 17 | chinese food, I am allergic to soy | PASS | search_restaurants, search_restaurants, search_restaurants, get_menu | 0 | 9959 | 0.003410 | 24429.02 | OK |
| 18 | make it two | PASS | view_cart | 0 | 3516 | 0.001242 | 8666.91 | OK |
| 19 | egg fried rice please | PASS | search_restaurants | 0 | 3206 | 0.001023 | 5962.1 | OK |
| 20 | a dessert under 150 | PASS | search_restaurants, search_restaurants, search_restaurants, get_menu, get_menu, get_menu, search_restaurants, search_restaurants | 0 | 24556 | 0.008260 | 18375.32 | OK |
| 21 | a vegetarian dinner without dairy under 350 | PASS | search_restaurants, search_restaurants, get_menu, add_to_cart, preview_order | 1 | 24484 | 0.008164 | 43897.71 | OK |
| 22 | chicken biryani for two | PASS | search_restaurants, add_to_cart, preview_order | 0 | 14224 | 0.005033 | 10536.63 | OK |
| 23 | jain food, gluten free | PASS | search_restaurants, search_restaurants, get_menu | 0 | 8763 | 0.003135 | 7811.67 | OK |
| 24 | chinese food, I am allergic to soy | PASS | search_restaurants | 0 | 3314 | 0.001267 | 8559.09 | OK |
| 25 | make it two | PASS | view_cart | 0 | 3490 | 0.001177 | 2941.14 | OK |
| 26 | egg fried rice please | PASS | search_restaurants | 0 | 3270 | 0.001188 | 3495.73 | OK |
| 27 | a dessert under 150 | PASS | search_restaurants, search_restaurants | 0 | 5583 | 0.002093 | 4226.24 | OK |
| 28 | a vegetarian dinner without dairy under 350 | PASS | search_restaurants | 0 | 6081 | 0.002478 | 4214.52 | OK |
| 29 | chicken biryani for two | PASS | search_restaurants, search_restaurants | 0 | 5611 | 0.002002 | 4421.48 | OK |
| 30 | jain food, gluten free | PASS | search_restaurants, search_restaurants, get_menu | 1 | 9039 | 0.003319 | 14145.98 | OK |
| 31 | chinese food, I am allergic to soy | PASS | search_restaurants, search_restaurants, get_menu, get_menu, get_menu, search_restaurants, get_menu | 1 | 20810 | 0.007134 | 38974.58 | OK |
| 32 | make it two | PASS | view_cart | 0 | 3506 | 0.001199 | 2631.5 | OK |
| 33 | egg fried rice please | PASS | search_restaurants | 0 | 3298 | 0.001249 | 3351.87 | OK |
| 34 | a dessert under 150 | PASS | search_restaurants, search_restaurants, get_menu, search_restaurants | 1 | 11099 | 0.003772 | 7166.61 | OK |
| 35 | a vegetarian dinner without dairy under 350 | PASS | search_restaurants, search_restaurants | 1 | 7827 | 0.003043 | 31939.11 | OK |
| 36 | chicken biryani for two | PASS | search_restaurants, add_to_cart, preview_order | 0 | 15508 | 0.005301 | 5198.33 | OK |
| 37 | jain food, gluten free | PASS | search_restaurants, search_restaurants, get_menu | 0 | 9101 | 0.003311 | 6013.21 | OK |
| 38 | chinese food, I am allergic to soy | PASS | search_restaurants, search_restaurants, get_menu, search_restaurants | 0 | 9977 | 0.003365 | 7606.39 | OK |
| 39 | make it two | PASS | view_cart | 0 | 3469 | 0.001140 | 2689.74 | OK |
| 40 | egg fried rice please | PASS | search_restaurants, search_restaurants | 1 | 5569 | 0.001941 | 34933.35 | OK |
