# Remote MCP Server Setup Guide

The Twiggy MCP Server exposes all **8 mandatory authenticated tools** over **Streamable HTTP** at `/mcp`.

## Tools Exposed

1. `search_restaurants` — Filter by city, cuisine, name/ID, rating, price band (1–4), `open_only`.
2. `get_menu` — Filter by `veg_only`, `jain_only`, `min_spice`/`max_spice` (0–5), `exclude_allergens`, `max_price`, `respect_profile`.
3. `add_to_cart` — Add dish (`D0001`..`D3000`) with strict diet, Jain, allergen, and open-restaurant checks.
4. `view_cart` — Server-recalculated subtotal, GST (5%), delivery fee, total, budget status, simulated ETA.
5. `preview_order` — Re-validates everything and issues a single-use expiring `confirmation_id`.
6. `place_order` — Atomically consumes `confirmation_id` inside a DB transaction; requires `confirm_high_value=true` above ₹2,000.
7. `track_order` — Live order status, history, driver, and simulated ETA (user-isolated).
8. `cancel_order` — Cancels eligible (`PLACED` / `ACCEPTED`) orders owned by the caller.

## 1. Obtain a Bearer Token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

## 2. MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

- **Transport Type:** `Streamable HTTP`
- **URL:** `http://localhost:8000/mcp` (or your deployed `https://<backend>/mcp`)
- **Authentication Header:** `Authorization: Bearer <YOUR_TOKEN>`

## 3. Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "twiggy-commerce": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://localhost:8000/mcp",
        "--header",
        "Authorization: Bearer ${TWIGGY_TOKEN}"
      ],
      "env": {
        "TWIGGY_TOKEN": "<PASTE_YOUR_BEARER_TOKEN>"
      }
    }
  }
}
```

## 4. Cursor (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy-commerce": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <PASTE_YOUR_BEARER_TOKEN>"
      }
    }
  }
}
```

## 5. Standalone Execution (Optional)

```powershell
.venv\Scripts\python.exe services/mcp-server/server.py
# Starts standalone MCP server on http://0.0.0.0:8001/mcp
```
