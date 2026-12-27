"use client";

import { Check, FastForward, Printer, Radio, RotateCcw, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { API_URL, apiFetch } from "@/lib/api";
import { Order } from "@/lib/types";
import { StatusPill } from "./Badges";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

interface OrdersViewProps {
  token: string;
  initialOrderId?: string | null;
  onReordered: () => void;
}

export function OrdersView({ token, initialOrderId, onReordered }: OrdersViewProps) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [active, setActive] = useState<Order | null>(null);
  const [sseConnected, setSseConnected] = useState(false);
  const [autoAdvance, setAutoAdvance] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const loadOrders = async () => {
    const data = await apiFetch<{ orders: Order[] }>("/api/orders", {}, token);
    setOrders(data.orders);
    if (initialOrderId) {
      const found = data.orders.find((o) => o.id === initialOrderId);
      if (found) setActive(found);
      else if (data.orders[0]) setActive(data.orders[0]);
    } else if (!active && data.orders[0]) {
      setActive(data.orders[0]);
    }
  };

  useEffect(() => {
    if (token) loadOrders();
  }, [token, initialOrderId]);

  // Real SSE live order tracking with auto-reconnect (Bonus G3)
  useEffect(() => {
    if (!active?.id || !token) return;
    const url = `${API_URL}/api/orders/${active.id}/stream?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);
    es.onopen = () => setSseConnected(true);
    es.onerror = () => setSseConnected(false);

    const handleUpdate = (e: MessageEvent) => {
      try {
        const parsed = JSON.parse(e.data);
        if (parsed.order) {
          setActive(parsed.order);
          setOrders((prev) => prev.map((o) => (o.id === parsed.order.id ? parsed.order : o)));
        }
      } catch {}
    };
    es.addEventListener("snapshot", handleUpdate);
    es.addEventListener("status_update", handleUpdate);

    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [active?.id, token]);

  // Optional passive auto-advancing timer mode alongside manual Simulate Next Status
  useEffect(() => {
    if (!autoAdvance || !active || active.status === "DELIVERED" || active.status === "CANCELLED") return;
    const timer = setInterval(() => {
      apiFetch<Order>(`/api/orders/${active.id}/simulate-next`, { method: "POST", body: "{}" }, token)
        .then((updated) => {
          setActive(updated);
          setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
          if (updated.status === "DELIVERED" || updated.status === "CANCELLED") {
            setAutoAdvance(false);
          }
        })
        .catch(() => setAutoAdvance(false));
    }, 8000);
    return () => clearInterval(timer);
  }, [autoAdvance, active?.id, active?.status, token]);

  const simulateNext = async () => {
    if (!active) return;
    setMsg(null);
    try {
      const updated = await apiFetch<Order>(`/api/orders/${active.id}/simulate-next`, { method: "POST", body: "{}" }, token);
      setActive(updated);
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const cancelOrder = async () => {
    if (!active) return;
    setMsg(null);
    try {
      const updated = await apiFetch<Order>(
        `/api/orders/${active.id}/cancel`,
        { method: "POST", body: JSON.stringify({ reason: "Cancelled by user in dashboard" }) },
        token
      );
      setActive(updated);
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const reorder = async () => {
    if (!active) return;
    await apiFetch(`/api/orders/${active.id}/reorder`, { method: "POST" }, token);
    onReordered();
    setMsg("Items added back to your cart!");
  };

  if (orders.length === 0) {
    return (
      <div className="max-w-4xl mx-auto p-8 text-center text-zinc-500">
        <p className="text-lg font-semibold text-zinc-700">No orders yet</p>
        <p className="text-sm mt-1">Place your first order via Genie or Discover to see live SSE tracking here.</p>
      </div>
    );
  }

  const activeStepIdx = active ? STEPS.indexOf(active.status) : -1;

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6 grid grid-cols-1 lg:grid-cols-3 gap-5">
      {/* Order History List */}
      <div className="space-y-3 no-print">
        <h2 className="font-bold text-zinc-900">Order History ({orders.length})</h2>
        {orders.map((o) => (
          <button
            key={o.id}
            onClick={() => setActive(o)}
            className={`w-full text-left rounded-2xl border p-4 transition ${
              active?.id === o.id ? "border-brand-500 bg-brand-50/40 shadow-sm" : "border-zinc-200 bg-white hover:border-zinc-300"
            }`}
          >
            <div className="flex items-center justify-between mb-1">
              <span className="font-mono text-xs font-semibold text-zinc-800">{o.order_number}</span>
              <StatusPill status={o.status} />
            </div>
            <p className="font-semibold text-sm text-zinc-900">{o.restaurant_name}</p>
            <p className="text-xs text-zinc-500 mt-0.5">₹{o.total_amount.toFixed(2)} • {o.items.length} dish(es)</p>
          </button>
        ))}
      </div>

      {/* Live Tracking & Receipt */}
      {active && (
        <div className="lg:col-span-2 bg-white rounded-3xl border border-zinc-200 p-6 shadow-card space-y-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-bold text-zinc-900">{active.order_number}</span>
                <StatusPill status={active.status} />
                <span className={`inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full ${sseConnected ? "bg-emerald-50 text-emerald-700" : "bg-zinc-100 text-zinc-500"}`}>
                  <Radio className={`w-3 h-3 ${sseConnected ? "animate-pulse" : ""}`} />
                  {sseConnected ? "Live SSE" : "Reconnecting"}
                </span>
              </div>
              <h3 className="text-xl font-bold text-zinc-900 mt-1">{active.restaurant_name}</h3>
              <p className="text-xs text-zinc-500">Deliver to: {active.delivery_address}</p>
            </div>
            <div className="text-right">
              <p className="text-xs text-zinc-500">Remaining ETA (simulated)</p>
              <p className="text-2xl font-bold text-brand-600">
                {active.status === "DELIVERED" ? "Delivered" : active.status === "CANCELLED" ? "—" : `${active.tracking?.remaining_minutes ?? active.eta_minutes}m`}
              </p>
              {active.tracking?.driver_name && active.status !== "CANCELLED" && (
                <p className="text-[11px] text-zinc-500">Partner: {active.tracking.driver_name}</p>
              )}
            </div>
          </div>

          {msg && <div className="rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">{msg}</div>}

          {/* Progress Steps */}
          {active.status !== "CANCELLED" && (
            <div className="space-y-2">
              <div className="h-2.5 bg-zinc-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-brand-500 to-emerald-500 transition-all duration-500"
                  style={{ width: `${active.tracking?.progress_percent ?? 15}%` }}
                />
              </div>
              <div className="grid grid-cols-5 gap-1 pt-2">
                {STEPS.map((step, i) => {
                  const done = activeStepIdx >= i;
                  return (
                    <div key={step} className="text-center">
                      <div className={`w-6 h-6 mx-auto rounded-full flex items-center justify-center text-[10px] font-bold ${done ? "bg-brand-500 text-white" : "bg-zinc-200 text-zinc-500"}`}>
                        {done ? <Check className="w-3.5 h-3.5" /> : i + 1}
                      </div>
                      <p className={`text-[10px] mt-1 font-medium ${done ? "text-zinc-900" : "text-zinc-400"}`}>
                        {step.replace(/_/g, " ")}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Action Controls */}
          <div className="flex flex-wrap gap-2 no-print">
            {active.status !== "DELIVERED" && active.status !== "CANCELLED" && (
              <>
                <button onClick={simulateNext} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold">
                  <FastForward className="w-3.5 h-3.5" /> Simulate Next Status
                </button>
                <button
                  onClick={() => setAutoAdvance((v) => !v)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border text-xs font-semibold transition ${
                    autoAdvance
                      ? "bg-emerald-50 border-emerald-400 text-emerald-700"
                      : "border-zinc-300 text-zinc-700 hover:bg-zinc-50"
                  }`}
                >
                  <Radio className={`w-3.5 h-3.5 ${autoAdvance ? "animate-pulse" : ""}`} />
                  {autoAdvance ? "Auto-Advance: ON (8s)" : "Auto-Advance"}
                </button>
              </>
            )}
            {(active.status === "PLACED" || active.status === "ACCEPTED") && (
              <button onClick={cancelOrder} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-rose-300 text-rose-700 hover:bg-rose-50 text-xs font-semibold">
                <XCircle className="w-3.5 h-3.5" /> Cancel Order
              </button>
            )}
            <button onClick={reorder} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-zinc-300 text-zinc-700 hover:bg-zinc-50 text-xs font-semibold">
              <RotateCcw className="w-3.5 h-3.5" /> Reorder
            </button>
            <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-zinc-300 text-zinc-700 hover:bg-zinc-50 text-xs font-semibold">
              <Printer className="w-3.5 h-3.5" /> Print Receipt
            </button>
          </div>

          {/* Receipt Breakdown */}
          <div className="border-t border-zinc-200 pt-4 space-y-2 text-sm">
            <h4 className="font-semibold text-zinc-900">Order Receipt</h4>
            {active.items.map((it) => (
              <div key={it.dish_id} className="flex justify-between text-zinc-700">
                <span>{it.quantity}× {it.dish_name}</span>
                <span>₹{it.line_total.toFixed(2)}</span>
              </div>
            ))}
            <div className="border-t border-dashed border-zinc-200 pt-2 text-xs text-zinc-500 space-y-1">
              <div className="flex justify-between"><span>Subtotal</span><span>₹{active.subtotal.toFixed(2)}</span></div>
              <div className="flex justify-between"><span>GST (5%)</span><span>₹{active.tax_amount.toFixed(2)}</span></div>
              <div className="flex justify-between"><span>Delivery Fee</span><span>₹{active.delivery_fee.toFixed(2)}</span></div>
              <div className="flex justify-between font-bold text-sm text-zinc-900 pt-1"><span>Total Paid</span><span>₹{active.total_amount.toFixed(2)}</span></div>
            </div>
          </div>

          {/* Status Audit History */}
          <div className="border-t border-zinc-200 pt-4">
            <h4 className="font-semibold text-xs text-zinc-700 uppercase tracking-wide mb-2">Status Timeline</h4>
            <div className="space-y-1.5">
              {active.status_history.map((h, i) => (
                <div key={i} className="flex items-center justify-between text-xs text-zinc-600">
                  <span><strong className="text-zinc-800">{h.status}</strong> — {h.note}</span>
                  <span className="text-zinc-400">{new Date(h.created_at).toLocaleTimeString()}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
