"use client";

import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Mic,
  MicOff,
  Send,
  ShieldCheck,
  Sparkles,
  SquarePen,
  Volume2,
  VolumeX,
  Wrench,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { useVoiceOrdering } from "@/hooks/useVoice";
import { CartState, ChatMessage, Order, OrderPreview, ToolTrace, UserState } from "@/lib/types";
import { apiFetch, streamGenieChat } from "@/lib/api";

interface GenieChatViewProps {
  token: string;
  user: UserState | null;
  weather: { city: string; temp_c: number; condition: string; source: string } | null;
  timeLabel: string;
  onCartUpdate: (cart: CartState) => void;
  onOrderPlaced: (order: Order) => void;
  onTrackOrder: (orderId: string) => void;
}

const CRAVING_CARDS = [
  { emoji: "🌶️", title: "Spicy Veg", sub: "Under ₹300 • Fast", gradient: "from-orange-500 to-red-500", prompt: "Order something spicy veg under ₹300 that arrives in 30 minutes, no peanuts" },
  { emoji: "🌿", title: "Jain Specials", sub: "100% Jain-verified", gradient: "from-emerald-500 to-teal-500", prompt: "Suggest something Jain-friendly and mild" },
  { emoji: "🍲", title: "Biryani Feast", sub: "Aromatic dum pots", gradient: "from-amber-500 to-orange-600", prompt: "Show top rated biryani options in my city" },
  { emoji: "🍰", title: "Sweet Cravings", sub: "Desserts & treats", gradient: "from-pink-500 to-rose-500", prompt: "Find a top-rated dessert under ₹250" },
];

/** Prevent brief raw `**` Markdown flashes while SSE tokens stream in incrementally. */
function sanitizeStreamingMarkdown(text: string, isStreaming?: boolean): string {
  if (!isStreaming) return text;
  const boldMarkers = (text.match(/\*\*/g) || []).length;
  let safe = text;
  if (boldMarkers % 2 === 1) {
    safe = safe.replace(/\*\*([^*]*)$/, "$1");
  }
  if (safe.endsWith("*")) {
    safe = safe.slice(0, -1);
  }
  return safe;
}

const QUICK_PROMPTS = [
  "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts",
  "₹300 ke andar kuch spicy veg order karo",
  "Jain food chahiye, gluten free",
  "Order 10 paneer biryanis for the office",
  "prawn curry",
  "something nice",
  "Your usual?",
];

function TraceBlock({ traces }: { traces: ToolTrace[] }) {
  const [open, setOpen] = useState(false);
  if (!traces.length) return null;
  return (
    <div className="mb-2 rounded-xl border border-zinc-200 bg-zinc-50/90 overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-3 py-1.5 text-xs text-zinc-600 hover:bg-zinc-100"
      >
        <span className="flex items-center gap-1.5 font-medium">
          <Wrench className="w-3.5 h-3.5 text-brand-500" />
          {traces.length} MCP tool call{traces.length > 1 ? "s" : ""} executed
        </span>
        {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
      </button>
      {open && (
        <div className="border-t border-zinc-200 divide-y divide-zinc-200/70">
          {traces.map((t, i) => (
            <div key={i} className="px-3 py-2 text-[11px] space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-zinc-800">{t.tool}</span>
                <span className="flex items-center gap-2">
                  <span className="text-zinc-400">{t.duration_ms}ms</span>
                  <span
                    className={`px-1.5 py-0.5 rounded font-medium ${
                      t.status === "ok" ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"
                    }`}
                  >
                    {t.status}
                  </span>
                </span>
              </div>
              <p className="text-zinc-600">{t.summary}</p>
              <p className="font-mono text-[10px] text-zinc-400 truncate">args: {JSON.stringify(t.args)}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function PreviewConfirmCard({
  preview,
  busy,
  onConfirm,
}: {
  preview: OrderPreview;
  busy: boolean;
  onConfirm: (confirmationId: string, highValue: boolean, secondConfirmationId?: string | null) => void;
}) {
  const [hvCheck, setHvCheck] = useState(false);
  return (
    <div className="mt-3 rounded-2xl border-2 border-brand-500/80 bg-white p-4 shadow-card space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-brand-600 font-semibold text-sm">
          <ShieldCheck className="w-4 h-4" />
          Order Preview — Explicit Confirmation Required
        </div>
        <span className="text-[11px] font-mono text-zinc-500">{preview.confirmation_id.slice(0, 14)}…</span>
      </div>
      <div className="text-xs text-zinc-700 space-y-1 border-y border-zinc-100 py-2.5">
        <p className="font-semibold text-zinc-900">{preview.cart.restaurant?.name} ({preview.cart.restaurant?.city})</p>
        {preview.cart.items.map((it) => (
          <div key={it.dish_id} className="flex justify-between">
            <span>{it.quantity}× {it.name}</span>
            <span className="font-medium">₹{it.line_total.toFixed(2)}</span>
          </div>
        ))}
        <div className="flex justify-between text-zinc-500 pt-1">
          <span>GST + Delivery</span>
          <span>₹{(preview.cart.tax_amount + preview.cart.delivery_fee).toFixed(2)}</span>
        </div>
        <div className="flex justify-between font-bold text-zinc-900 text-sm pt-1">
          <span>Total</span>
          <span>₹{preview.cart.total_amount.toFixed(2)}</span>
        </div>
        {preview.cart.eta && (
          <p className="text-zinc-500 pt-0.5">Simulated ETA: ~{preview.cart.eta.eta_minutes} min</p>
        )}
      </div>

      {preview.requires_high_value_confirm && (
        <label className="flex items-start gap-2 rounded-xl bg-amber-50 border border-amber-300 p-2.5 text-xs text-amber-900 cursor-pointer">
          <input type="checkbox" checked={hvCheck} onChange={(e) => setHvCheck(e.target.checked)} className="mt-0.5" />
          <span>
            <strong className="inline-flex items-center gap-1"><AlertTriangle className="w-3.5 h-3.5" /> Over ₹2,000:</strong>{" "}
            I explicitly confirm placing this high-value order of ₹{preview.cart.total_amount.toFixed(2)}.
            {preview.second_confirmation_id && (
              <span className="block font-mono text-[10px] text-amber-700 mt-0.5">
                Single-use 2nd token: {preview.second_confirmation_id}
              </span>
            )}
          </span>
        </label>
      )}

      <button
        disabled={busy || (preview.requires_high_value_confirm && !hvCheck)}
        onClick={() => onConfirm(preview.confirmation_id, hvCheck, preview.second_confirmation_id)}
        className="w-full py-2.5 rounded-xl bg-brand-500 hover:bg-brand-600 disabled:bg-zinc-300 text-white text-sm font-semibold transition"
      >
        {busy ? "Confirming..." : `Confirm & Place Order • ₹${preview.cart.total_amount.toFixed(2)}`}
      </button>
    </div>
  );
}

export function GenieChatView({ token, user, weather, timeLabel, onCartUpdate, onOrderPlaced, onTrackOrder }: GenieChatViewProps) {
  const WELCOME_MSG: ChatMessage = {
    id: "welcome",
    role: "assistant",
    content:
      "Namaste! I'm **Genie**, your AI food ordering assistant powered by the exact same **Twiggy MCP tools** available to external AI clients.\n\n" +
      "Tell me what you're craving in **English or Hinglish** — I'll strictly protect your diet, allergens, budget, and always show a preview before placing any order.",
  };

  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MSG]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  // Hydrate latest persisted conversation from backend on reload / session change
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    (async () => {
      try {
        const list = await apiFetch<{ conversations: { id: string; title: string }[] }>("/api/agent/conversations", {}, token);
        const latest = list.conversations?.[0];
        if (!latest || cancelled) return;
        const conv = await apiFetch<{
          id: string;
          messages: { id: string; role: "user" | "assistant"; content: string; metadata?: any }[];
        }>(`/api/agent/conversations/${latest.id}`, {}, token);
        if (!cancelled && conv.messages?.length) {
          setConversationId(conv.id);
          setMessages(
            conv.messages.map((m) => ({
              id: m.id,
              role: m.role,
              content: m.content,
              traces: m.metadata?.traces || [],
              provider: m.metadata?.provider,
            }))
          );
        }
      } catch {
        // Keep welcome message when no prior conversation exists
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  const startNewChat = () => {
    setConversationId(null);
    setMessages([WELCOME_MSG]);
  };

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async (
    text: string,
    opts: { confirm?: boolean; confirmHighValue?: boolean; confirmationId?: string; secondConfirmationId?: string | null; source?: "text" | "voice" } = {}
  ) => {
    const trimmed = text.trim();
    if (!trimmed || sending || !token) return;
    setSending(true);
    setInput("");

    const userMsgId = `u_${Date.now()}`;
    const asstMsgId = `a_${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed },
      { id: asstMsgId, role: "assistant", content: "", traces: [], streaming: true },
    ]);

    let fullText = "";
    await streamGenieChat(
      {
        message: trimmed,
        conversation_id: conversationId,
        source: opts.source || "text",
        confirm_order: Boolean(opts.confirm),
        confirm_high_value: Boolean(opts.confirmHighValue),
        confirmation_id: opts.confirmationId,
        second_confirmation_id: opts.secondConfirmationId || undefined,
      },
      token,
      {
        onTrace: (trace) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === asstMsgId ? { ...m, traces: [...(m.traces || []), trace] } : m))
          );
        },
        onToken: (piece) => {
          fullText += piece;
          setMessages((prev) =>
            prev.map((m) => (m.id === asstMsgId ? { ...m, content: fullText } : m))
          );
        },
        onCart: (cart) => onCartUpdate(cart),
        onPreview: (preview) => {
          setMessages((prev) => prev.map((m) => (m.id === asstMsgId ? { ...m, preview } : m)));
        },
        onOrder: (order) => {
          setMessages((prev) => prev.map((m) => (m.id === asstMsgId ? { ...m, order, preview: null } : m)));
          onOrderPlaced(order);
        },
        onDone: (payload) => {
          if (payload?.conversation_id) setConversationId(payload.conversation_id);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === asstMsgId ? { ...m, streaming: false, provider: payload?.provider } : m
            )
          );
          voice.speak(fullText);
        },
        onError: (err) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === asstMsgId ? { ...m, streaming: false, content: `Error: ${err}` } : m))
          );
        },
      }
    );
    setSending(false);
  };

  const voice = useVoiceOrdering((transcript) => {
    setInput(transcript);
    sendMessage(transcript, { source: "voice" });
  });

  return (
    <div className="flex flex-col h-[calc(100vh-4.5rem)] max-w-4xl mx-auto">
      {/* Contextual Time & Weather Banner (Bonus G7) */}
      <div className="px-4 pt-3 pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-gradient-to-r from-brand-50 via-white to-amber-50 border border-brand-100 px-4 py-2.5 text-xs">
          <div className="flex items-center gap-2 text-zinc-700">
            <Sparkles className="w-4 h-4 text-brand-500" />
            <span className="font-semibold text-zinc-900">{timeLabel}</span>
            {weather && (
              <span className="text-zinc-500">
                • {weather.city} {weather.temp_c}°C ({weather.condition})
              </span>
            )}
          </div>
          {user && (
            <div className="flex items-center gap-1.5">
              <span className="px-2 py-0.5 rounded-full bg-white border border-zinc-200 font-medium capitalize text-zinc-700">
                {user.profile.diet}
              </span>
              {user.profile.allergens.length > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 font-medium text-rose-700">
                  No {user.profile.allergens.join(", ")}
                </span>
              )}
              <span className="px-2 py-0.5 rounded-full bg-white border border-zinc-200 text-zinc-600">
                {user.profile.city}
              </span>
              <button
                type="button"
                onClick={startNewChat}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white border border-zinc-200 hover:border-brand-300 text-zinc-600 hover:text-brand-600 transition"
                title="Start a new chat"
              >
                <SquarePen className="w-3 h-3" /> New
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Chat Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        {messages.length === 1 && messages[0].id === "welcome" && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5 pt-1">
            {CRAVING_CARDS.map((card) => (
              <button
                key={card.title}
                disabled={sending}
                onClick={() => sendMessage(card.prompt)}
                className={`group relative overflow-hidden rounded-2xl bg-gradient-to-br ${card.gradient} p-3.5 text-left text-white shadow-card hover:shadow-lg hover:-translate-y-0.5 transition-all`}
              >
                <span className="text-2xl block mb-1.5 transition-transform group-hover:scale-110 origin-left">{card.emoji}</span>
                <p className="font-bold text-xs leading-tight">{card.title}</p>
                <p className="text-[10px] text-white/85 mt-0.5">{card.sub}</p>
              </button>
            ))}
          </div>
        )}
        {messages.map((msg) => (
          <div key={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[88%] md:max-w-[78%] ${
                msg.role === "user"
                  ? "bg-zinc-900 text-white rounded-2xl rounded-br-sm px-4 py-3 text-sm"
                  : "bg-white border border-zinc-200/90 rounded-2xl rounded-bl-sm px-4 py-3 shadow-card text-sm text-zinc-800"
              }`}
            >
              {msg.role === "assistant" && msg.traces && msg.traces.length > 0 && <TraceBlock traces={msg.traces} />}
              {msg.role === "assistant" ? (
                <div className="leading-relaxed space-y-1.5 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_code]:bg-zinc-100 [&_code]:px-1 [&_code]:py-0.5 [&_code]:rounded [&_code]:text-xs [&_strong]:font-semibold">
                  {msg.content ? (
                    <ReactMarkdown>{sanitizeStreamingMarkdown(msg.content, msg.streaming)}</ReactMarkdown>
                  ) : msg.streaming ? (
                    <span>Thinking &amp; checking safe MCP tools…</span>
                  ) : null}
                </div>
              ) : (
                <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
              )}
              {msg.preview && (
                <PreviewConfirmCard
                  preview={msg.preview}
                  busy={sending}
                  onConfirm={(cid, hv, scid) =>
                    sendMessage(hv ? "Confirm high value order" : "Confirm order", {
                      confirm: true,
                      confirmHighValue: hv,
                      confirmationId: cid,
                      secondConfirmationId: scid,
                    })
                  }
                />
              )}
              {msg.order && (
                <div className="mt-3 rounded-xl bg-emerald-50 border border-emerald-200 p-3 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-emerald-800 text-xs">
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                    <span>
                      Order <strong>{msg.order.order_number}</strong> placed ({msg.order.status})
                    </span>
                  </div>
                  <button
                    onClick={() => onTrackOrder(msg.order!.id)}
                    className="px-3 py-1 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                  >
                    Track Live →
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      {/* Quick Prompts */}
      <div className="px-4 pb-2 flex gap-2 overflow-x-auto no-scrollbar">
        {QUICK_PROMPTS.map((qp) => (
          <button
            key={qp}
            disabled={sending}
            onClick={() => sendMessage(qp)}
            className="shrink-0 rounded-full bg-white hover:bg-brand-50 border border-zinc-200 hover:border-brand-300 px-3 py-1.5 text-xs text-zinc-700 hover:text-brand-700 transition"
          >
            {qp}
          </button>
        ))}
      </div>

      {/* Input Bar with Voice Controls (Bonus G4) */}
      <div className="p-4 pt-2 border-t border-zinc-200 bg-surface">
        {voice.voiceError && <p className="text-xs text-amber-700 mb-1.5">{voice.voiceError}</p>}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="flex items-center gap-2 bg-white border border-zinc-300 focus-within:border-brand-500 rounded-2xl px-3 py-2 shadow-sm transition"
        >
          <button
            type="button"
            onClick={voice.listening ? voice.stopListening : voice.startListening}
            className={`p-2 rounded-xl transition ${
              voice.listening ? "bg-rose-500 text-white animate-pulse" : "hover:bg-zinc-100 text-zinc-600"
            }`}
            title={voice.supported ? "Voice ordering (click to speak)" : "Voice not supported in this browser"}
            aria-label="Voice input"
          >
            {voice.listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Try: '₹300 ke andar spicy veg, no peanuts' or 'chicken biryani for two'…"
            className="flex-1 text-sm bg-transparent outline-none text-zinc-900 placeholder:text-zinc-400"
            disabled={sending}
          />
          <button
            type="button"
            onClick={() => voice.setSpeakEnabled(!voice.speakEnabled)}
            className={`p-2 rounded-xl transition ${
              voice.speakEnabled ? "bg-brand-50 text-brand-600" : "hover:bg-zinc-100 text-zinc-500"
            }`}
            title="Toggle spoken AI replies"
            aria-label="Toggle speech output"
          >
            {voice.speakEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
          </button>
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="p-2.5 rounded-xl bg-brand-500 hover:bg-brand-600 disabled:bg-zinc-300 text-white transition"
            aria-label="Send message"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
