# Genie AI Agent (`GENIE_AGENT.md`)

## Provider Abstraction

Configured via `AI_PROVIDER` (`auto` | `gemini` | `mock`):

- **`GeminiProvider`** (`agent/providers/gemini_provider.py`): Uses official `google-genai` SDK with structured function calling over the exact 8 MCP tools, token tracking, and cost estimation. Ready as soon as `GEMINI_API_KEY` is added to `.env`.
- **`MockDeterministicProvider`** (`agent/providers/mock_provider.py`): Zero-cost deterministic rule-based provider supporting English + Hinglish, multi-turn context, clarifying questions, allergen refusal/alternatives, strict budget enforcement (never silently exceeds `max_total` including GST + ₹35 delivery), high-value confirmation (>₹2,000), prompt-injection immunity, and preference recall.

## Shared Tool Parity

Both Genie and external MCP clients execute the **exact same 8 handlers** in [`services/mcp-server/tool_handlers.py`](services/mcp-server/tool_handlers.py).

## Streaming SSE Events (`/api/agent/chat/stream`)

1. `tool_trace` — Tool name, sanitized args (secrets redacted), status (`ok` / `blocked`), latency ms, summary
2. `cart_update` — Live server-calculated cart payload
3. `preview` — Order preview + single-use `confirmation_id`
4. `order_update` — Placed order object (only after explicit confirmation)
5. `token` — Streamed assistant text chunks
6. `done` — Final metadata (`conversation_id`, `provider`, `model_name`, flags)
