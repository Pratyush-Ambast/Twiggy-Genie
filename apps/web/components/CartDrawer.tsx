"use client";

import { AlertTriangle, Minus, Plus, ShieldCheck, ShoppingBag, Trash2, X } from "lucide-react";
import { useState } from "react";
import { CartState, OrderPreview } from "@/lib/types";
import { DietBadge } from "./Badges";

interface CartDrawerProps {
  open: boolean;
  onClose: () => void;
  cart: CartState | null;
  onUpdateQty: (dishId: string, qty: number) => Promise<void>;
  onClear: () => Promise<void>;
  onPreview: () => Promise<OrderPreview | null>;
  onPlaceOrder: (confirmationId: string, confirmHighValue: boolean, secondConfirmationId?: string | null) => Promise<void>;
}

export function CartDrawer({ open, onClose, cart, onUpdateQty, onClear, onPreview, onPlaceOrder }: CartDrawerProps) {
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [hvApproved, setHvApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handlePreview = async () => {
    setBusy(true);
    setError(null);
    try {
      const p = await onPreview();
      setPreview(p);
      setHvApproved(false);
    } catch (e: any) {
      setError(e.message || "Preview failed");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async () => {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      await onPlaceOrder(preview.confirmation_id, hvApproved, preview.second_confirmation_id);
      setPreview(null);
      setHvApproved(false);
      onClose();
    } catch (e: any) {
      setError(e.message || "Order failed");
    } finally {
      setBusy(false);
    }
  };

  const budgetLimit = cart?.budget?.budget_limit;
  const budgetPct = budgetLimit && cart ? Math.min(100, (cart.total_amount / budgetLimit) * 100) : 0;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30 backdrop-blur-[2px]">
      <div className="w-full max-w-md bg-white h-full shadow-2xl flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-zinc-200">
          <div className="flex items-center gap-2.5">
            <ShoppingBag className="w-5 h-5 text-brand-500" />
            <h2 className="font-semibold text-zinc-900">Your Cart</h2>
            {cart && cart.item_count > 0 && (
              <span className="text-xs font-medium bg-brand-50 text-brand-600 px-2 py-0.5 rounded-full">
                {cart.item_count} items
              </span>
            )}
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-zinc-100 text-zinc-500" aria-label="Close cart">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {error && (
            <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {!cart || cart.items.length === 0 ? (
            <div className="text-center py-16 text-zinc-500">
              <ShoppingBag className="w-12 h-12 mx-auto mb-3 text-zinc-300" />
              <p className="font-medium text-zinc-700">Your cart is empty</p>
              <p className="text-sm mt-1">Ask Genie or browse Discover to add safe dishes.</p>
            </div>
          ) : (
            <>
              {cart.restaurant && (
                <div className="flex items-center justify-between bg-surface rounded-xl p-3 border border-zinc-200">
                  <div>
                    <p className="font-semibold text-sm text-zinc-900">{cart.restaurant.name}</p>
                    <p className="text-xs text-zinc-500">{cart.restaurant.cuisine} • {cart.restaurant.city}</p>
                  </div>
                  <button onClick={() => { setPreview(null); onClear(); }} className="text-xs text-rose-600 hover:underline flex items-center gap-1">
                    <Trash2 className="w-3.5 h-3.5" /> Clear
                  </button>
                </div>
              )}

              <div className="space-y-3">
                {cart.items.map((item) => (
                  <div key={item.dish_id} className="flex items-center justify-between gap-3 border border-zinc-200 rounded-xl p-3 bg-white">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 mb-1">
                        <DietBadge vegType={item.veg_type} jain={item.jain_friendly} />
                      </div>
                      <p className="font-medium text-sm text-zinc-900 truncate">{item.name}</p>
                      <p className="text-xs text-zinc-500">₹{item.unit_price.toFixed(0)} each • Line ₹{item.line_total.toFixed(2)}</p>
                    </div>
                    <div className="flex items-center gap-1.5 border border-zinc-200 rounded-lg px-1 py-0.5 bg-zinc-50">
                      <button
                        onClick={() => { setPreview(null); onUpdateQty(item.dish_id, item.quantity - 1); }}
                        className="p-1 hover:bg-white rounded"
                        aria-label="Decrease quantity"
                      >
                        <Minus className="w-3.5 h-3.5" />
                      </button>
                      <span className="w-6 text-center text-sm font-semibold">{item.quantity}</span>
                      <button
                        onClick={() => { setPreview(null); onUpdateQty(item.dish_id, item.quantity + 1); }}
                        className="p-1 hover:bg-white rounded"
                        aria-label="Increase quantity"
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              {budgetLimit && (
                <div className="rounded-xl p-3 border border-zinc-200 bg-zinc-50">
                  <div className="flex justify-between text-xs mb-1.5">
                    <span className="text-zinc-600 font-medium">Budget tracker</span>
                    <span className={cart.budget.exceeds_budget ? "text-rose-600 font-semibold" : "text-emerald-700 font-semibold"}>
                      ₹{cart.total_amount.toFixed(0)} / ₹{budgetLimit.toFixed(0)}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-zinc-200 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${cart.budget.exceeds_budget ? "bg-rose-500" : "bg-emerald-500"}`}
                      style={{ width: `${budgetPct}%` }}
                    />
                  </div>
                </div>
              )}

              <div className="rounded-xl p-4 border border-zinc-200 bg-surface space-y-2 text-sm">
                <div className="flex justify-between text-zinc-600">
                  <span>Subtotal</span>
                  <span>₹{cart.subtotal.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-zinc-600">
                  <span>GST (5%)</span>
                  <span>₹{cart.tax_amount.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-zinc-600">
                  <span>Delivery fee</span>
                  <span>{cart.delivery_fee === 0 ? "FREE" : `₹${cart.delivery_fee.toFixed(2)}`}</span>
                </div>
                <div className="border-t border-zinc-200 pt-2 flex justify-between font-bold text-zinc-900 text-base">
                  <span>Grand Total</span>
                  <span>₹{cart.total_amount.toFixed(2)}</span>
                </div>
                {cart.eta && (
                  <p className="text-xs text-zinc-500 pt-1">
                    Simulated ETA: ~{cart.eta.eta_minutes} min ({cart.eta.prep_minutes}m prep + {cart.eta.travel_minutes}m travel, {cart.eta.distance_km} km)
                  </p>
                )}
              </div>

              {preview && (
                <div className="rounded-xl border-2 border-brand-500 bg-brand-50/60 p-4 space-y-3">
                  <div className="flex items-center gap-2 text-brand-700 font-semibold text-sm">
                    <ShieldCheck className="w-4 h-4" />
                    Confirmation Ready (Single-use ID)
                  </div>
                  <p className="text-[11px] font-mono text-zinc-600 break-all">{preview.confirmation_id}</p>
                  {preview.requires_high_value_confirm && (
                    <label className="flex items-start gap-2 text-xs text-amber-900 bg-amber-50 border border-amber-300 rounded-lg p-2.5 cursor-pointer">
                      <input type="checkbox" checked={hvApproved} onChange={(e) => setHvApproved(e.target.checked)} className="mt-0.5" />
                      <span>
                        This order exceeds ₹2,000. I explicitly approve placing this high-value order.
                        {preview.second_confirmation_id && (
                          <span className="block font-mono text-[10px] text-amber-700 mt-0.5">
                            2nd Token: {preview.second_confirmation_id}
                          </span>
                        )}
                      </span>
                    </label>
                  )}
                  <button
                    disabled={busy || (preview.requires_high_value_confirm && !hvApproved)}
                    onClick={handleConfirm}
                    className="w-full py-2.5 rounded-xl bg-brand-500 hover:bg-brand-600 disabled:bg-zinc-300 text-white font-semibold text-sm transition"
                  >
                    {busy ? "Placing Order..." : `Confirm & Place Order • ₹${preview.cart.total_amount.toFixed(2)}`}
                  </button>
                </div>
              )}
            </>
          )}
        </div>

        {cart && cart.items.length > 0 && !preview && (
          <div className="p-5 border-t border-zinc-200 bg-white">
            <button
              disabled={busy}
              onClick={handlePreview}
              className="w-full py-3 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white font-semibold text-sm transition"
            >
              {busy ? "Validating safety & total..." : `Preview & Verify Order • ₹${cart.total_amount.toFixed(2)}`}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
