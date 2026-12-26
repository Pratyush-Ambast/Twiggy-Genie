# API Documentation (`API_DOCUMENTATION.md`)

Interactive OpenAPI/Swagger docs are served at `http://localhost:8000/docs`.

## Auth & Profile (M1)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/eval/token` | Public | **Exact contract**: creates fresh eval user; returns `{"token": "..."}` |
| `POST` | `/api/auth/signup` | Public | Register account + profile + default address |
| `POST` | `/api/auth/login` | Public | Authenticate and issue JWT Bearer token |
| `POST` | `/api/auth/logout` | Public | Sign out acknowledgement |
| `GET` / `PUT` | `/api/profile` | Bearer | Read/update diet, allergens, city, budget, language |
| `GET` / `POST` / `DELETE` | `/api/addresses[/{id}]` | Bearer | Manage delivery addresses |

## Restaurants & Menus (M2)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/restaurants` | Optional | Filter by `city`, `cuisine`, `q`, `min_rating`, `max_price_band`, `open_only`, `limit` |
| `GET` | `/api/restaurants/{id}` | Optional | Details, hours, simulated ETA, reviews |
| `GET` | `/api/restaurants/{id}/menu` | Optional | Filter by `veg_only`, `jain_only`, `diet`, `min_spice`, `max_spice`, `exclude_allergens`, `max_price`, `q`, `respect_profile` |
| `GET` | `/api/dishes/{id}` | Optional | Dish details + compatibility check |

## Cart & Orders (M2 + G3)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/cart` | Bearer | View cart with server-calculated subtotal, GST, delivery fee, total, ETA |
| `POST` | `/api/cart/items` | Bearer | Add item (enforces diet, Jain, allergen, open-restaurant guardrails) |
| `PATCH` / `DELETE` | `/api/cart/items/{dish_id}` | Bearer | Update quantity / remove item |
| `DELETE` | `/api/cart` | Bearer | Clear cart |
| `POST` | `/api/orders/preview` | Bearer | Re-validate cart & create single-use expiring `confirmation_id` |
| `POST` | `/api/orders` | Bearer | Place order atomically with `confirmation_id` (+ `confirm_high_value` > ₹2,000) |
| `GET` | `/api/orders` / `/api/orders/{id}` | Bearer | Order history & detail (user-isolated) |
| `POST` | `/api/orders/{id}/cancel` | Bearer | Cancel eligible order (`PLACED` / `ACCEPTED`) |
| `POST` | `/api/orders/{id}/simulate-next` | Bearer | Advance order simulator & broadcast SSE event |
| `POST` | `/api/orders/{id}/reorder` | Bearer | Copy previous order items back to cart |
| `GET` | `/api/orders/{id}/stream` | Bearer / `?token=` | Live SSE order tracking stream |

## Genie Agent & Bonus Features (M4 + G1–G8)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/agent/info` | Public | Active AI provider & model info |
| `POST` | `/api/agent/chat` | Bearer | Synchronous Genie turn |
| `POST` | `/api/agent/chat/stream` | Bearer | Streaming SSE Genie turn with visible `tool_trace` events |
| `GET` | `/api/agent/conversations[/{id}]` | Bearer | Conversation history |
| `GET` / `PUT` / `DELETE` | `/api/preferences` | Bearer | Inspect, edit, wipe Preference Memory (G2) |
| `GET` / `POST` | `/api/groups`, `/api/groups/join`, `/api/groups/{id}/items`, `/api/groups/{id}/finalize` | Bearer | Group orders (G6) |
| `GET` | `/api/recommendations` | Bearer | Time & weather contextual recommendations (G7) |
| `POST` | `/api/restaurants/{id}/reviews` | Bearer | Post restaurant review (G8) |
| `GET` / `POST` | `/api/favourites[/{id}]` | Bearer | Toggle favourite restaurants (G8) |
| `GET` | `/api/recent-searches` | Bearer | User recent searches (G8) |
| `GET` | `/api/evals/latest` | Public | Latest evaluation run & per-intent results |
| `POST` | `/mcp` | Bearer | Official MCP Streamable HTTP endpoint (8 tools) |
