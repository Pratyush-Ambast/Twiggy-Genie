# Deployment Guide (Vercel + Render + Supabase)

## 1. Database — Supabase PostgreSQL

1. Create/select your Supabase project (`<your-project-ref>`).
2. Apply `database/migrations/001_initial_schema_clean.sql` on a fresh database via SQL Editor or Supabase CLI (the original `001_initial_schema.sql` is preserved for idempotent re-runs on existing schemas).
3. Import `database/seeds/001_restaurants.sql` and `002_dishes_part1..6.sql` using the hardened SHA-256-verified runner (with `DATABASE_URL` using `sslmode=require` in `.env`):
   ```bash
   python data/import-scripts/apply_audited_seeds.py
   ```
   *(Note: `apply_audited_seeds.py` checks project ref, SSL enforcement, and SHA-256 checksums with per-file transaction rollback; `import_dataset.py` is for local SQLite fallback.)*
4. Verify counts: `SELECT count(*) FROM restaurants;` (`120`), `SELECT count(*) FROM dishes;` (`3000`).

## 2. Backend & Remote MCP Server — Render

Use the included [`render.yaml`](render.yaml) blueprint or create a Web Service:

- **Build command:** `pip install -r services/commerce-api/requirements.txt`
- **Start command:** `uvicorn app.main:app --app-dir services/commerce-api --host 0.0.0.0 --port $PORT`
- **Health check path:** `/health`
- **Required env vars:** `APP_ENV=production`, `APP_SECRET_KEY`, `DATABASE_URL`, `SUPABASE_URL`, `CORS_ORIGINS`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `AI_PROVIDER=auto`
- Public MCP endpoint will be live at `https://<your-render-service>.onrender.com/mcp`.

## 3. Frontend — Vercel

Import the repository in Vercel with **Root Directory:** `apps/web`.

- **Environment variables:**
  - `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com`
  - `NEXT_PUBLIC_MCP_URL=https://<your-render-service>.onrender.com/mcp`
  - `NEXT_PUBLIC_SUPABASE_URL=https://<ref>.supabase.co`
  - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<publishable-anon-key>`
- **Security check:** Never add `SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`, or `DATABASE_URL` to Vercel.

## 4. Post-Deploy Verification

1. `GET https://<backend>/health` returns `restaurants_count: 120`, `dishes_count: 3000`, `mcp_mounted: true`.
2. `POST https://<backend>/api/eval/token` returns `{"token": "..."}`.
3. Connect **MCP Inspector** to `https://<backend>/mcp` with `Authorization: Bearer <token>` and list all 8 tools.
4. Run `evals/runner/run_evals.py` against real Gemini credentials once `GEMINI_API_KEY` is configured.
