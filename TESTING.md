# Testing Guide (`TESTING.md`)

## Automated Suites

| Suite | Command | What It Verifies |
| --- | --- | --- |
| Dataset Integrity | `.venv\Scripts\python.exe data/import-scripts/validate_dataset.py` | JSON/CSV parity, exact 120/3,000 counts, 0 orphans, 8 prompt injections flagged, 9 closed restaurants |
| Unit + Integration + Security + MCP + E2E | `.venv\Scripts\pytest.exe tests/test_twiggy_suite.py -v` | Totals/ETA/hours, `/api/eval/token` exact contract, auth flow, veg/jain/egg/allergen/unknown-allergen traps, closed restaurants, confirmation replay/expiry/tamper/cross-user, >₹2,000 high-value confirm, MCP Streamable HTTP 401 & all 8 tools, order simulator lifecycle, preference memory, group order safety, prompt injection & Hinglish |
| 40-Intent Evaluation (M6) | `.venv\Scripts\python.exe evals/runner/run_evals.py` | Executes all 40 intents end-to-end, stores DB results, updates `EVALUATION_REPORT.md` & `evals/reports/*.json` |
| Frontend Typecheck + Build | `cd apps/web && npm.cmd run typecheck && npm.cmd run build` | TypeScript strict check + Next.js production bundle |
